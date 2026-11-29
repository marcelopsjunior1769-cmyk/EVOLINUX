"""Ensaio das oito saídas com Ardour e ganho exclusivamente PipeWire."""
import argparse
from datetime import datetime, timezone
import json
import math
import signal
import subprocess
import sys
import time
from pathlib import Path

from .probe_output_pair import graph_rate, inspect, set_levels
from .soundcraft import CHANNELS, DAW, Session
from .validate_analog_outputs import observation


def snapshot(session, *, playing=False):
    capture = session.collect()
    current = inspect(capture, CHANNELS, require_idle=False)
    props = current['props']
    levels = props['softVolumes']
    if (props['channelMap'] != [f'AUX{i}' for i in range(24)]
            or len(levels) != 24
            or any(type(v) not in (int, float) or not math.isfinite(v) or v < 0
                   for v in levels)):
        raise ValueError('Vetor softVolumes ou mapa AUX inválido')
    identity = {key: current[key] for key in ('node_id', 'serial', 'usb')}
    settings = {key: props[key] for key in ('channelVolumes', 'volume', 'mute', 'softMute')}
    links = []
    if playing:
        graph_rate(capture)
        if settings['mute'] is not False or settings['softMute'] is not False:
            raise ValueError('Sink com mute global ativo')
        for port in current['ports']:
            target = port['pipewire_port']
            matches = [link for link in capture['pipewire']['links'] if link['target_id'] == target]
            if (len(matches) != 1 or matches[0]['state'] != 'active'
                    or 'ardour' not in matches[0]['source'].casefold()):
                raise ValueError(f'Esperado um link ativo do Ardour em {port["aux"]}: {matches}')
            links.extend(matches)
        if len({link['source_id'] for link in links}) != 8:
            raise ValueError('O Ardour precisa fornecer oito portas de origem distintas')
    return dict(identity=identity, levels=levels, settings=settings, links=links)


def verify(current, backup):
    if current['identity'] != backup['identity'] or current['settings'] != backup['settings']:
        raise ValueError('Identidade ou controles globais divergiram')


def await_levels(session, backup, levels, *, playing):
    for _ in range(10):
        current = snapshot(session, playing=playing)
        verify(current, backup)
        if playing and current['links'] != backup['links']:
            raise ValueError('Links do Ardour mudaram durante o ensaio')
        if current['levels'] == levels:
            return current
        time.sleep(0.1)
    raise ValueError('O PipeWire não confirmou o vetor solicitado')


def apply(session, backup, levels):
    current = snapshot(session, playing=True)
    verify(current, backup)
    if current['levels'] != backup['current'] or current['links'] != backup['links']:
        raise ValueError('Grafo ou níveis mudaram antes do ajuste')
    backup['pending'] = levels
    session.save(backup)
    set_levels(backup['identity']['node_id'], levels, software=True)
    observed = await_levels(session, backup, levels, playing=True)
    backup.update(current=levels, pending=None)
    session.save(backup)
    return observed['levels']


def restore(session):
    backup = session.load()
    if backup is None:
        return
    current = snapshot(session)
    verify(current, backup)
    if current['levels'] not in (backup['original'], backup['current'], backup['pending']):
        raise ValueError('Níveis externos divergiram. Backup preservado')
    if current['levels'] != backup['original']:
        set_levels(backup['identity']['node_id'], backup['original'], software=True)
        await_levels(session, backup, backup['original'], playing=False)
    session.path.unlink()
    session.sync_directory()


