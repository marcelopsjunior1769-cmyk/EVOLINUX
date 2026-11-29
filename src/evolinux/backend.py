"""Coleta somente leitura e comparação offline, sem dependência da GUI.

python -m evolinux.backend collect --output captura.json
python -m evolinux.backend compare antes.txt depois.txt
"""
import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from . import hardware, pipewire
from .mixer_diagnostics import _alsa_controls, read_text


def compare_amixer(before, after):
    """Compara por iface/nome/índice, nunca por numid nem por ordem."""
    left, right = _alsa_controls(before), _alsa_controls(after)
    changes = []
    for key in sorted(left.keys() | right.keys()):
        a, b = left.get(key), right.get(key)
        if a is None or b is None:
            status = 'removed' if b is None else 'added'
        elif any(a[k] != b[k] for k in ('kind', 'limits', 'items')) or len(a['values']) != len(b['values']):
            status = 'metadata_changed'
        elif a['values'] != b['values']:
            status = 'values_changed'
        else:
            continue  # numid não faz parte da identidade persistente.
        changes.append(dict(interface=key[0], name=key[1], index=key[2],
                            status=status, before=a, after=b))
    return dict(schema=1, historical=True, changes=changes,
                identical_observed_controls=not changes,
                physical_change_confirmed=False,
                interpretation='Igualdade não demonstra mudança do volume físico nem silêncio.')


def extension_inventory(raw, active_configuration):
    """Lê somente descritores UAC2 AudioControl da configuração ativa."""
    offset, configuration, audio_control, rows = 0, None, False, []
    configuration_descriptor = 0
    while offset < len(raw):
        if len(raw) - offset < 2 or raw[offset] < 2:
            raise ValueError('Descritor USB truncado ou com comprimento inválido')
        length = raw[offset]
        block = raw[offset:offset + length]
        if len(block) != length:
            raise ValueError('Descritor USB truncado')
        if block[1] == 2:
            if length < 9:
                raise ValueError('Configuração USB incompleta')
            configuration, audio_control = block[5], False
            configuration_descriptor += 1
        elif block[1] == 4:
            if length < 9:
                raise ValueError('Interface USB incompleta')
            audio_control = tuple(block[5:8]) == (1, 1, 32)
        elif (configuration == active_configuration and audio_control
              and block[1] == 36 and length >= 3 and block[2] == 9):
            if length < 7 or length != 15 + block[6]:
                raise ValueError('Extensão UAC2 incompleta')
            pins = block[6]
            rows.append(dict(configuration=configuration, configuration_descriptor=configuration_descriptor,
                             unit=block[3],
                             extension_code=int.from_bytes(block[4:6], 'little'),
                             sources=list(block[7:7 + pins]), channels=block[7 + pins],
                             raw=block.hex(), control_semantics_verified=False))
        offset += length
    return rows


def collect():
    """Identidade USB exata, proc/sysfs e backends existentes, sem subprocessos de escrita."""
    started = datetime.now(timezone.utc).isoformat()
    errors, devices = [], []
    try:
        detected = hardware.detect_devices()
    except OSError as exc:
        detected = ()
        errors.append(f'sysfs: {exc}')
    for device in detected:
        record = dict(path=str(device.path), cards=device.cards, attributes={}, files={})
        for name in ('idVendor', 'idProduct', 'bcdDevice', 'bConfigurationValue', 'busnum', 'devnum'):
            try:
                record['attributes'][name] = (device.path / name).read_text().strip()
            except OSError as exc:
                errors.append(f'{device.path / name}: {exc}')
        try:
            raw = (device.path / 'descriptors').read_bytes()
            record['descriptors'] = dict(sha256=hashlib.sha256(raw).hexdigest(), raw=raw.hex())
            record['extensions'] = extension_inventory(raw, int(record['attributes']['bConfigurationValue']))
        except (OSError, ValueError, KeyError) as exc:
            errors.append(f'{device.path}/descriptors: {exc}')
        for card in device.cards:
            for name in ('usbmixer', 'stream0'):
                path = Path(f'/proc/asound/card{card}') / name
                try:
                    data = path.read_bytes()
                    record['files'][str(path)] = dict(text=data.decode('utf-8'),
                                                      sha256=hashlib.sha256(data).hexdigest())
                except (OSError, UnicodeError) as exc:
                    errors.append(f'{path}: {exc}')
        try:
            current = hardware.detect_devices()
            active = (device.path / 'bConfigurationValue').read_text().strip()
        except OSError:
            current, active = (), None
        if device not in current or active != record['attributes'].get('bConfigurationValue'):
            errors.append(f'{device.path}: dispositivo mudou; descartados dados proc/sysfs')
        else:
            devices.append(record)
    try:
        alsa = asdict(hardware.probe())
    except (OSError, ValueError) as exc:
        alsa = dict(devices=(), controls=(), errors=(str(exc),))
    pw = pipewire.probe()
    return dict(schema=1, historical=True, collection_started=started,
                collection_finished=datetime.now(timezone.utc).isoformat(),
                simultaneous=False, hardware_writes_enabled=False,
                physical_mapping_confirmed=False, usb_id=hardware.USB_ID,
                devices=devices, alsa=alsa, pipewire=asdict(pw), errors=errors)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    command = commands.add_parser('collect', help='Ler ALSA, PipeWire e proc/sysfs')
    command.add_argument('--output', type=Path, required=True)
    command = commands.add_parser('compare', help='Comparar duas listagens amixer históricas')
    command.add_argument('before', type=Path)
    command.add_argument('after', type=Path)
    command.add_argument('--output', type=Path)
    command = commands.add_parser('inspect-capture', help='Interpretar coleta JSON offline')
    command.add_argument('capture', type=Path)
    command.add_argument('--output', type=Path)
    command = commands.add_parser('read-proposal', help='Exportar proposta USB sem executar')
    command.add_argument('--output', type=Path)
    command = commands.add_parser('read-controls', help='Ler 19 controles pela bridge de kernel, sem detach')
    command.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'read-controls':
            from .evo16_readonly import read_controls
            if args.output.exists():
                raise FileExistsError(args.output)
            result = read_controls()
        elif args.command == 'collect':
            result = collect()
        elif args.command == 'inspect-capture':
            from .evidence import inspect_capture
            raw = args.capture.read_bytes()
            result = inspect_capture(json.loads(raw))
            result['source'] = dict(path=str(args.capture), sha256=hashlib.sha256(raw).hexdigest())
        elif args.command == 'read-proposal':
            from .evidence import read_proposal
            result = read_proposal()
        else:
            before, a = read_text(args.before)
            after, b = read_text(args.after)
            result = dict(compare_amixer(before, after), files=[asdict(a), asdict(b)])
        text = json.dumps(result, ensure_ascii=False, indent=2, default=str) + '\n'
        if args.output:
            # Nunca sobrescrever evidências ou arquivos do usuário.
            with args.output.open('x', encoding='utf-8') as stream:
                stream.write(text)
        else:
            print(text, end='')
    except (OSError, ValueError) as exc:
        parser.exit(1, f'Falha: {exc}\n')


if __name__ == '__main__':
    main()
