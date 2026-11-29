"""Validação física das saídas analógicas com observação na Soundcraft."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from .backend import collect
from .channel_volumes import MAP
from .output_probe import digest, execute, prepare
from .phase2 import load_map
from .pipewire import props


def windows_channels():
    outputs = load_map('output_map')['destinations']
    matrix = load_map('routing_matrix')
    audit = load_map('evidence_audit')['routes']
    for row, output in enumerate(item for item in outputs if item['group'] == 'analog'):
        route, = [item for item in matrix['routes']
                  if item['page'] == 'ANALOGUE OUTPUTS' and item['row'] == row]
        daw, = [item for item in audit if item['page'] == route['page']
                and item['row'] == row and item['source'] == 'DAW THRU']
        evidence = route['sources']['DAW THRU']['payload_hex']
        if (daw['status'] != 'confirmed_logical' or daw['observed_payload'] != evidence
                or daw['wValue'] != route['wValue']
                or [int(value, 16) + 1 for value in evidence] != daw['usb_playback_channels']
                or [int(value, 16) & 255 for value in route['wValue']] != output['routing_indices']):
            raise ValueError('Mapas históricos Windows divergentes')
        pair = '/'.join(map(str, output['channels']))
        for side, (jack, channel) in enumerate(zip(output['channels'], daw['usb_playback_channels'])):
            yield dict(pair=pair, jack=jack, usb_playback_channel=channel, aux=MAP[channel - 1],
                       windows=dict(source='DAW THRU', wIndex=matrix['wIndex'],
                                    wValue=route['wValue'][side], payload=evidence[side],
                                    capture=daw['capture'], frame=daw['frames'][side]))


def linux_channel(capture, candidate):
    """Cruza a posição AUX com o índice PCM e o endpoint USB observado."""
    if capture['errors'] or capture['pipewire']['errors']:
        raise ValueError('Coleta ALSA/PipeWire incompleta')
    devices = capture['devices']
    if len(devices) != 1:
        raise ValueError('Esperada uma única EVO 16')
    usb = devices[0]
    attrs = usb['attributes']
    if tuple(attrs.get(k) for k in ('idVendor', 'idProduct', 'bcdDevice', 'bConfigurationValue')) != (
            '2708', '000a', '0130', '1'):
        raise ValueError('Perfil USB diferente dos mapas Windows')
    pw = capture['pipewire']
    sinks = [node for node in pw['nodes'] if props(node).get('media.class') == 'Audio/Sink']
    if len(sinks) != 1:
        raise ValueError('Sink EVO 16 ausente ou ambíguo')
    sink = sinks[0]
    p = props(sink)
    card = p.get('api.alsa.pcm.card')
    pcm = f'hw:{card},0'
    pw_devices = [device for device in pw['devices'] if device['id'] == p.get('device.id')]
    if (card not in usb['cards'] or len(pw_devices) != 1
            or props(pw_devices[0]).get('api.alsa.card') != card
            or props(pw_devices[0]).get('alsa.components') != 'USB2708:000a'
            or p.get('alsa.components') != 'USB2708:000a'
            or p.get('api.alsa.path') != pcm or p.get('api.alsa.pcm.stream') != 'playback'):
        raise ValueError('Sink sem associação inequívoca ao PCM ALSA da EVO 16')
    stream = usb['files'].get(f'/proc/asound/card{card}/stream0', {}).get('text', '')
    playback = stream.partition('Playback:')[2].partition('Capture:')[0]
    if not all(re.search(pattern, playback, re.M) for pattern in
               (r'^\s*Interface 1\s*$', r'^\s*Channels: 24\s*$', r'^\s*Endpoint: 0x01 \(1 OUT\)')):
        raise ValueError('Endpoint ALSA de reprodução de 24 canais não confirmado')
    params = sink['info']['params']
    formats = params.get('Format', [])
    if formats == []:
        # O PCM ocioso pode não ter formato negociado. Cruze as posições
        # anunciadas com o mapa que indexa os volumes do adaptador.
        formats = params.get('EnumFormat', [])
        volume_props = [item for item in params.get('Props', []) if 'channelVolumes' in item]
        if (len(volume_props) != 1 or volume_props[0].get('channelMap') != list(MAP)
                or len(formats) != 1 or formats[0].get('mediaType') != 'audio'
                or formats[0].get('mediaSubtype') != 'raw' or formats[0].get('channels') != len(MAP)):
            raise ValueError('Ordem AUX0–AUX23 ausente ou divergente no formato anunciado')
    if len(formats) != 1 or formats[0].get('position') != list(MAP):
        raise ValueError('Ordem AUX0–AUX23 ausente ou divergente no formato atual')
    index = candidate['usb_playback_channel'] - 1
    ports = [port for port in pw['ports'] if port['node'] == sink['id']
             and port['role'] == 'reprodução' and port['channel'] == candidate['aux']]
    if (len(ports) != 1 or ports[0]['properties'].get('port.id') != index
            or ports[0].get('direction') != 'in'):
        raise ValueError('Índice da porta PipeWire não corresponde à posição PCM')
    return dict(pcm=pcm, alsa_channel=index + 1, usb_endpoint='0x01',
                pipewire_node=sink['id'], pipewire_port=ports[0]['id'], aux=candidate['aux'])


def observation(answer, jack):
    answer = answer.strip()
    if answer.lower() in ('nenhum', '?'):
        return dict(status='sem_sinal' if answer.lower() == 'nenhum' else 'inconclusivo',
                    connectors={})
    connectors = {}
    for item in answer.split(','):
        number, sep, mixer = item.partition('=')
        if not sep or number.strip() not in '1 2 3 4 5 6 7 8'.split() or not mixer.strip():
            raise ValueError('Informe conector=entrada, nenhum ou ?')
        number = int(number)
        if number in connectors:
            raise ValueError('Informe cada conector apenas uma vez')
        connectors[number] = mixer.strip()
    status = 'confirmado' if set(connectors) == {jack} else 'divergente'
    return dict(status=status, connectors=connectors)


def run(record, *, setup=None, ask=input, collector=collect, executor=execute):
    channels = list(windows_channels())
    capture = collector()
    record('inventario', capture=capture, windows=channels, hardware_writes_enabled=False)
    results = {}
    for candidate in channels:
        jack = candidate['jack']
        print(f"Saída {candidate['pair']} • conector esperado {jack} • {candidate['aux']}")
        result = {'status': 'planejado'}
        try:
            current = collector() if setup is not None else capture
            linux = linux_channel(current, candidate)
            record('correlacao', candidate=candidate, linux=linux)
            if setup is not None:
                settings = setup.get('outputs', {}).get(str(jack), {})
                plan = prepare(current, candidate['aux'], setup['equipment'],
                               settings.get('peak_dbfs', -60), settings.get('duration_seconds', 1),
                               settings.get('measurement'))
                record('plano', jack=jack, plan=plan, sha256=digest(plan))
                if not plan['level_budget']['observable']:
                    raise ValueError('; '.join(plan['level_budget']['blockers']))
                prompt = (f"Soundcraft • feche a monitoração, observe os medidores. Sinal de "
                          f"{plan['peak_dbfs']} dBFS, {plan['duration_seconds']} s em "
                          f"{candidate['aux']}. Digite AUTORIZO para tocar uma vez: ")
                if ask(prompt).strip() != 'AUTORIZO':
                    result = {'status': 'nao_autorizado'}
                else:
                    record('autorizacao', jack=jack, sha256=digest(plan))

                    def checked_collect():
                        snapshot = collector()
                        if linux_channel(snapshot, candidate) != linux:
                            raise ValueError('Correlação ALSA/PipeWire mudou')
                        return snapshot

                    playback = executor(plan, digest(plan), collector=checked_collect)
                    record('reproducao', jack=jack, result=playback)
                    if not playback['state_unchanged']:
                        raise ValueError('Estado mudou durante o teste')
                    while True:
                        answer = ask('Soundcraft • conector=entrada (ex. 3=CH11), '
                                     'separe vários por vírgula, ou informe nenhum / ?: ')
                        try:
                            result = observation(answer, jack)
                            break
                        except ValueError as exc:
                            print(exc)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as exc:
            result = {'status': 'inconclusivo', 'error': str(exc)}
        results[jack] = result
        record('resultado', jack=jack, **result)
        print(result['status'], result.get('error', ''))
    pairs = {}
    for pair in dict.fromkeys(row['pair'] for row in channels):
        left, right = (results[int(jack)] for jack in pair.split('/'))
        confirmed = left['status'] == right['status'] == 'confirmado'
        if confirmed:
            entries = {entry.casefold() for side in (left, right) for entry in side['connectors'].values()}
            confirmed = len(entries) == 2
        pairs[pair] = confirmed
    record('resumo', pairs=pairs, results=results)
    return 0 if all(pairs.values()) or (setup is None and all(
        result['status'] == 'planejado' for result in results.values())) else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path, help='Novo diário JSONL')
    parser.add_argument('--setup', type=Path, help='Habilita ensaio interativo com orçamento por saída')
    args = parser.parse_args(argv)
    try:
        setup = json.loads(args.setup.read_text(encoding='utf-8')) if args.setup else None
        if args.setup and (not isinstance(setup, dict) or not isinstance(setup.get('equipment'), str)
                           or not isinstance(setup.get('outputs'), dict)
                           or not all(isinstance(value, dict) for value in setup['outputs'].values())):
            raise ValueError('Configuração exige equipment (texto) e outputs (objeto por conector)')
        if setup is not None and not sys.stdin.isatty():
            raise ValueError('A autorização para reprodução exige terminal interativo')
        with args.output.open('x', encoding='utf-8') as stream:
            def record(event, **data):
                json.dump(dict(event=event, time=datetime.now(timezone.utc).isoformat(), **data),
                          stream, ensure_ascii=False, default=str)
                stream.write('\n')
                stream.flush()
                os.fsync(stream.fileno())

            try:
                return run(record, setup=setup)
            except (KeyboardInterrupt, EOFError):
                record('interrompido')
                return 130
    except (OSError, ValueError) as exc:
        parser.exit(2, f'{exc}\n')


if __name__ == '__main__':
    raise SystemExit(main())
