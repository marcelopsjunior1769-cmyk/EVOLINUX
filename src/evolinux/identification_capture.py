"""Importação histórica e prévia textual; nenhum transporte ou consulta ao hardware."""
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import shlex
import wave

CHANNELS = [f'AUX{i}' for i in range(24)]
WAV_SHA256 = '5aa6ce6d9b22de7269e8192409a52de7acf4b15cd5ceda0f1d7a06f1532f9eb1'
DEFAULT_WAV = Path(__file__).resolve().parents[2] / 'docs/stage9/aux0-candidato-m60.wav'


def props(obj):
    return obj.get('info', {}).get('props', {})


@dataclass
class CapturePreview:
    path: Path
    digest: str
    node: dict
    device: dict
    ports: list
    links: list
    objects: dict
    warnings: list
    clock: list

    def report(self):
        n = self.node
        p = props(n)
        params = n['info'].get('params', {})
        values = next(v for v in params['Props'] if 'channelVolumes' in v)
        lines = ['CAPTURA HISTÓRICA • arquivo local • NÃO é conexão ao vivo',
                 f'Arquivo: {self.path}', f'SHA-256: {self.digest}',
                 'A importação não consulta hardware nem confirma presença atual.',
                 f'EVO16 USB 2708:000a • ALSA {props(self.device).get("alsa.card", "não informado")}',
                 f'Destino: {p["node.name"]}',
                 f'ID na captura: {n["id"]} • serial: {p.get("object.serial")} • estado: {n["info"].get("state")}',
                 'Perfil registrado: ' + json.dumps(self.device['info'].get('params', {}).get('Profile', []), ensure_ascii=False),
                 '24 canais lógicos AUX; conectores físicos NÃO CONFIRMADOS.',
                 'Volumes e mutes registrados (não são medição de sinal):']
        for key in ('volume', 'mute', 'softMute', 'monitorMute'):
            lines.append(f'{key}: {values.get(key, "não informado")}')
        for i, channel in enumerate(CHANNELS):
            row = [f'{channel}: channelVolumes={values["channelVolumes"][i]}']
            for key in ('softVolumes', 'monitorVolumes'):
                row.append(f'{key}={values[key][i]}' if key in values else f'{key}=não informado')
            lines.append(' • '.join(row))
        lines += ['Capacidade anunciada EnumFormat: ' + json.dumps(params.get('EnumFormat', [])),
                  'Formato negociado Format: ' + json.dumps(params.get('Format', [])),
                  'Configuração PortConfig: ' + json.dumps(params.get('PortConfig', [])),
                  'Clock do grafo registrado: ' + json.dumps(self.clock),
                  'Format vazio não comprova formato/taxa ativos; EnumFormat anuncia capacidade.',
                  'Clock do grafo não comprova clock físico da EVO.',
                  'Parâmetros Props completos: ' + json.dumps(params.get('Props', [])),
                  f'Portas do sink: {len(self.ports)} (reprodução e monitores separados):']
        for port in sorted(self.ports, key=lambda x: (props(x).get('port.direction', ''), props(x).get('port.id', 0))):
            q = props(port)
            lines.append(f'ID {port["id"]} • {q.get("port.direction")} • {q.get("port.name")} • {q.get("audio.channel")} • monitor={q.get("port.monitor", False)} • ' + json.dumps({k: v for k, v in port['info'].get('params', {}).items() if k in ('Format', 'EnumFormat')}))
        related = [link for link in self.links if n['id'] in (link['info'].get('input-node-id'), link['info'].get('output-node-id'))]
        lines.append(f'Links do sink/monitores: {len(related)}; links totais na captura: {len(self.links)}')
        for link in self.links:
            info = link['info']
            def endpoint(direction):
                node_id = info.get(f'{direction}-node-id')
                return f'{node_id} ({props(self.objects.get(node_id, {})).get("node.name", "desconhecido")}), porta {info.get(f"{direction}-port-id")}'
            lines.append(f'Link {link["id"]}: {endpoint("output")} → {endpoint("input")} • estado={info.get("state")}')
        lines += ['Ressalva JSON: ' + warning for warning in self.warnings]
        return '\n'.join(lines)

    def preview(self, wav_path=DEFAULT_WAV):
        path = Path(wav_path)
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != WAV_SHA256:
            raise ValueError('WAV diferente do artefato AUX0 validado; prévia bloqueada')
        with wave.open(str(path), 'rb') as wav:
            if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate(), wav.getnframes()) != (24, 3, 48000, 48000):
                raise ValueError('Formato WAV inválido')
        command = shlex.join(['timeout', '--signal=INT', '--kill-after=1s', '5s',
            'pw-play', '--verbose', '--target=' + props(self.node)['node.name'],
            '--channel-map=' + ','.join(CHANNELS),
            '--properties={ node.dont-fallback = true node.dont-reconnect = true stream.dont-remix = true channelmix.disable = true channelmix.normalize = false resample.disable = true }', str(path.resolve())])
        return ('PRÉVIA SOMENTE • NÃO EXECUTADA • reprodução e escrita bloqueadas\n'
                'WAV validado por SHA-256: 1 s, PCM24/48 kHz, 1 kHz, pico −60 dBFS, fades 10 ms.\n'
                'AUX0 candidato; demais 23 posições em zero digital.\n' + command + '\n\n'
                'CONDIÇÕES PENDENTES:\n'
                '• Revalidar identidade, mapa, volumes, mutes, links e formato na sessão ao vivo.\n'
                '• Comprovar negociação e ligações das 24 posições na próxima execução; registro histórico não substitui essa verificação.\n'
                '• Documentar matriz interna; AUX0 não comprova jack 1 nem exclusividade.\n'
                '• Confirmar conectores/cabos, destinos de monitoração e condições de segurança da etapa 9.\n'
                '• Confirmar tipo/limiar dos indicadores da mesa: −60 dBFS pode não acendê-los; ausência é inconclusiva.\n'
                '• Autorização futura específica para reprodução e eventuais links temporários.\n'
                'Esta prévia não libera executores nem altera configurações do sink.')


