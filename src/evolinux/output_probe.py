"""Teste de áudio separado da GUI; coleta não reproduz nem modifica controles.

A execução requer plano com equipamento explícito e confirmação do seu SHA-256.
Nunca modifica volumes, links existentes ou matriz USB.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import subprocess
import tempfile
import time
import wave

from .backend import collect
from .channel_volumes import MAP
from .pipewire import probe, props
from .output_levels import budget, finite


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def preflight(capture, channel, *, allow_other_gain=False):
    """Recusa identidade ambígua, volume desconhecido e destino ocupado."""
    if channel not in MAP or capture.get('usb_id') != '2708:000a':
        raise ValueError('Canal ou identidade inválido')
    pw = capture['pipewire']
    if capture.get('errors') or pw.get('errors'):
        raise ValueError('Coleta incompleta / PipeWire inacessível')
    devices = capture['devices']
    if len(devices) != 1:
        raise ValueError('Esperada uma única EVO16 USB')
    usb = devices[0]
    if (usb['attributes']['idVendor'], usb['attributes']['idProduct']) != ('2708', '000a'):
        raise ValueError('Identidade USB divergente')
    cards = usb['cards']
    nodes = [n for n in pw['nodes'] if props(n).get('media.class') == 'Audio/Sink']
    if len(nodes) != 1:
        raise ValueError('Sink ausente ou ambíguo')
    node = nodes[0]
    p = props(node)
    device = [d for d in pw['devices'] if d['id'] == p.get('device.id')]
    if (len(device) != 1 or props(device[0]).get('alsa.components') != 'USB2708:000a'
            or props(device[0]).get('api.alsa.card') not in cards
            or p.get('alsa.components') != 'USB2708:000a'
            or p.get('api.alsa.pcm.card') not in cards
            or p.get('api.alsa.pcm.stream') != 'playback'
            or not p.get('object.serial')):
        raise ValueError('Sink não correlacionado à EVO16 USB')
    params = node['info']['params']
    volumes = [v for v in params.get('Props', []) if 'channelVolumes' in v]
    if len(volumes) != 1:
        raise ValueError('Props ambíguo ou ausente')
    v = volumes[0]
    if tuple(v.get('channelMap', ())) != MAP:
        raise ValueError('Mapa divergente de AUX0…AUX23')
    if v.get('mute') is not False or v.get('softMute') is not False:
        raise ValueError('Mute/softMute ativo ou desconhecido')
    vectors = [v.get(k, []) for k in ('channelVolumes', 'softVolumes')]
    selected = MAP.index(channel)
    if any(len(a) != 24 or any(type(x) not in (int, float) or not math.isfinite(x)
                              or x < 0 or (x > 1 and (not allow_other_gain or i == selected))
                              for i, x in enumerate(a)) for a in vectors):
        raise ValueError('Volumes desconhecidos ou acima da unidade')
    if type(v.get('volume')) not in (int, float) or not 0 < v['volume'] <= 1:
        raise ValueError('Volume global inválido')
    if any(a[MAP.index(channel)] == 0 for a in vectors):
        raise ValueError('Canal zerado: requer plano separado de volume e confirmação')
    formats = params.get('Format', [])
    if formats != [] and (len(formats) != 1 or formats[0].get('rate') != 48000):
        raise ValueError('Formato atual deve ser 48 kHz; clock não será alterado')
    ports = [a for a in pw['ports'] if a['node'] == node['id'] and a['role'] == 'reprodução']
    if len(ports) != 24 or sorted(a['channel'] for a in ports) != sorted(MAP):
        raise ValueError('Portas de reprodução incompletas ou ambíguas')
    port, = [a for a in ports if a['channel'] == channel]
    links = pw['links']
    if any(a['target_id'] == port['id'] for a in links):
        raise ValueError('Canal selecionado já conectado; não desconectar fontes existentes')
    return dict(usb=dict(path=usb['path'], attributes=usb['attributes'], cards=cards),
                node_id=node['id'], node_properties=p, props=v, ports=ports, links=links,
                format=formats[0] if formats else None)


def state(capture, channel, *, isolated=False):
    current = preflight(capture, channel, allow_other_gain=isolated)
    if isolated:
        # The interactive test verifies the graph rate before every collection.
        # A stream can leave an otherwise idle PCM negotiated after playback.
        current['format'] = None
    elif current['format'] is None:
        raise ValueError('Formato atual deve ser 48 kHz; clock não será alterado')
    return current


def prepare(capture, channel, equipment, peak_dbfs=-60, duration_seconds=1, measurement=None, *, isolated=False):
    if not equipment.strip():
        raise ValueError('Descreva cabos, mesa, entradas e monitoração')
    finite(peak_dbfs, 'peak_dbfs')
    finite(duration_seconds, 'duration_seconds')
    if not -60 <= peak_dbfs <= -20 or not 1 <= duration_seconds <= 3:
        raise ValueError('Limites: −60 a −20 dBFS; 1 a 3 segundos; sem escalada automática')
    current = state(capture, channel, isolated=isolated)
    levels = budget(current['props'], MAP.index(channel), peak_dbfs, measurement)
    return dict(schema=2, channel=channel, equipment=equipment,
                state=current, physical_mapping='unknown',
                frequency_hz=1000, duration_seconds=duration_seconds, peak_dbfs=peak_dbfs,
                level_budget=levels, measurement=measurement,
                stop=f'Ctrl+C; fim natural em {duration_seconds} s; watchdog 5 s',
                restore='Encerrar somente o player próprio e seus links temporários; não escrever volumes/matriz')


def write_tone(path, channel, peak_dbfs=-60, duration_seconds=1):
    finite(peak_dbfs, 'peak_dbfs')
    finite(duration_seconds, 'duration_seconds')
    if not -60 <= peak_dbfs <= -20 or not 1 <= duration_seconds <= 3:
        raise ValueError('Sinal fora dos limites')
    frames = round(48000 * duration_seconds)
    amplitude = math.floor((2**23 - 1) * 10 ** (peak_dbfs / 20))
    index = MAP.index(channel)
    data = bytearray(frames * 24 * 3)
    for n in range(frames):
        envelope = min(1, n / 480, (frames - 1 - n) / 480)
        sample = round(amplitude * envelope * math.sin(2 * math.pi * 1000 * n / 48000))
        start = (n * 24 + index) * 3
        data[start:start + 3] = sample.to_bytes(3, 'little', signed=True)
    with Path(path).open('xb') as stream:
        with wave.open(stream, 'wb') as wav:
            wav.setnchannels(24)
            wav.setsampwidth(3)
            wav.setframerate(48000)
            wav.writeframes(data)


PROGRESSIVE_LEVELS = (-60, -45, -30)
PROGRESSIVE_DURATION = 3


def observe_link(process, target_port, channel):
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline and process.poll() is None:
        for link in probe(timeout=0.4).links:
            source, _, port = link['source'].partition(':')
            if (link['target_id'] == target_port and link['state'] == 'active'
                    and source == 'evolinux-output-probe'
                    and port.split(' [ID ', 1)[0] == f'output_{channel}'):
                return link
        time.sleep(0.05)
    return None


def execute(plan, confirmation, collector=collect, player=subprocess.Popen, *,
            exploratory=False, progressive=False, isolated=False):
    # A confirmação é específica para conteúdo imutável, não um booleano genérico.
    if confirmation != digest(plan):
        raise PermissionError('Reprodução bloqueada: confirmação específica ausente')
    # Reconstitui integralmente o contrato; não aceita duração/amplitude editadas.
    before = collector()
    expected = prepare(before, plan['channel'], plan['equipment'],
                       plan['peak_dbfs'], plan['duration_seconds'], plan['measurement'], isolated=isolated)
    if expected != plan:
        raise ValueError('Estado ou plano mudou: revisar e confirmar novo plano')
    low_level_probe = (exploratory and plan['channel'] in ('AUX2', 'AUX3')
                       and plan['peak_dbfs'] == -60 and plan['duration_seconds'] == 1
                       and plan['state']['props']['volume'] == 1)
    progressive_probe = (progressive and plan['channel'] in ('AUX2', 'AUX3')
                         and plan['peak_dbfs'] in PROGRESSIVE_LEVELS
                         and plan['duration_seconds'] == PROGRESSIVE_DURATION
                         and plan['state']['props']['volume'] == 1)
    if progressive and not progressive_probe:
        raise ValueError('Plano fora dos limites do ensaio progressivo AUX2/AUX3')
    isolated_probe = (isolated and plan['channel'] in MAP[:8]
                      and plan['peak_dbfs'] == -30 and plan['duration_seconds'] == 3)
    if isolated and not isolated_probe:
        raise ValueError('Plano fora dos limites do ensaio individual de linha')
    if not expected['level_budget']['observable'] and not (
            low_level_probe or progressive_probe or isolated_probe):
        raise ValueError('Teste sem observabilidade fundamentada: ' + '; '.join(expected['level_budget']['blockers']))
    with tempfile.TemporaryDirectory(prefix='evolinux-probe-') as directory:
        path = Path(directory) / 'tone.wav'
        write_tone(path, plan['channel'], plan['peak_dbfs'], plan['duration_seconds'])
        # Segunda consulta imediatamente antes de criar o stream; não há atomicidade
        # com clientes externos. Não há fallback para o destino padrão.
        if state(collector(), plan['channel'], isolated=isolated) != plan['state']:
            raise ValueError('Estado mudou antes da reprodução')
        command = ['pw-play', '--target', str(plan['state']['node_properties']['object.serial']),
                   '--channel-map', ','.join(MAP), '--volume', '1',
                   '--properties', 'node.name=evolinux-output-probe node.dont-reconnect=true node.dont-fallback=true stream.dont-remix=true channelmix.disable=true',
                   str(path)]
        process = player(command)
        active_link = None
        deadline = time.monotonic() + 5
        try:
            if progressive_probe or isolated_probe:
                port, = [p for p in plan['state']['ports'] if p['channel'] == plan['channel']]
                active_link = observe_link(process, port['id'], plan['channel'])
            code = process.wait(timeout=max(0, deadline - time.monotonic()))
            if code:
                raise RuntimeError(f'Player terminou com código {code}')
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=1)
    after = collector()
    # Divergência é reportada, nunca sobrescrita com uma restauração cega.
    try:
        unchanged = state(after, plan['channel'], isolated=isolated) == plan['state']
    except (KeyError, ValueError):
        unchanged = False
    return dict(completed=True, plan_sha256=digest(plan), after=after,
                state_unchanged=unchanged, physical_mapping='unknown', active_link=active_link)


def save(path, value):
    text = json.dumps(value, ensure_ascii=False, indent=2, default=str) + '\n'
    with Path(path).open('x') as stream:
        stream.write(text)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    c = commands.add_parser('collect', help='Uma coleta completa, sem áudio ou escrita')
    c.add_argument('--output', type=Path)
    p = commands.add_parser('prepare', help='Preparar teste sem executar')
    p.add_argument('capture', type=Path)
    p.add_argument('--channel', choices=MAP, required=True)
    p.add_argument('--equipment', required=True)
    p.add_argument('--peak-dbfs', type=float, default=-60)
    p.add_argument('--duration-seconds', type=float, default=1)
    p.add_argument('--measurement', type=Path, help='JSON com orçamento de nível fundamentado')
    p.add_argument('--output', type=Path, required=True)
    # CLI de reprodução deliberadamente ausente até a decisão do usuário.
    args = parser.parse_args(argv)
    try:
        if args.command == 'collect':
            from .evo16_readonly import read_controls
            result = collect()
            try:
                result['usb_controls'] = read_controls()
            except (OSError, ValueError) as exc:
                result['usb_controls'] = dict(error=str(exc))
            output = args.output or Path('coleta-saidas-' + datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f') + '.json')
        else:
            result = prepare(json.loads(args.capture.read_text()), args.channel, args.equipment,
                             args.peak_dbfs, args.duration_seconds,
                             json.loads(args.measurement.read_text()) if args.measurement else None)
            output = args.output
        save(output, result)
        print(output)
        if args.command == 'prepare':
            print('Confirmação específica pendente:', digest(result))
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f'Falha: {exc}\n')


if __name__ == '__main__':
    main()
