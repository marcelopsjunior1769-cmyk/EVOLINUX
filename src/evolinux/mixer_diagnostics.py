"""Cruza capturas ALSA/USB locais; não contém acesso ao hardware nem escrita.

Os valores dB descrevem a interpretação do driver, não uma medição ou uma
garantia de que o firmware implemente o controle anunciado.
"""
from dataclasses import asdict, dataclass
import hashlib
from pathlib import Path
import re

from .identification_capture import read_capture_file


@dataclass(frozen=True)
class EvidenceFile:
    path: str
    sha256: str


def read_text(path):
    raw = read_capture_file(path)
    return raw.decode('utf-8-sig'), EvidenceFile(str(Path(path).resolve()), hashlib.sha256(raw).hexdigest())


@dataclass(frozen=True)
class MixerRow:
    unit: int
    index: int
    numid: int
    control: int
    channels: int
    values: tuple
    minimum_db: float
    maximum_db: float
    at_minimum: bool

    @property
    def interpretation(self):
        if self.at_minimum:
            return f'Mínimo informado pelo driver: {self.minimum_db:g} dB'
        return 'Valores acima do mínimo; ganho físico não verificado'


@dataclass
class MixerDiagnostic:
    files: tuple
    rows: tuple
    clock_source: str
    clock_valid: bool
    warnings: tuple
    ctlerr: int
    extension_channels: int

    def to_dict(self):
        return {'schema': 1, 'historical': True, 'live_connection_checked': False,
                'physical_mapping_confirmed': False, 'real_control_enabled': False,
                **asdict(self)}

    def report(self):
        lines = ['CAPTURAS HISTÓRICAS • conexão ao vivo não consultada',
                 'USB 2708:000a • identidade encontrada no usbmixer e nos descritores.',
                 'A captura amixer não contém identidade USB: a associação depende da procedência dos arquivos.',
                 'Os três arquivos não demonstram simultaneidade nem uma leitura atual.',
                 f'Clock registrado: {self.clock_source}; validade da fonte selecionada: {self.clock_valid}.',
                 f'Unidade 60: 24 controles × 6 valores. Unidade 61: 24 controles × 4 valores.',
                 f'Controles no mínimo: {sum(r.at_minimum for r in self.rows)}/{len(self.rows)}.',
                 'Escala do driver nas unidades 60/61: −127 a 0 dB.',
                 'Zero no amixer é o mínimo dessa escala (−127 dB), não 0 dB.',
                 'Essa interpretação não mede o áudio, não confirma atuação do firmware e não identifica jacks.',
                 'Atenuação no mixer é uma hipótese para ausência de indicação, não uma causa comprovada.',
                 f'Extensão USB 50 anuncia {self.extension_channels} canais antes dos mixers; o ALSA expõe 24 controles por unidade.',
                 'Os descritores não revelam a seleção atual Main Mix / Cue / DAW THRU.',
                 f'ctlerr={self.ctlerr}: política do driver para erros de controles; não é contador de erros.']
        lines.extend('Ressalva: ' + item for item in self.warnings)
        lines += ['PENDÊNCIAS:',
                  '• Validar quais fontes e destinos internos esses controles representam e seu efeito real.',
                  '• Medir sinal em cada conector; AUX e índices ALSA não confirmam saídas físicas.',
                  '• Implementar e validar controle real em etapa própria; executores desta versão continuam bloqueados.',
                  'PROCEDÊNCIA:']
        for item in self.files:
            lines += [item.path, 'SHA-256: ' + item.sha256]
        return '\n'.join(lines)


