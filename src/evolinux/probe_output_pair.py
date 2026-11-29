"""Ensaio temporário AUX2/AUX3 no PipeWire para a mesa Soundcraft."""
import argparse
from contextlib import ExitStack, contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import shutil
import signal
import struct
import subprocess
import sys
from threading import Thread
import time

from .backend import collect
from .channel_volumes import NODE
from .output_probe import (PROGRESSIVE_DURATION, PROGRESSIVE_LEVELS, digest,
                           execute, preflight, prepare, state)
from .pipewire import props
from .validate_analog_outputs import linux_channel, observation, windows_channels

CHANNELS = ('AUX2', 'AUX3')
INDICES = (2, 3)


def inspect(capture, channels=CHANNELS, *, require_idle=True):
    candidates = [row for row in windows_channels() if row['aux'] in channels]
    ports = [linux_channel(capture, row) for row in candidates]
    pw = capture['pipewire']
    node_id = ports[0]['pipewire_node']
    node, = [item for item in pw['nodes'] if item['id'] == node_id]
    properties = props(node)
    device, = [item for item in pw['devices'] if item['id'] == properties['device.id']]
    params = device['info']['params']
    # Restrict writes to the PCM adapter of the route-free Pro Audio profile.
    if (properties.get('node.name') != NODE
            or properties.get('factory.name') != 'api.alsa.pcm.sink'
            or properties.get('device.profile.name') != 'pro-output-0'
            or [item.get('name') for item in params.get('Profile', [])] != ['pro-audio']
            or params.get('Route') != [] or params.get('EnumRoute') != []):
        raise ValueError('Esperado o adaptador PCM Pro Audio sem rotas de mixer ALSA')
    settings, = [item for item in node['info']['params']['Props'] if 'channelVolumes' in item]
    targets = {port['pipewire_port'] for port in ports}
    if require_idle and any(link['target_id'] in targets for link in pw['links']):
        raise ValueError(f'{channels} em uso por outro cliente PipeWire')
    return dict(node_id=node_id, serial=properties['object.serial'],
                usb=capture['devices'][0]['attributes'], ports=ports, props=settings)


def with_levels(capture, node_id, levels):
    projected = deepcopy(capture)
    node, = [item for item in projected['pipewire']['nodes'] if item['id'] == node_id]
    settings, = [item for item in node['info']['params']['Props'] if 'channelVolumes' in item]
    settings['channelVolumes'] = levels
    return projected


def set_levels(node_id, levels, *, software=False):
    if type(node_id) is not int or node_id < 0:
        raise ValueError('ID inválido do nó PipeWire')
    key = 'softVolumes' if software else 'channelVolumes'
    payload = json.dumps({key: levels}, allow_nan=False)
    result = subprocess.run(['pw-cli', 'set-param', str(node_id), 'Props', payload],
                            capture_output=True, text=True, timeout=5, check=True)
    if result.stderr.strip():
        raise RuntimeError(result.stderr.strip())


def graph_rate(capture):
    rates = [rate for label, key, rate in capture['pipewire']['rates']
             if label == 'Grafo PipeWire' and key == 'clock.rate']
    if len(rates) != 1 or str(rates[0]) != '48000':
        raise ValueError(f'Clock atual do grafo deve ser 48 kHz (leitura: {rates})')
    forced = [rate for label, key, rate in capture['pipewire']['rates']
              if label == 'Grafo PipeWire' and key == 'clock.force-rate']
    if forced and (len(forced) != 1 or str(forced[0]) not in ('0', '48000')):
        raise ValueError(f'Clock forçado do grafo incompatível com 48 kHz (leitura: {forced})')
    return 48000


def silence_port(current):
    occupied = {link['target_id'] for link in current['links']}
    for port in current['ports']:
        if port['channel'] not in CHANNELS and port['id'] not in occupied:
            return port
    raise ValueError('Nenhuma porta AUX livre para negociação silenciosa')


@contextmanager
def silent_stream(serial, channel):
    command = [
        'pw-play', '--target', str(serial), '--channel-map', channel, '--volume', '0',
        '--properties', 'node.name=evolinux-silence node.dont-reconnect=true '
        'node.dont-fallback=true stream.dont-remix=true channelmix.disable=true',
        '-',
    ]
    process = subprocess.Popen(command, stdin=subprocess.PIPE)

    def feed():
        # AU supports an unknown data length on a non-seekable stream.
        header = struct.pack('>6I', 0x2e736e64, 24, 0xffffffff, 3, 48000, 1)
        silence = bytes(4800 * 2)
        try:
            with process.stdin as sink:
                sink.write(header)
                while True:
                    sink.write(silence)
        except BrokenPipeError:
            pass

    writer = Thread(target=feed)
    try:
        writer.start()
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=1)
        if writer.ident is not None:
            writer.join()
        else:
            process.stdin.close()