def read_capture_file(path, limit=32 * 1024 * 1024):
    """Leitura limitada de arquivo local. Nunca abre dispositivo ou subprocesso."""
    with Path(path).open('rb') as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError('Captura excede o limite de 32 MiB')
    return raw


def decode_documents(raw):
    """Um snapshot ou a sequência de arrays JSON produzida por pw-dump -m."""
    warnings = []
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                if result[key] != value:
                    raise ValueError(f'Chave JSON duplicada com valores diferentes: {key}')
                warnings.append(f'chave duplicada idêntica: {key}')
            result[key] = value
        return result
    def invalid(value):
        raise ValueError(f'Número JSON inválido: {value}')
    decoder = json.JSONDecoder(object_pairs_hook=pairs, parse_constant=invalid)
    source = raw.decode('utf-8-sig')
    documents, offset = [], 0
    while offset < len(source):
        if source[offset].isspace():
            offset += 1
            continue
        document, offset = decoder.raw_decode(source, offset)
        if not isinstance(document, list):
            raise ValueError('Esperado array JSON de objetos PipeWire')
        documents.append(document)
    if not documents:
        raise ValueError('Captura vazia')
    return documents, list(dict.fromkeys(warnings))


def load_capture(path):
    path = Path(path)
    raw = read_capture_file(path)
    documents, warnings = decode_documents(raw)
    if len(documents) != 1:
        raise ValueError('Registro de eventos: use a aba Mixer e teste registrado')
    return capture_from_objects(documents[0], path, hashlib.sha256(raw).hexdigest(), warnings)


