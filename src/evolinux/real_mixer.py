"""Projeção de metadados para a GUI; não abre dispositivos ou streams."""
from dataclasses import dataclass
import re
from typing import Protocol
from .pipewire import number


@dataclass(frozen=True)
class MeterReading:
    node_id: int
    port_id: int
    peak: float | None = None  # None é indisponível, nunca silêncio medido.


class MeterSource(Protocol):
    """Contrato futuro; nenhuma implementação de captura nesta etapa.

    IDs valem apenas para o snapshot/sessão atual. Leituras futuras devem
    descartar IDs removidos e invalidar valores após falhas ou desconexões.
    """
    def readings(self) -> tuple[MeterReading, ...]: ...


@dataclass(frozen=True)
class Channel:
    node_id: object
    port_id: object
    name: str
    alias: str
    position: str
    family: str
    evidence: str
    connections: str
    meter: str = 'Indisponível • captura não implementada'


def classification(port):
    """Um rótulo explícito é evidência de metadado, não valida o conector."""
    labels = ' '.join(str(port.get(k, '')) for k in ('name', 'alias'))
    digital = re.search(r'(?i)\b(ADAT|S/?PDIF|AES(?:3)?|digital)\b', labels)
    analog = re.search(r'(?i)\b(analog|analogue|analógico|analógica)\b', labels)
    if digital and analog:
        return 'Não identificado', 'Rótulos conflitantes; conector não verificado'
    if digital or analog:
        match = digital or analog
        return ('Digital' if digital else 'Analógico'), f'Rótulo: {match.group()} • conector não verificado'
    return 'Não identificado', 'Sem rótulo físico explícito; AUX/FL/FR e índices são lógicos'


def channels(snapshot, role):
    rows = []
    def order(port):
        # Ordenação natural do nome; não representa numeração física.
        return (str(port['node']), tuple((0, int(t)) if t.isdigit() else (1, t.lower())
                for t in re.split(r'(\d+)', port['name'])), str(port['id']))
    for port in sorted((p for p in snapshot.ports if p['role'] == role), key=order):
        attached = []
        for link in snapshot.links:
            if number(port['id']) in (number(link.get('source_id')), number(link.get('target_id'))):
                attached.append(f"#{link['id']} {link['source']} → {link['target']} [{link['state']}]")
        family, evidence = classification(port)
        rows.append(Channel(port['node'], port['id'], port['name'], port['alias'],
                            str(port['channel']), family, evidence,
                            '; '.join(attached) or 'Sem links no snapshot'))
    return tuple(rows)
