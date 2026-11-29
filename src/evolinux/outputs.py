"""Oito destinos físicos desconhecidos; planos exclusivamente em memória."""
from dataclasses import dataclass, replace
from decimal import Decimal, localcontext
from .channel_volumes import ChannelPlan, MAP, NODE, parse_capture, same_device
from .pipewire import props, number


class OutputReadError(ValueError):
    def __init__(self, state, message):
        super().__init__(message)
        self.state = state



def plan_channels(capture, indices, db=-3, mute=False, vector='channel_volumes'):
    capture.validate()
    indices = tuple(indices)
    if (len(indices) not in (1, 2) or len(set(indices)) != len(indices)
            or any(type(i) is not int or not 0 <= i < 24 for i in indices)):
        raise ValueError('Selecione um ou dois canais distintos')
    if vector not in ('channel_volumes', 'soft_volumes'):
        raise ValueError('Vetor desconhecido')
    db = Decimal(str(db))
    if not db.is_finite() or not -120 <= db <= 0:
        raise ValueError('Apenas atenuação de −120 a 0 dB')
    values = list(getattr(capture, vector))
    with localcontext() as context:
        context.prec = 40
        factor = Decimal(10) ** (db / 20)
        for i in indices:
            if values[i] != 0:
                values[i] = Decimal(0) if mute else values[i] * factor
    return ChannelPlan(capture, replace(capture, **{vector: tuple(values)}), indices, vector)


@dataclass(frozen=True)
class PhysicalMapping:
    output: int
    logical: str | None = None
    confirmed: bool = False
    evidence: str = ''


class OutputController:
    def __init__(self):
        self.mappings = tuple(PhysicalMapping(i + 1) for i in range(8))
        self.links = [False] * 4
        self.levels = [0.0] * 8
        self.mutes = [False] * 8
        self.capture = None
        self.plan = None
        self.error = 'Sem leitura atual'
        self.state = 'unread'

    def selected(self, index):
        if type(index) is not int or not 0 <= index < 8:
            raise ValueError('Saída inválida')
        return (index // 2 * 2, index // 2 * 2 + 1) if self.links[index // 2] else (index,)

    def simulate(self, index, db=None, mute=None):
        selected = self.selected(index)
        if db is not None:
            value = Decimal(str(db))
            if not value.is_finite() or not -120 <= value <= 0:
                raise ValueError('Atenuação inválida')
        if mute is not None and type(mute) is not bool:
            raise ValueError('Mute inválido')
        for i in selected:
            if db is not None:
                self.levels[i] = float(db)
            if mute is not None:
                self.mutes[i] = mute

    def update(self, capture=None, error='', state=None):
        self.plan = None  # Nova leitura sempre invalida a prévia.
        self.capture = None
        self.error = str(error) or 'Sem leitura atual'
        self.state = state or getattr(error, 'state', 'unread')
        if capture is not None:
            capture.validate()
            self.capture = capture
            self.error = ''
            self.state = 'connected'

    def prepare(self, index, current):
        if self.capture is None:
            raise ValueError(self.error)
        same_device(self.capture, current)
        if current != self.capture:
            raise ValueError('Estado mudou; atualizar leitura')
        mappings = [self.mappings[i] for i in self.selected(index)]
        if any(not m.confirmed or not m.evidence or m.logical not in MAP for m in mappings):
            raise ValueError('Mapeamento físico NÃO CONFIRMADO')
        self.plan = plan_channels(current, [MAP.index(m.logical) for m in mappings])
        return self.plan


class PipeWireExecutor:
    """Interface reservada: não possui transporte de escrita nesta etapa."""
    enabled = False

    def execute(self, plan, current, authorized=False):
        raise PermissionError('Escrita PipeWire bloqueada na etapa 7, inclusive com autorização')


def read_current(snapshot, runner=None):
    """Descobre ID atual; apenas info/enum-params. Revalida a sessão após ler."""
    import subprocess
    if isinstance(snapshot, Exception) or snapshot.errors:
        raise OutputReadError('inaccessible', 'PipeWire inacessível: ' +
                              (str(snapshot) if isinstance(snapshot, Exception) else '; '.join(snapshot.errors)))
    candidates = [n for n in snapshot.nodes
                  if props(n).get('media.class') == 'Audio/Sink']
    if len(candidates) != 1:
        if not candidates and not snapshot.devices and not snapshot.nodes:
            raise OutputReadError('disconnected', 'EVO 16 desconectada: ausente no snapshot PipeWire')
        raise OutputReadError('observed', 'EVO 16 observada; nó de saída ausente ou ambíguo; leitura não confirmada')
    node = candidates[0]
    identity = number(node['id'])
    serial = str(props(node).get('object.serial', ''))
    if identity is None or not serial:
        raise OutputReadError('observed', 'EVO 16 observada; identidade de sessão incompleta')
    run = runner or subprocess.run
    def read(*args):
        result = run(['pw-cli', *args], capture_output=True, text=True, timeout=3,
                     check=False, env=None)
        if result.returncode:
            raise OutputReadError('observed', 'EVO 16 observada; falha de leitura pw-cli: ' + result.stderr.strip())
        return result.stdout
    try:
        return _read_node(read, identity, serial)
    except OutputReadError:
        raise
    except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
        raise OutputReadError('observed', 'EVO 16 observada; leitura indisponível: ' + str(exc)) from exc


def _read_node(read, identity, serial):
    info = read('info', str(identity))
    params = read('enum-params', str(identity), 'Props')
    capture = parse_capture(info + '\n' + params)
    after = parse_capture(read('info', str(identity)) + '\n' + params)
    same_device(capture, after)
    p = dict(capture.identity)
    if p['object.id'] != str(identity) or p['object.serial'] != serial:
        raise ValueError('Nó foi substituído durante a leitura')
    return capture