def capture_from_objects(objects, path, digest, warnings=()):
    """Valida um estado completo, inclusive quando reconstruído de eventos."""
    path = Path(path)
    try:
        if not isinstance(objects, list) or not all(isinstance(x, dict) and type(x.get('id')) is int for x in objects):
            raise ValueError('Esperada lista de objetos PipeWire com IDs inteiros')
        index = {x['id']: x for x in objects}
        if len(index) != len(objects):
            raise ValueError('IDs duplicados na captura')
        devices = [x for x in objects if x.get('type', '').endswith(':Device') and
                   str(props(x).get('device.vendor.id')).lower() == '0x2708' and
                   str(props(x).get('device.product.id')).lower() == '0x000a']
        if len(devices) != 1:
            raise ValueError('EVO16 ausente ou identidade USB ambígua')
        device = devices[0]
        nodes = [x for x in objects if x.get('type', '').endswith(':Node') and
                 props(x).get('device.id') == device['id'] and props(x).get('media.class') == 'Audio/Sink' and
                 props(x).get('node.name') == 'alsa_output.usb-Audient_Audient_EVO16-00.pro-output-0']
        if len(nodes) != 1:
            raise ValueError('Saída EVO16 pro-output-0 ausente ou ambígua')
        node = nodes[0]
        params = node['info']['params']
        values = [v for v in params['Props'] if 'channelVolumes' in v]
        if len(values) != 1 or values[0].get('channelMap') != CHANNELS or props(node).get('audio.channels') != 24 or props(node).get('audio.position') != ','.join(CHANNELS):
            raise ValueError('Mapa/quantidade de canais incompatível com AUX0–23')
        formats = list(params.get('EnumFormat', [])) + list(params.get('Format', []))
        formats += [v['format'] for v in params.get('PortConfig', []) if 'format' in v]
        for fmt in formats:
            if ('channels' in fmt and fmt['channels'] != 24) or ('position' in fmt and fmt['position'] != CHANNELS):
                raise ValueError('Formato anuncia mapa/quantidade divergente de AUX0–23')
        for key in ('channelVolumes', 'softVolumes', 'monitorVolumes'):
            if key not in values[0] and key != 'channelVolumes':
                continue
            vector = values[0][key]
            if len(vector) != 24 or any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in vector):
                raise ValueError(f'Vetor inválido: {key}')
        for key in ('mute', 'softMute', 'monitorMute'):
            if key in values[0] and type(values[0][key]) is not bool:
                raise ValueError(f'Mute inválido: {key}')
        ports = [x for x in objects if x.get('type', '').endswith(':Port') and props(x).get('node.id') == node['id']]
        playback = sorted([x for x in ports if props(x).get('port.direction') == 'in'], key=lambda x: props(x).get('port.id', -1))
        if [props(x).get('audio.channel') for x in playback] != CHANNELS or [props(x).get('port.id') for x in playback] != list(range(24)):
            raise ValueError('Portas de reprodução incompatíveis com mapa AUX0–23')
        links = [x for x in objects if x.get('type', '').endswith(':Link')]
        for link in links:
            for direction in ('input', 'output'):
                info = link['info']
                port = index[info[f'{direction}-port-id']]
                remote_node = index[info[f'{direction}-node-id']]
                if (port.get('type') != 'PipeWire:Interface:Port' or
                    remote_node.get('type') != 'PipeWire:Interface:Node' or
                    props(port).get('port.direction') != {'input': 'in', 'output': 'out'}[direction] or
                    props(port).get('node.id') != info[f'{direction}-node-id']):
                    raise ValueError('Extremos de link inconsistentes')
        clock = [entry for x in objects if x.get('type', '').endswith(':Metadata') for entry in x.get('metadata', []) if entry.get('key', '').startswith('clock.')]
        return CapturePreview(path.resolve(), digest, node, device, ports, links, index, list(warnings), clock)
    except (KeyError, TypeError, AttributeError, StopIteration) as exc:
        raise ValueError('Estrutura da captura PipeWire inválida ou incompleta') from exc