def _alsa_controls(text):
    controls = {}
    blocks = re.split(r'(?=^numid=)', text, flags=re.M)
    for block in blocks:
        if not block.strip():
            continue
        match = re.match(r"numid=(\d+),iface=(\w+),name='([^']+)'(?:,index=(\d+))?\s*\n", block)
        if not match:
            raise ValueError('Listagem amixer inválida ou com mensagens de erro')
        numid, iface, name, index = match.groups()
        key = (iface, name, int(index or 0))
        metadata = re.search(r'; type=(\w+),access=([^,]+),values=(\d+)([^\n]*)', block)
        current = re.findall(r'^\s*: values=([^\n]+)$', block, re.M)
        if not metadata or len(current) != 1 or key in controls:
            raise ValueError('Controle ALSA duplicado ou incompleto')
        kind, access, count, tail = metadata.groups()
        raw_values = current[0].strip().split(',')
        if len(raw_values) != int(count):
            raise ValueError('Quantidade de valores ALSA divergente')
        if kind == 'BOOLEAN':
            if any(v not in ('on', 'off') for v in raw_values):
                raise ValueError('Booleano ALSA inválido')
            values = tuple(v == 'on' for v in raw_values)
        elif kind in ('INTEGER', 'ENUMERATED'):
            values = tuple(int(v) for v in raw_values)
        else:
            raise ValueError('Tipo ALSA não suportado nesta captura')
        limits = {k: int(v) for k, v in re.findall(r'(min|max)=(-?\d+)', tail)}
        items = tuple((int(i), label) for i, label in re.findall(r"; Item #(\d+) '([^']+)'", block))
        controls[key] = dict(numid=int(numid), kind=kind, values=values, limits=limits, items=items)
    if not controls or len({v['numid'] for v in controls.values()}) != len(controls):
        raise ValueError('Listagem ALSA vazia ou numids duplicados')
    return controls


def _usb_controls(text):
    headers = re.findall(r'USB Mixer: usb_id=0x([0-9a-fA-F]+), ctrlif=(\d+), ctlerr=(\d+)', text)
    if len(headers) != 1 or headers[0][0].lower() != '2708000a' or headers[0][1] != '0':
        raise ValueError('usbmixer não identifica inequivocamente a EVO16 USB 2708:000a')
    result = {}
    for block in re.split(r'(?=^  Unit:)', text, flags=re.M)[1:]:
        match = re.fullmatch(
            r'  Unit: (\d+)\s+Control: name="([^"]+)", index=(\d+)\s+'
            r'Info: id=(\d+), control=(\d+), cmask=0x([0-9a-fA-F]+), channels=(\d+), type="(\w+)"\s+'
            r'Volume: min=(-?\d+), max=(-?\d+), dBmin=(-?\d+), dBmax=(-?\d+)\s*', block)
        if not match:
            raise ValueError('Bloco usbmixer inválido ou incompleto')
        unit, name, index, same_id, control, mask, channels, kind, low, high, db_low, db_high = match.groups()
        if unit != same_id or (name, int(index)) in result:
            raise ValueError('Identidade de controle usbmixer inconsistente')
        result[name, int(index)] = dict(unit=int(unit), control=int(control), mask=int(mask, 16),
            channels=int(channels), kind=kind, low=int(low), high=int(high), db_low=int(db_low), db_high=int(db_high))
    return result, int(headers[0][2])


def _descriptors(text):
    identities = re.findall(r'^Bus .*? ID ([0-9a-fA-F]{4}:[0-9a-fA-F]{4})\b', text, re.M)
    if identities != ['2708:000a']:
        raise ValueError('Descritores não identificam uma única EVO16 USB 2708:000a')
    signatures = []
    for configuration in text.split('  Configuration Descriptor:')[1:]:
        units = {}
        for block in configuration.split('      AudioControl Interface Descriptor:')[1:]:
            block = block.split('    Interface Descriptor:')[0].split('      Endpoint Descriptor:')[0]
            unit = re.search(r'\bbUnitID\s+(\d+)\b', block)
            if not unit:
                continue
            unit = int(unit[1])
            if unit in units:
                raise ValueError('Unidade USB duplicada dentro da configuração')
            subtype = re.search(r'bDescriptorSubtype\s+\d+\s+\((\w+)\)', block)
            channel = re.search(r'bNrChannels\s+(\d+)', block)
            sources = tuple(int(v) for v in re.findall(r'baSourceID\(\d+\)\s+(\d+)', block))
            units[unit] = (subtype[1] if subtype else '', int(channel[1]) if channel else None, sources)
        signatures.append(units)
    if not signatures:
        raise ValueError('Descritores sem configuração USB')
    expected = {50: ('EXTENSION_UNIT', 34, (2, 1)), 60: ('MIXER_UNIT', 6, (50,)),
                61: ('MIXER_UNIT', 4, (50,))}
    for units in signatures:
        if any(units.get(k) != v for k, v in expected.items()):
            raise ValueError('Topologia USB divergente: unidades 50/60/61 não correspondem à captura suportada')
    warnings = []
    if "Couldn't open device" in text:
        warnings.append('lsusb não conseguiu abrir o dispositivo; captura parcial e nomes USB ausentes.')
    if 'Junk at end of descriptor' in text:
        warnings.append('lsusb informou bytes não interpretados nos descritores; rótulos não confirmam roteamento.')
    if len(signatures) > 1:
        warnings.append('Há mais de uma configuração descrita; a listagem não estabelece qual estava ativa.')
    return 34, warnings


