"""Detecção por sysfs e consulta ALSA. Não oferece operações de escrita."""
import ctypes as C
import ctypes.util
from dataclasses import dataclass
from pathlib import Path
import re

USB_ID = '2708:000a'
SND_CTL_READONLY = 4


@dataclass(frozen=True)
class Device:
    path: Path
    cards: tuple[int, ...]


@dataclass(frozen=True)
class Control:
    card: int
    numid: int
    name: str
    kind: str
    values: tuple
    detail: str = ''
    index: int = 0
    interface: int = 0
    readable: bool = False
    writable: bool = False
    minimum: int | None = None
    maximum: int | None = None
    step: int | None = None


def detect_devices(usb_root=Path('/sys/bus/usb/devices'), sound_root=Path('/sys/class/sound')):
    """Relaciona placas ao ancestral USB exato, sem depender de nomes/índices fixos."""
    devices = []
    for entry in sorted(Path(usb_root).iterdir()):
        try:
            identity = ':'.join((entry / key).read_text().strip().lower()
                                for key in ('idVendor', 'idProduct'))
            if identity != USB_ID:
                continue
            target = entry.resolve()
            cards = []
            for card in Path(sound_root).glob('card*'):
                if re.fullmatch(r'card\d+', card.name) and target in card.resolve().parents:
                    cards.append(int(card.name[4:]))
            devices.append(Device(target, tuple(sorted(cards))))
        except FileNotFoundError:
            continue  # Interface USB ou desconexão durante a consulta.
    return tuple(devices)


