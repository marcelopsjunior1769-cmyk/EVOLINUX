"""Bounded Linux bridge client. No libusb, driver detach, setters or playback."""
import ctypes as C
from datetime import datetime, timezone
import fcntl
import os
from pathlib import Path

from . import hardware
from .evidence import read_proposal
from .evo16_protocol import historical_reply, main_panel_profile


class Request(C.Structure):
    _fields_ = [('bus', C.c_uint32), ('device', C.c_uint32),
                ('unit', C.c_uint8), ('selector', C.c_uint8),
                ('channel', C.c_uint8), ('request', C.c_uint8),
                ('length', C.c_uint16), ('interface', C.c_uint16),
                ('timeout', C.c_uint32), ('actual', C.c_uint32),
                ('bcd', C.c_uint16), ('configuration', C.c_uint8),
                ('reserved', C.c_uint8), ('data', C.c_uint8 * 4096)]


# Linux asm-generic ioctl encoding; size/layout also checked by kernel BUILD_BUG_ON.
IOCTL = (3 << 30) | (C.sizeof(Request) << 16) | (0xe6 << 8) | 2


def identity(path):
    path = Path(path).resolve(strict=True)
    keys = ('idVendor', 'idProduct', 'bcdDevice', 'bConfigurationValue', 'busnum', 'devnum')
    result = {key: (path / key).read_text().strip() for key in keys}
    if ':'.join(result[k].lower() for k in keys[:2]) != hardware.USB_ID:
        raise ValueError('Identidade USB incompatível')
    if result['bConfigurationValue'] != '1':
        raise ValueError('Configuração ativa diferente da evidência (1)')
    # detect_devices() returns the resolved /sys/devices/.../<device> path.
    # Its interfaces are children; only /sys/bus/usb/devices has flat aliases.
    interface = path / f'{path.name}:1.0'
    for key, expected in [('bInterfaceNumber', '00'), ('bInterfaceClass', '01'),
                          ('bInterfaceSubClass', '01'), ('bInterfaceProtocol', '20')]:
        if (interface / key).read_text().strip() != expected:
            raise ValueError('Interface 0 não é AudioControl UAC2')
    # Include descriptor bytes to detect changes between observations.
    result['descriptors_hex'] = (path / 'descriptors').read_bytes().hex()
    result['sysfs_inode'] = path.stat().st_ino
    result['serial'] = (path / 'serial').read_text().strip() if (path / 'serial').exists() else None
    result['path'] = str(path)
    return result


def transfer(fd, plan, observed):
    req = Request(bus=int(observed['busnum']), device=int(observed['devnum']),
                  unit=plan['index'] >> 8, selector=plan['value'] >> 8,
                  channel=plan['value'] & 255, request=1, length=plan['length'],
                  interface=0, timeout=1000, bcd=int(observed['bcdDevice'], 16),
                  configuration=1)
    fcntl.ioctl(fd, IOCTL, req, True)
    if req.actual > len(req.data):
        raise ValueError('Comprimento retornado excede ABI')
    return bytes(req.data[:req.actual]), req.actual


def read_controls(*, detect=hardware.detect_devices, identify=identity,
                  exchange=transfer, node='/dev/evo16-readonly'):
    plans = read_proposal()['reads']
    result = dict(schema=1, transport='kernel-readonly-abi2', simultaneous=False,
                  started=datetime.now(timezone.utc).isoformat(), reads=[], errors=[],
                  hardware_writes_enabled=False, playback_enabled=False,
                  physical_output_mapping='unknown', locally_verified=False)
    fd = None
    observed = None
    try:
        devices = detect()
        if len(devices) != 1:
            raise ValueError('É necessária exatamente uma EVO16 conectada')
        path = devices[0].path
        observed = identify(path)
        result['identity'] = observed
        fd = os.open(node, os.O_RDONLY | os.O_CLOEXEC)
    except (OSError, ValueError) as exc:
        result['errors'].append(str(exc))
    try:
        for plan in plans:
            payload, actual, error = b'', 0, None
            stamp = datetime.now(timezone.utc).isoformat()
            try:
                if fd is None:
                    raise ValueError('Transporte indisponível: ' + '; '.join(result['errors']))
                if identify(path) != observed:
                    raise ValueError('Identidade mudou antes da consulta')
                payload, actual = exchange(fd, plan, observed)
                if identify(path) != observed:
                    raise ValueError('Identidade mudou após a consulta')
            except (OSError, ValueError) as exc:
                error = str(exc)
            row = historical_reply(plan['control'], plan['input'], payload,
                                   usb_id=hardware.USB_ID, actual_length=actual, error=error)
            row.update(request=plan, received_hex=payload.hex(), actual_length=actual,
                       observed_at=stamp)
            result['reads'].append(row)
        if fd is not None:
            try:
                if identify(path) != observed:
                    raise ValueError('Identidade mudou ao final da coleta')
            except (OSError, ValueError) as exc:
                result['errors'].append(str(exc))
                for row in result['reads']:
                    row.update(state='unknown', value=None, error=str(exc))
    finally:
        if fd is not None:
            os.close(fd)
    main = result['reads'][0]
    main['panel_correlated'] = (main['state'] == 'decoded_candidate'
                                and main_panel_profile(observed or {}))
    result['finished'] = datetime.now(timezone.utc).isoformat()
    return result