def wait_for_format(collector, process):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise ValueError('Fluxo silencioso terminou antes da confirmação do formato')
        capture = collector()
        if preflight(capture, CHANNELS[0])['format'] is not None:
            return
        time.sleep(0.1)
    raise ValueError('O dispositivo não confirmou 48 kHz durante a negociação silenciosa')


def run(record, *, ask=input, collector=collect, setter=set_levels, player=execute,
        negotiator=silent_stream, progressive=False, resume=False):
    progressive = progressive or resume
    initial_capture = collector()
    original = inspect(initial_capture)
    record('original', state=original)
    if original['props']['volume'] != 1:
        raise ValueError('Este ensaio requer volume global unitário')
    levels = original['props']['channelVolumes']
    if not isinstance(levels, list) or len(levels) != 24:
        raise ValueError('Volumes desconhecidos ou acima da unidade')
    corrected_levels = list(levels)
    if (progressive and type(levels[0]) in (int, float)
            and math.isfinite(levels[0]) and levels[0] > 1):
        corrected_levels[0] = 1.0
    corrected = inspect(with_levels(initial_capture, original['node_id'], corrected_levels))
    temporary_levels = list(corrected_levels)
    for index in INDICES:
        if type(levels[index]) in (int, float) and (
                levels[index] == 0 or progressive and 0 < levels[index] <= 1):
            temporary_levels[index] = 1.0

    projected = with_levels(initial_capture, original['node_id'], temporary_levels)
    temporary = inspect(projected)
    checks = [preflight(projected, channel) for channel in CHANNELS]
    idle = checks[0]['format'] is None
    keep_silence = idle or resume
    if keep_silence:
        rate = graph_rate(initial_capture)
        port = silence_port(checks[0])
        record('negociacao_proposta', clock_hz=rate, canal=port['channel'])
        if ask(f'Grafo PipeWire a 48 kHz. Feche a monitoração na Soundcraft. '
               f'Digite NEGOCIAR para autorizar silêncio em {port["channel"]}: ').strip() != 'NEGOCIAR':
            record('negociacao_recusada')
            return 1
        record('negociacao_autorizada')
    if original != temporary:
        change = ', '.join(f'AUX{i} {levels[i]} → {temporary_levels[i]}'
                           for i in (0, *INDICES) if levels[i] != temporary_levels[i])
        record('proposta', change=change, state=temporary)
        if ask(f'{change}. Feche a monitoração na Soundcraft. '
               'Digite AJUSTAR para autorizar o ajuste e a restauração: ').strip() != 'AJUSTAR':
            record('ajuste_recusado')
            return 1
        record('ajuste_autorizado')
    latest = collector()
    if inspect(latest) != original:
        raise ValueError('O estado mudou após a coleta inicial')
    latest_projected = with_levels(latest, original['node_id'], temporary_levels)
    latest_checks = [preflight(latest_projected, channel) for channel in CHANNELS]
    if latest_checks[0]['format'] != checks[0]['format']:
        raise ValueError('O formato mudou após a coleta inicial')
    if keep_silence:
        graph_rate(latest)
        if silence_port(latest_checks[0]) != port:
            raise ValueError('A porta escolhida para o silêncio mudou')

    attempted = False
    streams = ExitStack()
    silence = None

    def checked_collect():
        snapshot = collector()
        if inspect(snapshot) != temporary:
            raise ValueError('O estado esperado do PipeWire mudou')
        if keep_silence:
            graph_rate(snapshot)
            if silence is not None and silence.poll() is not None:
                raise ValueError('Fluxo silencioso terminou; reinicie o ensaio')
        return snapshot

    try:
        if original != corrected:
            attempted = True
            setter(original['node_id'], corrected_levels)
            if inspect(collector()) != corrected:
                raise ValueError('A correção temporária de AUX0 diverge do plano')
            record('aux0_temporario_verificado', state=corrected)
        if corrected != temporary:
            attempted = True
            setter(original['node_id'], temporary_levels)
        snapshot = checked_collect()
        if keep_silence:
            current = preflight(snapshot, CHANNELS[0])
            if resume or current['format'] is None:
                if silence_port(current) != port:
                    raise ValueError('A porta escolhida para o silêncio mudou')
                silence = streams.enter_context(negotiator(original['serial'], port['channel']))
                wait_for_format(checked_collect, silence)
            verified = checked_collect()
            for channel in CHANNELS:
                state(verified, channel)
            record('negociacao_verificada', clock_hz=48000, formato_hz=48000)
        record('temporario_verificado', state=temporary)
        observed_inputs = {channel: set() for channel in CHANNELS}
        peaks = PROGRESSIVE_LEVELS if progressive else (-60,)
        if resume:
            peaks = peaks[1:]
        duration = PROGRESSIVE_DURATION if progressive else 1
        playback_options = {'progressive': True} if progressive else {'exploratory': True}
        for peak in peaks:
            for jack, channel in zip((3, 4), CHANNELS):
                plan = prepare(checked_collect(), channel, 'Soundcraft, monitoração fechada',
                               peak_dbfs=peak, duration_seconds=duration)
                stage = dict(jack=jack, channel=channel, peak_dbfs=peak, duration_seconds=duration)
                answer = ask(f'Saída esperada {jack} ({channel}). Observe a Soundcraft. '
                             f'Digite TOCAR para autorizar {duration} s a −{abs(peak)} dBFS: ')
                if answer.strip().casefold() != 'tocar':
                    record('sinal_recusado', **stage)
                    return 1
                confirmation = digest(plan)
                record('sinal_autorizado', **stage, plan_sha256=confirmation)
                result = player(plan, confirmation, collector=checked_collect, **playback_options)
                if not result['state_unchanged']:
                    raise ValueError('Estado mudou durante a reprodução')
                if progressive:
                    link = result['active_link']
                    record('reproducao_concluida', **stage, active_link=link)
                    print('Link ativo no PipeWire registrado.' if link else
                          'Link ativo no PipeWire não observado durante o tom.')
                while True:
                    answer = ask('Registre conector=entrada (ex. 3=CH11), nenhum ou ?: ')
                    try:
                        seen = observation(answer, jack)
                        break
                    except ValueError as exc:
                        print(exc)
                record('observacao', **stage, **seen)
                if seen['status'] == 'confirmado':
                    observed_inputs[channel].update(
                        entry.casefold() for entry in seen['connectors'].values())
        if resume:
            checked_collect()
        aux2, aux3 = (observed_inputs[channel] for channel in CHANNELS)
        confirmed = len(aux2) == len(aux3) == 1 and aux2 != aux3
        record('resultado', pair='3/4', confirmed=confirmed)
        return 0 if confirmed else 1
    finally:
        try:
            if attempted:
                restore(record, collector, setter, original, (corrected, temporary), levels)
        finally:
            streams.close()