def run(session, record):
    routes = session.read_routes()
    record('rotas_usb_leitura', routes=routes, identity=session.route.identity)
    if routes != DAW:
        raise ValueError(f'DAW THRU incompleto ({bytes(routes).hex(" ")}). Ensaio encerrado')
    if input('Ardour em reprodução no loop 19–22 s e monitoração fechada? Digite TESTAR: ') != 'TESTAR':
        return 1
    baseline = snapshot(session, playing=True)
    if any(session.route.identity[key] != value for key, value in baseline['identity']['usb'].items()
           if key in session.route.identity):
        raise ValueError('Identidades USB e PipeWire divergentes')
    original = baseline.pop('levels')
    backup = dict(baseline, original=original, current=original, pending=None)
    reference = [0.5] * 8 + original[8:]
    record('pipewire_original', **backup)
    session.save(backup)
    results = []
    try:
        record('referencia', levels=apply(session, backup, reference))
        print('Confira os pulsos de 2 a 17 s. Depois volte ao loop 19–22 s.')
        raw_mapping = input('Entradas observadas (1=CH…,2=CH…,…,8=CH… ou ?): ')
        mapping = observation(raw_mapping, 1)['connectors']
        isolated = input('Cada pulso apareceu só na entrada do jack correspondente? [s/n/?] ').strip().lower()
        mapping_ok = len(mapping) == len({name.casefold() for name in mapping.values()}) == 8
        record('mapa_observado', mapping=mapping, distinct_inputs=mapping_ok, isolated=isolated)
        simultaneous = input('Há sinal simultâneo nas oito entradas? [s/n/?] ').strip().lower()
        record('simultaneo', observation=simultaneous)
        for index in DAW:
            for label, level in (('ganho', 0.125), ('mute', 0.0), ('retorno', 0.5)):
                levels = reference.copy()
                levels[index] = level
                actual = apply(session, backup, levels)
                record('ajuste_pipewire', jack=index + 1, stage=label, levels=actual)
                expected = {'ganho': 'cai cerca de 12 dB', 'mute': 'silencia',
                            'retorno': 'volta ao nível de referência'}[label]
                answer = input(f'Jack {index + 1}: {expected} e os outros 7 ficam iguais? '
                               '[s/n/? ou detalhe] ').strip().lower()
                results.append(answer)
                record('soundcraft', jack=index + 1, stage=label, observation=answer)
        if session.read_routes(session.route.identity) != routes:
            raise ValueError('A matriz USB mudou durante o ensaio')
    finally:
        restore(session)
        record('pipewire_restaurado', levels=original)
    controls_ok = all(answer == 's' for answer in results)
    passed = mapping_ok and isolated == 's' and simultaneous == 's' and controls_ok
    record('resultado', simultaneo=simultaneous, isolamento=isolated,
           volume_e_mute_confirmados=controls_ok, aprovado=passed)
    print('Ensaio confirmado pelo operador.' if passed else 'Observações divergentes ou inconclusivas.')
    return 0 if passed else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--restaurar', action='store_true', help='Restaurar apenas o ganho PipeWire')
    args = parser.parse_args()

    def interrupt(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupt)
    soundcraft = Session()
    session = Session(path=soundcraft.path.with_name('ensaio-simultaneo-pipewire.json'))
    try:
        with soundcraft.locked():
            if args.restaurar:
                restore(session)
                print('Sem restauração PipeWire pendente.')
                return 0
            if session.load() is not None:
                raise ValueError('Restauração PipeWire pendente. Use --restaurar')
            log = Path.home() / datetime.now().strftime('evo16-simultaneo-%Y%m%d-%H%M%S-%f.jsonl')
            with log.open('x', encoding='utf-8') as stream:
                print(f'Diário: {log}')

                def record(event, **data):
                    print(json.dumps(dict(event=event, utc=datetime.now(timezone.utc).isoformat(),
                                          **data), ensure_ascii=False), file=stream, flush=True)

                try:
                    return run(session, record)
                except (KeyboardInterrupt, EOFError, OSError, ValueError, KeyError, TypeError,
                        RuntimeError, subprocess.SubprocessError) as exc:
                    record('erro', error=str(exc) or type(exc).__name__)
                    raise
    except (KeyboardInterrupt, EOFError):
        return 130
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f'Ensaio interrompido: {exc}. Backup, se pendente: {session.path}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
