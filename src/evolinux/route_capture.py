"""Reconstrução offline de pw-dump -m. Links não são medições de áudio."""
from copy import deepcopy
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re

from .identification_capture import (CHANNELS, capture_from_objects, decode_documents,
                                     props, read_capture_file)


NODE = 'PipeWire:Interface:Node'
LINK = 'PipeWire:Interface:Link'
WAV_NAME = 'aux0-candidato-m60.wav'


def _merge_event(state, event):
    if not isinstance(event, dict) or type(event.get('id')) is not int:
        raise ValueError('Evento PipeWire sem ID inteiro')
    key = event['id']
    if 'info' in event and event['info'] is None:
        state.pop(key, None)
        return
    if 'info' in event and not isinstance(event['info'], dict):
        raise ValueError('info inválido no evento PipeWire')
    for name in ('props', 'params'):
        if name in event.get('info', {}) and not isinstance(event['info'][name], dict):
            raise ValueError('props/params inválidos no evento')
    old = state.get(key, {})
    serial = props(event).get('object.serial')
    if (event.get('type') and old.get('type') != event['type']) or (
        serial is not None and props(old).get('object.serial') not in (None, serial)):
        state[key] = {}
    obj = state.setdefault(key, {})
    for field, value in event.items():
        if field != 'info':
            obj[field] = deepcopy(value)
            continue
        info = obj.setdefault('info', {})
        for name, item in value.items():
            if name in ('props', 'params'):
                if not isinstance(item, dict):
                    raise ValueError('props/params inválidos no evento')
                info.setdefault(name, {}).update(deepcopy(item))
            else:
                info[name] = deepcopy(item)


def _is_test_player(obj):
    p = props(obj)
    return (obj.get('type') == NODE and p.get('application.name') == 'pw-play' and
            p.get('media.class') == 'Stream/Output/Audio' and
            Path(str(p.get('media.filename', ''))).name == WAV_NAME)


def _endpoint(capture, info, direction):
    node = capture.objects.get(info.get(direction + '-node-id'), {})
    port = capture.objects.get(info.get(direction + '-port-id'), {})
    return f'{props(node).get("node.name", "?")}:{props(port).get("port.name", "?")}'


@dataclass
class RouteDiagnostic:
    capture: object
    player: dict
    block: int
    block_count: int
    rows: list
    confirmed: bool
    conflicts: list
    player_log: str
    player_log_digest: str
    player_log_status: str

    @property
    def concurrent_links(self):
        return [link for link in self.capture.links
                if link['info'].get('input-node-id') == self.capture.node['id'] and
                link['info'].get('output-node-id') != self.player['id']]

    def to_dict(self):
        return dict(schema=1, historical=True, live_connection_checked=False,
            physical_mapping_confirmed=False, real_control_enabled=False,
            path=str(self.capture.path), sha256=self.capture.digest, block=self.block,
            block_count=self.block_count, player_id=self.player['id'],
            sink_name=props(self.capture.node)['node.name'], logical_links_confirmed=self.confirmed,
            rows=self.rows, conflicts=self.conflicts, concurrent_links=self.concurrent_links,
            player_log=self.player_log, player_log_sha256=self.player_log_digest,
            player_log_status=self.player_log_status)

    def report(self):
        capture = self.capture
        active = sum(row['matching_active'] for row in self.rows)
        status = ('24 ligações correspondentes confirmadas no trecho registrado' if self.confirmed else
                  'Ligações lógicas NÃO CONFIRMADAS integralmente')
        lines = ['REGISTRO HISTÓRICO • NÃO é conexão ao vivo', status,
                 f'Bloco {self.block} de {self.block_count}; ligações correspondentes ativas: {active}/24.',
                 f'Player ID {self.player["id"]} → sink ID {capture.node["id"]}. IDs descobertos no registro.',
                 'Destino: ' + props(capture.node)['node.name'],
                 'O nome do WAV é uma referência do player; o log não valida seu conteúdo/hash.',
                 'O grafo não contém amostras de áudio e não comprova chegada ao conector ou ausência de remix interno.',
                 'Mapeamento AUX → conector físico: NÃO CONFIRMADO.',
                 'Formato negociado do sink: ' + str(capture.node['info'].get('params', {}).get('Format', [])),
                 'Formato negociado do player: ' + str(self.player['info'].get('params', {}).get('Format', [])),
                 'Format vazio significa informação ausente; EnumFormat não substitui formato negociado.',
                 'Log do player: ' + self.player_log_status,
                 f'Outras ligações chegando à EVO no trecho: {len(self.concurrent_links)}.']
        for link in self.concurrent_links:
            info = link['info']
            lines.append(f'• {_endpoint(capture, info, "output")} → {_endpoint(capture, info, "input")} ({info.get("state")})')
        # Destinos externos do Master ajudam a distinguir a DAW do pulso independente.
        for link in capture.links:
            info = link['info']
            source_node = capture.objects.get(info.get('output-node-id'), {})
            port = props(capture.objects.get(info.get('output-port-id'), {}))
            if props(source_node).get('node.name') == 'ardour' and port.get('port.name', '').startswith('Master/audio_out'):
                lines.append('Master do Ardour: ' + _endpoint(capture, info, 'output') + ' → ' + _endpoint(capture, info, 'input'))
        lines.extend('Divergência: ' + item for item in self.conflicts)
        lines += ['PENDÊNCIAS:', '• Revalidar a sessão ao vivo antes de outro teste.',
                  '• Resolver roteamento interno, nível detectável e medição física; ausência de LED é inconclusiva.',
                  '• Registrar fontes concorrentes; links ativos não informam se essas fontes produziam som.',
                  'A importação não preenche confirmações manuais nem habilita executores.',
                  str(capture.path), 'SHA-256: ' + capture.digest]
        lines.extend('Ressalva JSON: ' + warning for warning in capture.warnings)
        return '\n'.join(lines)