def restore(record, collector, setter, original, expected_states, levels, *, channels=CHANNELS):
    try:
        current = inspect(collector(), channels)
        if current != original:
            if current not in expected_states:
                raise ValueError('Estado divergente. Revise as leituras do diário antes de restaurar')
            setter(original['node_id'], levels)
            if inspect(collector(), channels) != original:
                raise ValueError('Leitura final diverge da original')
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        record('restauracao_pendente', error=str(exc))
        raise RuntimeError('Restauração pendente. Consulte o diário') from exc
    record('restaurado', state=original)
    print('Restauração conferida na leitura do PipeWire.')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--progressivo', action='store_true',
                        help='Ajustes temporários autorizados e sinais AUX2/AUX3 '
                             'a −60, −45 e −30 dBFS, 3 s por sinal')
    parser.add_argument('--retomar-apos-60', action='store_true',
                        help='Retoma após os dois sinais de −60 dBFS já registrados sem sinal')
    args = parser.parse_args(argv)
    if not sys.stdin.isatty():
        parser.exit(2, 'Execute em um terminal interativo da sessão gráfica.\n')
    for command in ('pw-dump', 'pw-cli', 'pw-play'):
        if not shutil.which(command):
            parser.exit(2, f'Comando necessário ausente: {command}\n')
    path = Path(f'ensaio-aux2-aux3-{datetime.now().strftime("%Y%m%d-%H%M%S-%f")}.jsonl')

    def terminate(signum, frame):
        raise KeyboardInterrupt

    previous = signal.signal(signal.SIGTERM, terminate)
    try:
        with path.open('x', encoding='utf-8') as stream:
            print(f'Diário e backup: {path.resolve()}')

            def record(event, **data):
                stream.write(json.dumps(dict(event=event, time=datetime.now(timezone.utc).isoformat(),
                                             **data), ensure_ascii=False) + '\n')
                stream.flush()
                os.fsync(stream.fileno())

            try:
                return run(record, progressive=args.progressivo, resume=args.retomar_apos_60)
            except (KeyboardInterrupt, EOFError):
                record('interrompido')
                return 130
            except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
                record('erro', error=str(exc))
                print(exc, file=sys.stderr)
                return 2
    finally:
        signal.signal(signal.SIGTERM, previous)


if __name__ == '__main__':
    raise SystemExit(main())