def load_mixer_diagnostic(directory):
    directory = Path(directory)
    texts, files = [], []
    for name in ('evo-alsa-controles.txt', 'evo-usbmixer.txt', 'evo-usb-descritores.txt'):
        text, evidence = read_text(directory / name)
        texts.append(text)
        files.append(evidence)
    alsa = _alsa_controls(texts[0])
    usb, ctlerr = _usb_controls(texts[1])
    extension_channels, warnings = _descriptors(texts[2])
    rows = []
    matrix_keys = {key for key in alsa if key[1] == 'Analogue 5 Volume'}
    if matrix_keys != {('MIXER', 'Analogue 5 Volume', i) for i in range(48)}:
        raise ValueError('Esperados 48 controles ALSA distintos das unidades 60/61')
    if {k for k in usb if k[0] == 'Analogue 5 Volume'} != {('Analogue 5 Volume', i) for i in range(48)}:
        raise ValueError('Mapa usbmixer incompleto ou excedente')
    for index in range(48):
        a = alsa['MIXER', 'Analogue 5 Volume', index]
        u = usb['Analogue 5 Volume', index]
        unit, channels = (60, 6) if index < 24 else (61, 4)
        if (u['unit'], u['control'], u['channels'], u['mask'], u['kind']) != (unit, index % 24 + 1, channels, (1 << channels) - 1, 'S16'):
            raise ValueError('Unidade/canais ALSA e USB não correspondem')
        if (u['low'], u['high'], u['db_low'], u['db_high']) != (-32512, 0, -12700, 0):
            raise ValueError('Escala do driver divergente; conversão em dB não validada')
        if a['kind'] != 'INTEGER' or a['limits'] != {'min': 0, 'max': 127} or len(a['values']) != channels:
            raise ValueError('Faixa ou quantidade ALSA incompatível com o usbmixer')
        if any(not 0 <= v <= 127 for v in a['values']):
            raise ValueError('Valor ALSA fora da faixa')
        rows.append(MixerRow(unit, index, a['numid'], u['control'], channels, a['values'],
                             u['db_low'] / 100, u['db_high'] / 100, all(v == 0 for v in a['values'])))
    try:
        clock = alsa['MIXER', 'Audient Clock Selector Clock Source', 0]
        choice, = clock['values']
        expected_sources = ('Audient Internal Clock', 'Audient Optical1 Clock', 'Audient Optical2 Clock')
        if clock['items'] != tuple(enumerate(expected_sources)):
            raise ValueError('Opções do seletor de clock divergentes')
        if clock['kind'] != 'ENUMERATED' or type(choice) is not int or choice not in (0, 1, 2):
            raise ValueError('Seletor de clock inválido')
        source = expected_sources[choice]
        validity = alsa['CARD', source + ' Validity', 0]
        valid, = validity['values']
        if validity['kind'] != 'BOOLEAN':
            raise ValueError('Validade de clock inválida')
    except (KeyError, TypeError) as exc:
        raise ValueError('Informação de clock ausente ou incompleta') from exc
    if ctlerr:
        warnings.append('Driver configurado para ignorar erros de controles; valores exigem confirmação adicional.')
    return MixerDiagnostic(tuple(files), tuple(rows), source, valid, tuple(warnings), ctlerr, extension_channels)