def _route_rows(capture, player):
    links = [link for link in capture.links if link['info'].get('output-node-id') == player['id']]
    rows, conflicts = [], []
    for channel in CHANNELS:
        related = [link for link in links if props(capture.objects[link['info']['output-port-id']]).get('audio.channel') == channel]
        endpoints = []
        correct = len(related) == 1
        for link in related:
            info = link['info']
            port = props(capture.objects[info['input-port-id']])
            matches = info['input-node-id'] == capture.node['id'] and port.get('audio.channel') == channel
            correct = correct and matches and info.get('state') == 'active' and not info.get('error')
            endpoints.append(dict(link_id=link['id'], destination=_endpoint(capture, info, 'input'), state=info.get('state')))
            if not matches:
                conflicts.append(f'{channel} ligado a {_endpoint(capture, info, "input")}')
        if len(related) > 1:
            conflicts.append(f'{channel} tem {len(related)} destinos no mesmo trecho')
        rows.append(dict(channel=channel, matching_active=correct, links=endpoints))
    if any(props(capture.objects[link['info']['output-port-id']]).get('audio.channel') not in CHANNELS for link in links):
        conflicts.append('Player possui ligação com canal fora de AUX0–23')
    if props(player).get('target.object') != props(capture.node)['node.name']:
        conflicts.append('target.object do player não corresponde ao sink identificado')
    return rows, conflicts


def load_route_capture(path, log_path=None):
    path = Path(path)
    raw = read_capture_file(path)
    digest = hashlib.sha256(raw).hexdigest()
    documents, warnings = decode_documents(raw)
    state, players, conflicts, best = {}, set(), [], None
    best_score = -1
    for block_number, events in enumerate(documents, 1):
        if any(not isinstance(e, dict) or type(e.get('id')) is not int for e in events):
            raise ValueError('Evento PipeWire sem ID inteiro')
        ids = [e.get('id') for e in events if isinstance(e, dict)]
        if len(set(ids)) != len(ids):
            raise ValueError('IDs duplicados dentro de um bloco de eventos')
        for event in events:
            _merge_event(state, event)
        current_players = [obj for obj in state.values() if _is_test_player(obj)]
        for player in current_players:
            players.add((player['id'], props(player).get('object.serial')))
        if len(players) > 1:
            raise ValueError('Mais de um teste AUX0 no registro; importe uma sessão inequívoca')
        if not current_players:
            continue
        player = current_players[0]
        try:
            capture = capture_from_objects(list(state.values()), path, digest, warnings)
        except ValueError as exc:
            # Um estado inválido no trecho do teste não pode ser ocultado por um trecho válido.
            conflicts.append(f'Bloco {block_number}: {exc}')
            continue
        rows, issues = _route_rows(capture, player)
        conflicts.extend(issues)
        score = sum(row['matching_active'] for row in rows)
        if score > best_score:
            best_score = score
            best = deepcopy((capture, player, block_number, rows))
    if best is None:
        raise ValueError('Nenhum estado válido da EVO com o player AUX0 esperado: ' + '; '.join(dict.fromkeys(conflicts)))
    capture, player, block, rows = best
    conflicts = list(dict.fromkeys(conflicts))
    log_name, log_digest, log_status = '', '', 'Não importado; conclusão baseada apenas no grafo.'
    if log_path is not None:
        log_path = Path(log_path)
        log_raw = read_capture_file(log_path)
        log = log_raw.decode('utf-8-sig')
        log_name, log_digest = str(log_path.resolve()), hashlib.sha256(log_raw).hexdigest()
        node_ids = re.findall(r'^stream node (\d+)\s*$', log, re.M)
        target = re.findall(r'^connecting playback stream; target=(.+)$', log, re.M)
        filenames = re.findall(r'^sndfile: opened file "([^"]+)"', log, re.M)
        if (node_ids != [str(player['id'])] or target != [props(capture.node)['node.name']] or
                len(filenames) != 1 or filenames[0] != props(player).get('media.filename')):
            log_status = 'Não correlacionado: ID, destino ou arquivo divergente. O log não valida este teste.'
        elif 'stream state changed paused -> streaming' in log and re.search(r'^stream drained\s*$', log, re.M):
            log_status = 'ID/destino/arquivo correspondem; streaming e stream drained registrados. Sem prova de simultaneidade dos arquivos.'
        else:
            log_status = 'ID/destino/arquivo correspondem, mas reprodução concluída não demonstrada.'
    return RouteDiagnostic(capture, player, block, len(documents), rows, best_score == 24 and not conflicts,
                           conflicts, log_name, log_digest, log_status)
