"""Diagnóstico somente leitura: um snapshot JSON via pw-dump, sem shell."""
from dataclasses import dataclass
import json
import subprocess


@dataclass(frozen=True)
class Snapshot:
    devices: tuple = ()
    nodes: tuple = ()
    ports: tuple = ()
    links: tuple = ()
    rates: tuple = ()
    errors: tuple = ()

    @property
    def inputs(self):
        return sum(p['role'] == 'captura' for p in self.ports)

    @property
    def outputs(self):
        return sum(p['role'] == 'reprodução' for p in self.ports)


def props(obj):
    return obj.get('info', {}).get('props', {})


def number(value):
    """IDs USB PipeWire são hexadecimais com 0x; números JSON são decimais."""
    try:
        return int(value, 16 if value.lower().startswith('0x') else 10) if isinstance(value, str) else int(value)
    except (ValueError, TypeError, AttributeError):
        return None


def matches(p):
    return number(p.get('device.vendor.id')) == 0x2708 and number(p.get('device.product.id')) == 0x000a


def truth(value):
    return value is True or str(value).lower() == 'true'


def parse_dump(data, cards=()):
    """Associa Device → Node → Port → Link por IDs globais, nunca por nome."""
    if not isinstance(data, list) or any(not isinstance(o, dict) or 'id' not in o or
            not isinstance(o.get('info', {}), dict) or
            not isinstance(o.get('info', {}).get('props', {}), dict) for o in data):
        raise ValueError('Snapshot PipeWire inválido')
    def kind(obj, name):
        return obj.get('type', '').split(':')[-1] == name
    def card_match(p):
        return any(number(p.get(key)) in cards for key in ('api.alsa.card', 'api.alsa.pcm.card', 'alsa.card'))
    devices = tuple(o for o in data if kind(o, 'Device') and (matches(props(o)) or card_match(props(o))))
    device_ids = {number(o['id']) for o in devices}
    nodes = tuple(o for o in data if kind(o, 'Node') and
                  (number(props(o).get('device.id')) in device_ids or matches(props(o)) or card_match(props(o)) or
                   props(o).get('node.name') == 'alsa_output.usb-Audient_Audient_EVO16-00.pro-output-0'))
    node_ids = {number(o['id']) for o in nodes}
    node_map = {number(o['id']): o for o in data if kind(o, 'Node')}
    port_map = {number(o['id']): o for o in data if kind(o, 'Port')}
    ports = []
    for obj in port_map.values():
        p = props(obj)
        node = node_map.get(number(p.get('node.id')), {})
        if number(p.get('node.id')) not in node_ids:
            continue
        direction = p.get('port.direction', obj.get('info', {}).get('direction', '?'))
        media = str(props(node).get('media.class', ''))
        audio = (media.startswith('Audio/') or 'audio.channel' in p or
                 'audio' in str(p.get('format.dsp', '')).lower()) and not truth(p.get('port.control'))
        monitor = truth(p.get('port.monitor'))
        role = 'outro'
        if audio:
            if monitor:
                role = 'monitor'
            elif direction == 'out' and media.startswith('Audio/Source'):
                role = 'captura'
            elif direction == 'in' and media.startswith('Audio/Sink'):
                role = 'reprodução'
        ports.append(dict(id=obj['id'], node=p.get('node.id'), name=p.get('port.name', '?'),
                          alias=p.get('port.alias', ''), channel=p.get('audio.channel', '?'),
                          direction=direction, role=role, properties=p))
    port_ids = {number(p['id']) for p in ports}
    def endpoint(identity):
        port = port_map.get(number(identity), {})
        p = props(port)
        node = node_map.get(number(p.get('node.id')), {})
        return f"{props(node).get('node.name', p.get('node.id', '?'))}:{p.get('port.name', '?')} [ID {identity}]"
    links = []
    for obj in data:
        if not kind(obj, 'Link'):
            continue
        info, p = obj.get('info', {}), props(obj)
        source = info.get('output-port-id', p.get('link.output.port'))
        target = info.get('input-port-id', p.get('link.input.port'))
        if number(source) in port_ids or number(target) in port_ids:
            links.append(dict(id=obj['id'], source_id=source, target_id=target,
                              source=endpoint(source), target=endpoint(target), state=info.get('state', '?')))
    rates = []
    for obj in nodes:
        label = f"Node {obj['id']}"
        p = props(obj)
        for key in ('audio.rate', 'node.rate'):
            if key in p:
                rates.append((label, key, p[key]))
        for fmt in obj.get('info', {}).get('params', {}).get('Format', []):
            if isinstance(fmt, dict) and 'rate' in fmt:
                rates.append((label, 'Format.rate (negociado)', fmt['rate']))
    # Clock do grafo é contexto; não representa a medição do clock físico USB.
    for obj in data:
        if not kind(obj, 'Metadata'):
            continue
        metadata_props = obj.get('props', props(obj))
        if metadata_props.get('metadata.name') != 'settings':
            continue
        for entry in obj.get('metadata', []):
            if (entry.get('subject', 0) == 0 and entry.get('key') in
                    ('clock.rate', 'clock.force-rate', 'clock.quantum', 'clock.allowed-rates')):
                rates.append(('Grafo PipeWire', entry['key'], entry.get('value')))
    return Snapshot(devices, nodes, tuple(ports), tuple(links), tuple(rates))


def probe(*, timeout=5):
    try:
        result = subprocess.run(['pw-dump'], capture_output=True, text=True,
                                timeout=timeout, check=False)
        if result.returncode:
            return Snapshot(errors=(f'pw-dump: {result.stderr.strip() or result.returncode}',))
        from .hardware import detect_devices
        try:
            cards = tuple(c for device in detect_devices() for c in device.cards)
        except OSError:
            cards = ()  # USB IDs no dump continuam suficientes.
        return parse_dump(json.loads(result.stdout), cards)
    except (OSError, subprocess.TimeoutExpired, ValueError, TypeError, AttributeError) as exc:
        return Snapshot(errors=(f'PipeWire indisponível: {exc}',))
