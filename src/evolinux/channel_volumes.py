"""Etapa 6: captura textual e planos imutáveis, sem transporte de escrita."""
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation, localcontext
import re

MAP = tuple(f'AUX{i}' for i in range(24))
NODE = 'alsa_output.usb-Audient_Audient_EVO16-00.pro-output-0'
IDENTITY_KEYS = ('alsa.components', 'alsa.id', 'media.class', 'node.name',
                 'api.alsa.pcm.stream', 'device.profile.name', 'object.serial',
                 'object.id', 'device.id', 'api.alsa.path')
EXPECTED = {'alsa.components': 'USB2708:000a', 'alsa.id': 'EVO16',
            'media.class': 'Audio/Sink', 'node.name': NODE,
            'api.alsa.pcm.stream': 'playback', 'device.profile.name': 'pro-output-0',
            'audio.channels': '24', 'audio.position': ','.join(MAP)}


@dataclass(frozen=True)
class Capture:
    identity: tuple
    channel_map: tuple
    channel_volumes: tuple
    soft_volumes: tuple
    # Todo o texto é mantido para comparação conservadora de propriedades extras.
    source: str

    def validate(self):
        p = dict(self.identity)
        if any(p.get(k) != v for k, v in EXPECTED.items()):
            raise ValueError('Identidade EVO 16 / perfil / posição incompatível')
        if any(not p.get(k) for k in IDENTITY_KEYS):
            raise ValueError('Identidade de sessão incompleta')
        if self.channel_map != MAP:
            raise ValueError('Mapa deve ser exatamente AUX0…AUX23, na ordem capturada')
        for vector in (self.channel_volumes, self.soft_volumes):
            if len(vector) != 24 or any(not isinstance(v, Decimal) or not v.is_finite()
                                        or v < 0 or v > 10 for v in vector):
                raise ValueError('Vetor inválido: esperados 24 volumes finitos entre 0 e 10')


def parse_capture(text):
    """Lê pw-cli info + enum-params capturados; aceita vírgula decimal.

    Não confunde PropInfo com Props nem combina vetores de objetos diferentes.
    Capturas concatenadas/ambíguas são rejeitadas.
    """
    properties = {}
    for key, value in re.findall(r'^\s*\*?\s*([\w.]+)\s*=\s*"([^"\n]*)"\s*$', text, re.M):
        if key in properties:
            raise ValueError(f'Propriedade duplicada: {key}')
        properties[key] = value
    found = []
    for block in re.split(r'(?m)^\s*Object:', text)[1:]:
        if not re.match(r'[^\n]*type Spa:Pod:Object:Param:Props\s', block):
            continue
        vectors = {}
        for key, body in re.findall(
                r'Prop: key Spa:Pod:Object:Param:Props:(channelVolumes|softVolumes|channelMap)\s[^\n]*\n(.*?)(?=\n\s*Prop:|\Z)',
                block, re.S):
            if key in vectors:
                raise ValueError(f'Vetor duplicado: {key}')
            lines = body.strip().splitlines()
            expected_type = 'Id' if key == 'channelMap' else 'Float'
            if not lines or not re.fullmatch(r'Array: child.size 4, child.type Spa:' + expected_type, lines[0].strip()):
                raise ValueError('Tipo de array inválido')
            values = []
            for line in lines[1:]:
                if key == 'channelMap':
                    match = re.fullmatch(r'\s*Id (\d+)\s+\(Spa:Enum:AudioChannel:(AUX\d+)\)\s*', line)
                    if not match or int(match[1]) != 4096 + int(match[2][3:]):
                        raise ValueError('ID e nome de canal incompatíveis')
                    values.append(match[2])
                else:
                    match = re.fullmatch(r'\s*Float ([+-]?\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?)\s*', line)
                    if not match:
                        raise ValueError('Valor Float inválido')
                    try:
                        values.append(Decimal(match[1].replace(',', '.')))
                    except InvalidOperation as exc:
                        raise ValueError('Decimal inválido') from exc
            vectors[key] = tuple(values)
        if vectors:
            found.append(vectors)
    if len(found) != 1 or set(found[0]) != {'channelVolumes', 'softVolumes', 'channelMap'}:
        raise ValueError('Esperado um único objeto Props contendo os três vetores')
    v = found[0]
    result = Capture(tuple(sorted(properties.items())), v['channelMap'],
                     v['channelVolumes'], v['softVolumes'], text)
    result.validate()
    return result


def same_device(before, after):
    before.validate()
    after.validate()
    if before.identity != after.identity or before.channel_map != after.channel_map:
        raise ValueError('Identidade, sessão ou mapa mudou; plano invalidado')


@dataclass(frozen=True)
class Difference:
    index: int
    channel: str
    before: Decimal
    after: Decimal
    selected: bool


@dataclass(frozen=True)
class ChannelPlan:
    before: Capture
    after: Capture
    pair: tuple
    vector: str
    executable: bool = False

    def comparison(self, observed=None):
        """Compara leitura posterior opcional; rejeita qualquer divergência numérica.

        Tolerância zero nesta etapa offline; eventual float32 real exige política
        explícita, sem enfraquecer a preservação dos canais não selecionados.
        """
        actual = self.after if observed is None else observed
        same_device(self.before, actual)
        if (actual.channel_volumes != self.after.channel_volumes or
                actual.soft_volumes != self.after.soft_volumes):
            raise ValueError('Valores posteriores divergem do plano; não restaurar automaticamente')
        old, new = getattr(self.before, self.vector), getattr(actual, self.vector)
        return tuple(Difference(i, MAP[i], old[i], new[i], i in self.pair) for i in range(24))

    def restore(self, current):
        """Restauração em memória; só aceita o estado posterior exato, sem concorrência.

        Nada é aplicado ao sistema. Propriedades extras também precisam coincidir.
        """
        self.comparison(current)
        if current.source != self.after.source:
            raise ValueError('Contexto capturado mudou; restauração requer revisão')
        return self.before


def plan_reduction(capture, pair_number, vector='channel_volumes'):
    capture.validate()
    if type(pair_number) is not int or not 1 <= pair_number <= 12:
        raise ValueError('Escolha um par lógico de 1 a 12')
    if vector not in ('channel_volumes', 'soft_volumes'):
        raise ValueError('Vetor não permitido')
    pair = (2 * (pair_number - 1), 2 * (pair_number - 1) + 1)
    values = list(getattr(capture, vector))
    with localcontext() as ctx:
        ctx.prec = 40
        factor = Decimal(10) ** (Decimal(-3) / 20)
        for i in pair:
            # Zero e os outros 22 objetos Decimal são preservados sem recálculo.
            if values[i] != 0:
                values[i] = values[i] * factor
    after = replace(capture, **{vector: tuple(values)})
    return ChannelPlan(capture, after, pair, vector)
