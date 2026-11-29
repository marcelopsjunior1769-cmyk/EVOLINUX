"""Teste interativo das saídas de linha da EVO 16, individualmente ou em sequência."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import sys

from . import hardware
from .backend import collect
from .evo16_readonly import identity, transfer
from .output_probe import digest, execute, preflight, prepare
from .probe_output_pair import (graph_rate, inspect, restore, set_levels,
                                with_levels)
from .validate_analog_outputs import observation, windows_channels

ALT = (0x41, 0x42)
FIRST = (3, 4)
LINE = tuple(range(1, 9))


def usb_command(args):
    devices = hardware.detect_devices()
    if len(devices) != 1:
        raise ValueError('Esperada exatamente uma EVO 16')
    path = devices[0].path
    observed = identity(path)
    if observed['bcdDevice'] != '0130':
        raise ValueError('Perfil USB diferente do mapa de roteamento')
    expected_identity = json.loads(sys.stdin.read())
    if expected_identity is not None and observed != expected_identity:
        raise ValueError('Identidade USB mudou')
    write = args[0] == 'write'
    fd = os.open('/dev/evo16-route-test', (os.O_RDWR if write else os.O_RDONLY) | os.O_CLOEXEC)
    try:
        if write:
            jack, old, new = map(int, args[1:])
            hardware_compare_write(fd, observed, jack, old, new)
            payloads = []
        else:
            jacks = tuple(map(int, args[1:]))
            readings = []
            for _ in range(2):
                values = []
                for jack in jacks:
                    if identity(path) != observed:
                        raise ValueError('Identidade USB mudou durante a leitura')
                    data, size = transfer(fd, dict(index=0x3300, value=0x0600 + jack - 1,
                                                   length=1), observed)
                    if size != 1 or len(data) != 1:
                        raise ValueError(f'Leitura USB da saída {jack} incompleta')
                    values.append(data[0])
                readings.append(values)
            if readings[0] != readings[1]:
                raise ValueError(f'Leituras USB divergentes nas saídas {jacks}')
            payloads = readings[0]
        if identity(path) != observed:
            raise ValueError('Identidade USB mudou durante a operação')
    finally:
        os.close(fd)
    print(json.dumps(dict(identity=observed, payloads=payloads)))


def hardware_compare_write(fd, observed, jack, old, new):
    import ctypes
    import fcntl
    from .evo16_readonly import Request

    request = Request(bus=int(observed['busnum']), device=int(observed['devnum']),
                      unit=0x33, selector=6, channel=jack - 1, request=1, length=1,
                      interface=0, timeout=1000, bcd=0x0130, configuration=1)
    request.data[0:2] = (old, new)
    ioctl = (1 << 30) | (ctypes.sizeof(Request) << 16) | (0xe6 << 8) | 3
    fcntl.ioctl(fd, ioctl, request, True)


class Route:
    def __init__(self, *, noninteractive=False):
        self.sudo = ['sudo', '-n'] if noninteractive else ['sudo']
        self.identity = None

    def call(self, operation, *args):
        source = Path(__file__).resolve().parents[1]
        result = subprocess.run(
            [*self.sudo, 'env', f'PYTHONPATH={source}', sys.executable, '-B', '-m',
             'evolinux.individual_output_test', '--usb', operation, *map(str, args)],
            input=json.dumps(self.identity), text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE if len(self.sudo) > 1 else None,
            timeout=30 if len(self.sudo) > 1 else None, check=True)
        data = json.loads(result.stdout)
        self.identity = data['identity']
        return tuple(data['payloads'])

    def read(self, jacks):
        return self.call('read', *jacks)

    def write(self, jack, old, new):
        self.call('write', jack, old, new)


def known_source(index, value):
    parity = index % 2
    return (value in (index, 0x3f + parity, 0x41 + parity)
            or value in range(0x32 + parity, 0x3a, 2)
            or (index >= 4 and value == 0x43 + parity))


@contextmanager
def temporary_route(route, record, ask, outputs=FIRST):
    label = "/".join(map(str, outputs))
    authorization = f"AUTORIZO DAW THRU {label}"
    original = route.read(LINE)
    record('usb_original', identity=route.identity, jacks=LINE, outputs=outputs,
           payloads=original)
    if outputs == FIRST and original[2:4] != ALT:
        raise ValueError(f'Esperado ALT SPK 41/42 em 3/4. Leitura USB: {original[2:4]!r}')
    for jack in outputs:
        index = jack - 1
        if not known_source(index, original[index]):
            raise ValueError(f'Saída {jack}: rota original desconhecida 0x{original[index]:02x}')
        if index in original[:index] + original[index + 1:]:
            raise ValueError(f'Saída {jack}: DAW THRU duplicaria uma rota de linha existente')
    backup = '/'.join(f'{original[jack - 1]:02x}' for jack in outputs)
    if ask(f'Saída(s) {label}: rota original {backup}. Aplicar DAW THRU temporariamente '
           f'e restaurar a rota original. Digite {authorization}: ').strip() != authorization:
        record('usb_recusado', outputs=outputs)
        yield None
        return
    record('usb_autorizado', outputs=outputs)
    if route.read(LINE) != original:
        raise ValueError('Roteamento mudou após o backup')
    attempted = []
    expected = list(original)
    try:
        for jack in outputs:
            index = jack - 1
            if original[index] == index:
                continue
            if route.read(LINE) != tuple(expected):
                raise ValueError('Roteamento divergiu antes da escrita')
            attempted.append(index)
            route.write(jack, original[index], index)
            expected[index] = index
        verified = route.read(LINE)
        if verified != tuple(expected):
            raise ValueError(f'DAW THRU não confirmado: {verified!r}')
        record('usb_daw_thru_verificado', outputs=outputs, payloads=verified)
        print(f'Leitura USB confirmou DAW THRU na(s) saída(s) {label}.')
        yield verified
    finally:
        try:
            failures = []
            for index in reversed(attempted):
                try:
                    current = route.read(LINE)
                    if current[index] == index:
                        route.write(index + 1, index, original[index])
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    failures.append(str(exc))
            final = route.read(LINE)
            if final != original:
                raise ValueError(f'Leitura USB final {final!r} diverge de {original!r}. {failures}')
            record('usb_restaurado', outputs=outputs, payloads=final)
            print(f'Leitura USB confirmou a restauração da rota original de {label}.')
        except (OSError, ValueError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
            record('usb_restauracao_pendente', outputs=outputs, error=str(exc))
            raise RuntimeError('Restauração USB pendente. Consulte o backup no diário.') from exc


def play(jack, candidate, route, record, ask, *, matrix_expected=None):
    channel = candidate['aux']
    slot = candidate['usb_playback_channel'] - 1
    cable = ask(f'Entrada de linha da mesa ligada ao jack {jack} (ex. CH11, ou ?): ').strip()
    if not cable or cable == '?':
        record('sem_medicao', jack=jack)
        return None
    snapshot = collect()
    original = inspect(snapshot, (channel,))
    record('pipewire_original', jack=jack, state=original)
    levels = original['props']['channelVolumes']
    adjusted = list(levels)
    adjusted[slot] = 1.0
    projection = with_levels(snapshot, original['node_id'], adjusted)
    temporary = inspect(projection, (channel,))
    graph_rate(snapshot)
    preflight(projection, channel, allow_other_gain=True)
    if original != temporary:
        if ask(f'Ajuste temporário no PipeWire em {channel}: {levels[slot]} → 1,0. '
               'Digite AJUSTAR para autorizar o ajuste e a restauração: ').strip() != 'AJUSTAR':
            return None

    def verify_route():
        values = route.read(LINE)
        record('usb_matriz_linha', jack=jack, payloads=values)
        if matrix_expected is not None and values != matrix_expected:
            raise ValueError('Matriz de linha mudou durante o ensaio')
        direct = [output for output, value in zip(LINE, values) if value == slot]
        if direct != [jack]:
            raise ValueError(f'Caminho DAW THRU de {channel} ausente ou duplicado: {direct}')

    def checked_collect():
        current = collect()
        graph_rate(current)
        if inspect(current, (channel,)) != temporary:
            raise ValueError('Estado do PipeWire mudou')
        return current

    if inspect(collect(), (channel,)) != original:
        raise ValueError('PipeWire mudou após o backup')
    verify_route()
    attempted = False
    try:
        if original != temporary:
            attempted = True
            set_levels(original['node_id'], adjusted)
        snapshot = checked_collect()
        plan = prepare(snapshot, channel, 'Mesa com monitoração fechada, entrada ' + cable,
                       peak_dbfs=-30, duration_seconds=3, isolated=True)
        if ask(f'Jack {jack} ({channel}), 1 kHz, 3 s a −30 dBFS. '
               'Observe todos os jacks ligados e digite TOCAR: ').strip() != 'TOCAR':
            return None
        verify_route()
        record('sinal_autorizado', jack=jack, channel=channel, plan_sha256=digest(plan))
        result = execute(plan, digest(plan), collector=checked_collect, isolated=True)
        verify_route()
        record('sinal_concluido', jack=jack, active_link=result['active_link'],
               state_unchanged=result['state_unchanged'])
        while True:
            try:
                seen = observation(ask('Informe TODOS os jacks com sinal (ex. 3=CH11), '
                                       'nenhum ou ?: '), jack)
                break
            except ValueError as exc:
                print(exc)
        record('observacao', jack=jack, entrada_esperada=cable, **seen)
        if not result['state_unchanged'] or not result['active_link']:
            print('Reprodução ou destino PipeWire inconclusivo.', file=sys.stderr)
            return None
        if (seen['status'] == 'confirmado'
                and seen['connectors'][jack].casefold() == cable.casefold()):
            return cable.casefold()
        return None
    finally:
        if attempted:
            restore(record, collect, set_levels, original, (temporary,), levels,
                    channels=(channel,))


def run(route, record, ask=input, *, outputs=None):
    candidates = {row['jack']: row for row in windows_channels()}
    # Confirm the existing 48 kHz graph before touching the USB routing.
    graph_rate(collect())
    if outputs:
        results = []
        record('sequencia_iniciada', outputs=outputs)
        for jack in outputs:
            def record_output(event, **data):
                data.setdefault('jack', jack)
                record(event, **data)

            record_output('saida_iniciada')
            if ask(f'Ligue o jack {jack} a uma entrada de linha, verifique o medidor/PFL '
                   'e feche a monitoração. Observe também os demais jacks ligados. '
                   'Digite PRONTO para iniciar: ').strip() != 'PRONTO':
                return 1
            with temporary_route(route, record_output, ask, outputs=(jack,)) as matrix:
                result = play(jack, candidates[jack], route, record_output, ask,
                              matrix_expected=matrix) if matrix is not None else None
            confirmed = bool(result)
            results.append(dict(jack=jack, confirmed=confirmed))
            record_output('resultado_saida', confirmed=confirmed)
            print(f'Saída {jack} confirmada.' if result else f'Saída {jack} inconclusiva.')
        record('sequencia_concluida', results=results)
        return int(not all(result['confirmed'] for result in results))
    if ask('Ligue 3 e 4 a entradas de linha distintas, verifique os medidores/PFL '
           'e feche a monitoração. Para verificar todos os jacks de linha, ligue-os '
           'também a medidores ou entradas distintas. Digite PRONTO para iniciar: ').strip() != 'PRONTO':
        return 1
    with temporary_route(route, record, ask) as matrix:
        if matrix is None:
            return 1
        left, right = [play(jack, candidates[jack], route, record, ask, matrix_expected=matrix)
                       for jack in FIRST]
        confirmed = bool(left and right and left != right)
        record('independencia_3_4', confirmed=confirmed)
    if not confirmed:
        print('Independência de 3/4 inconclusiva. Ensaio encerrado.')
        return 1
    print('3/4 confirmadas individualmente em entradas distintas.')
    if ask('Digite CONTINUAR para testar as demais saídas de linha já em DAW THRU: ').strip() != 'CONTINUAR':
        return 0
    results = {}
    for jack in (output for output in LINE if output not in FIRST):
        candidate = candidates[jack]
        try:
            current = route.read((jack,))
            record('usb_rota_existente', jack=jack, payloads=current)
            if current != (candidate['usb_playback_channel'] - 1,):
                print(f'Saída {jack} sem DAW THRU individual confirmado. Teste pendente.')
                results[jack] = None
                continue
            results[jack] = play(jack, candidate, route, record, ask)
        except (ValueError, subprocess.CalledProcessError) as exc:
            record('saida_inconclusiva', jack=jack, error=str(exc))
            print(f'Saída {jack}: {exc}', file=sys.stderr)
            results[jack] = None
    record('resultado_demais', results=results)
    return int(not all(results.values()))


def main():
    if sys.argv[1:2] == ['--usb']:
        usb_command(sys.argv[2:])
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--saida', type=int, choices=LINE, action='append',
                        help='testa uma saída individualmente. Repita para montar uma sequência')
    args = parser.parse_args()
    if not sys.stdin.isatty():
        raise SystemExit('Execute no terminal da sessão gráfica.')
    path = Path.home() / datetime.now().strftime('evo16-saidas-%Y%m%d-%H%M%S-%f.jsonl')

    def interrupt(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupt)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        print(f'Diário e backup: {path}')

        def record(event, **data):
            stream.write(json.dumps(dict(event=event, utc=datetime.now(timezone.utc).isoformat(),
                                         **data), ensure_ascii=False) + '\n')
            stream.flush()
            os.fsync(stream.fileno())

        try:
            return run(Route(), record, outputs=args.saida)
        except (KeyboardInterrupt, EOFError):
            record('interrompido')
            return 130
        except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
            record('erro', error=str(exc))
            print(exc, file=sys.stderr)
            return 2


if __name__ == '__main__':
    raise SystemExit(main())