class AlsaReader:
    """Usa somente snd_ctl_elem_list/info/read em um handle READONLY."""
    def __init__(self, library=None):
        self.lib = library if library is not None else C.CDLL(ctypes.util.find_library('asound') or 'libasound.so.2')
        p, u, i = C.c_void_p, C.c_uint, C.c_int
        signatures = {
            'snd_ctl_open': (i, [C.POINTER(p), C.c_char_p, i]),
            'snd_ctl_close': (i, [p]),
            'snd_strerror': (C.c_char_p, [i]),
            'snd_ctl_elem_list': (i, [p, p]),
            'snd_ctl_elem_list_alloc_space': (i, [p, u]),
            'snd_ctl_elem_list_free_space': (None, [p]),
            'snd_ctl_elem_list_get_count': (u, [p]),
            'snd_ctl_elem_list_get_used': (u, [p]),
            'snd_ctl_elem_list_get_id': (None, [p, u, p]),
            'snd_ctl_elem_info': (i, [p, p]),
            'snd_ctl_elem_read': (i, [p, p]),
            'snd_ctl_elem_id_get_numid': (u, [p]),
            'snd_ctl_elem_id_get_index': (u, [p]),
            'snd_ctl_elem_id_get_interface': (i, [p]),
            'snd_ctl_elem_info_is_writable': (i, [p]),
            'snd_ctl_elem_id_get_name': (C.c_char_p, [p]),
            'snd_ctl_elem_info_get_type': (i, [p]),
            'snd_ctl_elem_info_get_count': (u, [p]),
            'snd_ctl_elem_info_is_readable': (i, [p]),
            'snd_ctl_elem_info_get_items': (u, [p]),
            'snd_ctl_elem_info_set_item': (None, [p, u]),
            'snd_ctl_elem_info_get_item_name': (C.c_char_p, [p]),
        }
        for kind in ('integer', 'integer64'):
            for bound in ('min', 'max', 'step'):
                signatures[f'snd_ctl_elem_info_get_{bound}' + ('64' if kind == 'integer64' else '')] = (
                    C.c_long if kind == 'integer' else C.c_longlong, [p])
        for kind in ('list', 'id', 'info', 'value'):
            signatures[f'snd_ctl_elem_{kind}_malloc'] = (i, [C.POINTER(p)])
            signatures[f'snd_ctl_elem_{kind}_free'] = (None, [p])
        for kind in ('info', 'value'):
            signatures[f'snd_ctl_elem_{kind}_set_id'] = (None, [p, p])
        for kind, native in [('boolean', C.c_long), ('integer', C.c_long),
                             ('integer64', C.c_longlong), ('enumerated', u), ('byte', C.c_ubyte)]:
            signatures[f'snd_ctl_elem_value_get_{kind}'] = (native, [p, u])
        # IEC958 possui uma estrutura ABI de 176 bytes.
        signatures['snd_ctl_elem_value_get_iec958'] = (None, [p, p])
        for name, (result, args) in signatures.items():
            function = getattr(self.lib, name)
            function.restype, function.argtypes = result, args

    def checked(self, result):
        if result < 0:
            raise OSError(-result, self.lib.snd_strerror(result).decode(errors='replace'))
        return result

    def read_card(self, card):
        if type(card) is not int or card < 0:
            raise ValueError('Índice ALSA inválido')
        lib = self.lib
        handle = C.c_void_p()
        allocated = []
        self.checked(lib.snd_ctl_open(C.byref(handle), f'hw:{card}'.encode(), SND_CTL_READONLY))
        try:
            for kind in ('list', 'id', 'info', 'value'):
                pointer = C.c_void_p()
                self.checked(getattr(lib, f'snd_ctl_elem_{kind}_malloc')(C.byref(pointer)))
                allocated.append((kind, pointer))
            listing, identity, info, value = [pointer for _, pointer in allocated]
            self.checked(lib.snd_ctl_elem_list(handle, listing))
            count = lib.snd_ctl_elem_list_get_count(listing)
            if count > 4096:
                raise ValueError('Quantidade de controles ALSA excede limite')
            self.checked(lib.snd_ctl_elem_list_alloc_space(listing, count))
            try:
                self.checked(lib.snd_ctl_elem_list(handle, listing))
                if lib.snd_ctl_elem_list_get_count(listing) != count:
                    raise OSError('Lista ALSA mudou durante a leitura; tente novamente')
                controls = []
                for position in range(lib.snd_ctl_elem_list_get_used(listing)):
                    lib.snd_ctl_elem_list_get_id(listing, position, identity)
                    lib.snd_ctl_elem_info_set_id(info, identity)
                    self.checked(lib.snd_ctl_elem_info(handle, info))
                    numid = lib.snd_ctl_elem_id_get_numid(identity)
                    name = lib.snd_ctl_elem_id_get_name(identity).decode(errors='replace')
                    kind = lib.snd_ctl_elem_info_get_type(info)
                    size = lib.snd_ctl_elem_info_get_count(info)
                    if size > 4096:
                        raise ValueError('Quantidade de valores ALSA excede limite')
                    kinds = {1: 'boolean', 2: 'integer', 3: 'enumerated', 4: 'byte', 5: 'iec958', 6: 'integer64'}
                    label = kinds.get(kind, f'tipo {kind}')
                    readable = bool(lib.snd_ctl_elem_info_is_readable(info))
                    writable = bool(lib.snd_ctl_elem_info_is_writable(info))
                    limits = (None, None, None)
                    if kind in (2, 6):
                        limits = tuple(getattr(lib, f'snd_ctl_elem_info_get_{b}' + ('64' if kind == 6 else ''))(info)
                                       for b in ('min', 'max', 'step'))
                    values, detail = (), ''
                    if not readable:
                        detail = 'Controle sem permissão de leitura'
                    elif kind in kinds:
                        lib.snd_ctl_elem_value_set_id(value, identity)
                        self.checked(lib.snd_ctl_elem_read(handle, value))
                        if kind == 5:
                            raw = C.create_string_buffer(176)
                            lib.snd_ctl_elem_value_get_iec958(value, raw)
                            values = (raw.raw.hex(),)
                        else:
                            getter = getattr(lib, f'snd_ctl_elem_value_get_{label}')
                            values = tuple(getter(value, j) for j in range(size))
                            if kind == 3:
                                names = []
                                for item in values:
                                    if item < lib.snd_ctl_elem_info_get_items(info):
                                        lib.snd_ctl_elem_info_set_item(info, item)
                                        self.checked(lib.snd_ctl_elem_info(handle, info))
                                        names.append(lib.snd_ctl_elem_info_get_item_name(info).decode(errors='replace'))
                                detail = ', '.join(names)
                    else:
                        detail = 'Tipo não suportado; valor não consultado'
                    controls.append(Control(card, numid, name, label, values, detail,
                                            lib.snd_ctl_elem_id_get_index(identity),
                                            lib.snd_ctl_elem_id_get_interface(identity),
                                            readable, writable, *limits))
                return tuple(controls)
            finally:
                lib.snd_ctl_elem_list_free_space(listing)
        finally:
            for kind, pointer in reversed(allocated):
                getattr(lib, f'snd_ctl_elem_{kind}_free')(pointer)
            lib.snd_ctl_close(handle)


@dataclass(frozen=True)
class Snapshot:
    devices: tuple = ()
    controls: tuple = ()
    errors: tuple = ()


def probe():
    devices = detect_devices()
    controls, errors = [], []
    if devices:
        try:
            reader = AlsaReader()
        except OSError as exc:
            return Snapshot(devices, (), (f"ALSA indisponível: {exc}",))
        for device in devices:
            if not device.cards:
                errors.append('USB detectado, mas nenhuma placa ALSA disponível')
            for card in device.cards:
                try:
                    current = detect_devices()
                    if device not in current:
                        raise OSError('Dispositivo mudou antes da leitura')
                    rows = reader.read_card(card)
                    if device not in detect_devices():
                        raise OSError('Dispositivo mudou durante a leitura')
                    controls.extend(rows)
                except (OSError, ValueError) as exc:
                    errors.append(f'Placa {card}: {exc}')
    return Snapshot(devices, tuple(controls), tuple(errors))
