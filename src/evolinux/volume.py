"""Simulação e planejamento puros. Não há executor PipeWire neste módulo."""
from dataclasses import dataclass
import math
from .pipewire import number, props


def valid_vector(value):
    return (isinstance(value, list) and bool(value) and
            all(type(v) in (int, float) and math.isfinite(v) and v >= 0 for v in value))


@dataclass(frozen=True)
class Output:
    node_id: int
    serial: str
    name: str
    channel_map: tuple
    soft_volumes: tuple
    evidence: str

    @property
    def pairs(self):
        return tuple((i, i + 1) for i in range(0, len(self.soft_volumes) - 1, 2))


def inspect_outputs(snapshot):
    """Apenas nós Sink associados à EVO pelo parser de identidade existente.

    channelVolumes/volume não bastam para garantir processamento por software.
    softVolumes + mapa explícito permitem apenas um plano candidato, nunca prova
    de permissão de escrita, independência efetiva ou associação física.
    """
    outputs = []
    if snapshot.errors:
        return ()
    for node in snapshot.nodes:
        p = props(node)
        if not str(p.get('media.class', '')).startswith('Audio/Sink'):
            continue
        identity = number(node['id'])
        if identity is None:
            continue
        params = node.get('info', {}).get('params', {})
        entries = params.get('Props', []) if isinstance(params, dict) else []
        entries = entries if isinstance(entries, list) else []
        # Mais de um objeto Props é ambíguo; não juntar arrays de objetos distintos.
        values = entries[0] if len(entries) == 1 and isinstance(entries[0], dict) else {}
        volumes, mapping = values.get('softVolumes'), values.get('channelMap')
        usable = (valid_vector(volumes) and isinstance(mapping, list) and
                  len(mapping) == len(volumes) and all(isinstance(c, (str, int)) for c in mapping)
                  and len({str(c) for c in mapping}) == len(mapping))
        evidence = ('Candidato: softVolumes por canal e channelMap; escrita e efeito não verificados'
                    if usable else 'Investigar: faltam softVolumes/mapa inequívocos; volume global ou channelVolumes não comprovam software')
        outputs.append(Output(identity, str(p.get('object.serial', '')), str(p.get('node.name', '?')),
                              tuple(mapping) if usable else (), tuple(volumes) if usable else (), evidence))
    return tuple(outputs)


@dataclass(frozen=True)
class Plan:
    destination: str
    db: float
    linear: float
    operation: str
    payload: dict | None
    warning: str
    executable: bool = False


def plan_volume(db, output=None, pair=(0, 1), label='Destino virtual'):
    if type(db) not in (float, int) or not math.isfinite(db) or not -60 <= db <= 0:
        raise ValueError('Volume deve estar entre -60 e 0 dB')
    linear = 10 ** (db / 20)
    if output is None:
        return Plan(label, db, linear, 'Simular atenuação estéreo local',
                    None, 'Sem destino PipeWire; nenhum áudio é produzido')
    if (not output.soft_volumes or len(output.channel_map) != len(output.soft_volumes)
            or len(pair) != 2 or any(type(i) is not int for i in pair)
            or len(set(pair)) != 2 or any(i < 0 or i >= len(output.soft_volumes) for i in pair)):
        raise ValueError('Par ou metadados indisponíveis')
    volumes = list(output.soft_volumes)
    for i in pair:
        if volumes[i] != 0:
            volumes[i] = linear
    return Plan(f'{output.name} • nó {output.node_id} • serial {output.serial or "desconhecido"} • '
                f'índices {pair} / {tuple(output.channel_map[i] for i in pair)}', db, linear,
                'Planejar Node.set_param(Props): softVolumes', {'softVolumes': volumes},
                'NÃO EXECUTADO. Requer nova leitura, identidade/serial, permissões, teste de independência '
                'e autorização; vetor preserva demais canais do snapshot, sujeito a concorrência')


class VolumeSimulation:
    def __init__(self):
        self.levels = {**{f'Par lógico {i + 1:02d}': 0.0 for i in range(12)},
                       'Fone 1 (destino não verificado)': 0.0,
                       'Fone 2 (destino não verificado)': 0.0}

    def set_level(self, name, db):
        if name not in self.levels:
            raise ValueError('Controle desconhecido')
        plan_volume(db)
        self.levels[name] = float(db)
