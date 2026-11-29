"""Compara coletas EVO 16 e permite duas passagens pelo transporte restrito."""
import argparse
import json
import os
from pathlib import Path
import stat

from .evidence import read_proposal
from .evo16_protocol import historical_reply
from .evo16_readonly import identity, read_controls, transfer
from .hardware import USB_ID, detect_devices

NODE = '/dev/evo16-readonly'
DEVICE_NUMBER = Path('/sys/class/misc/evo16-readonly/dev')
PLANS = {(p['control'], p['input']): p for p in read_proposal()['reads']}
WIRE_FIELDS = ('request_type', 'request', 'value', 'index', 'length', 'timeout_ms')


def fingerprint(capture):
    info = capture.get('identity', {})
    if (info.get('idVendor'), info.get('idProduct'), info.get('bConfigurationValue')) != (
            '2708', '000a', '1'):
        raise ValueError('Identidade de coleta EVO 16 incompatível')
    keys = ('serial', 'bcdDevice', 'descriptors_hex')
    if not all(isinstance(info.get(key), str) and info[key] for key in keys[1:]):
        raise ValueError('Identidade de coleta incompleta')
    return tuple(info[key] for key in keys)


def responses(capture):
    if (capture.get('schema') != 1 or capture.get('transport') != 'kernel-readonly-abi2'
            or capture.get('hardware_writes_enabled') is not False):
        raise ValueError('Esperada coleta schema 1 da bridge ABI 2')
    rows = {}
    for row in capture['reads']:
        key = row['control'], row['input']
        plan = PLANS.get(key)
        if plan is None or key in rows or any(
                row['request'].get(field) != plan[field] for field in WIRE_FIELDS):
            raise ValueError(f'Consulta não reconhecida ou duplicada: {key}')
        payload = bytes.fromhex(row['received_hex'])
        error = row.get('error')
        if capture['errors'] or row['state'] != 'decoded_candidate':
            error = error or 'Coleta ou resposta inválida'
        decoded = historical_reply(*key, payload, usb_id=USB_ID,
                                   actual_length=row['actual_length'], error=error)
        rows[key] = dict(decoded, received_hex=payload.hex())
    if rows.keys() != PLANS.keys():
        raise ValueError('Coleta incompleta')
    return rows


def check_node(fd, expected):
    info = os.fstat(fd)
    if not stat.S_ISCHR(info.st_mode) or info.st_rdev != expected:
        raise ValueError('Nó não corresponde ao dispositivo misc da bridge')


def collect(reference_identity):
    def identify(path):
        observed = identity(path)
        if fingerprint({'identity': observed}) != reference_identity:
            raise ValueError('Serial, bcdDevice ou descritores diferem da referência')
        return observed

    devices = detect_devices()
    if len(devices) != 1:
        raise ValueError(f'Esperada uma EVO 16 conectada, detectadas {len(devices)}')
    observed = identify(devices[0].path)
    major, minor = map(int, DEVICE_NUMBER.read_text().strip().split(':'))
    expected = os.makedev(major, minor)
    fd = os.open(NODE, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        check_node(fd, expected)
    finally:
        os.close(fd)

    def exchange(fd, plan, current):
        check_node(fd, expected)
        return transfer(fd, plan, current)

    captures = [read_controls(identify=identify, exchange=exchange, node=NODE)
                for _ in range(2)]
    if any(c.get('identity') != observed for c in captures):
        for capture in captures:
            capture['errors'].append('Identidade mudou entre as passagens ou ficou indisponível')
    return captures


def compare(reference, samples):
    rows = []
    for (control, channel), baseline in reference.items():
        values = [sample[control, channel] for sample in samples]
        raw = [value['received_hex'] for value in values]
        if any(value['state'] != 'decoded_candidate' for value in values):
            status = 'inconclusivo'
        elif len(set(raw)) > 1:
            status = 'variou_entre_coletas'
        elif raw[0] != baseline['received_hex']:
            status = 'difere_da_referencia'
        else:
            status = 'igual_a_referencia'
        rows.append(dict(control=control, input=channel, status=status,
                         reference=baseline, observations=values))
    return rows


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--capture', type=Path, action='append', default=[],
                        help='Compara arquivos existentes sem acessar hardware')
    parser.add_argument('--output', type=Path, help='Grava JSON em arquivo novo')
    args = parser.parse_args()

    report = dict(schema=1, mode='offline' if args.capture else 'live',
                  reference=str(args.reference), sources=list(map(str, args.capture)),
                  hardware_writes_enabled=False, simultaneous=False, captures=[],
                  comparisons=[], summary={}, error=None)
    code = 2
    try:
        reference = load(args.reference)
        reference_identity = fingerprint(reference)
        baseline = responses(reference)
        if any(row['state'] != 'decoded_candidate' for row in baseline.values()):
            raise ValueError('A referência deve confirmar respostas válidas para as 19 consultas')
        samples = [load(path) for path in args.capture] if args.capture else collect(reference_identity)
        report['captures'] = samples
        for sample in samples:
            if fingerprint(sample) != reference_identity:
                raise ValueError('A identidade da captura difere da referência')
        rows = compare(baseline, [responses(sample) for sample in samples])
        summary = {status: sum(row['status'] == status for row in rows)
                   for status in ('inconclusivo', 'variou_entre_coletas',
                                  'difere_da_referencia', 'igual_a_referencia')}
        report.update(comparisons=rows, summary=summary)
        code = 2 if summary['inconclusivo'] else int(summary['igual_a_referencia'] != len(rows))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        report['error'] = str(exc)
    report['exit_code'] = code
    output = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        try:
            with args.output.open('x', encoding='utf-8') as stream:
                stream.write(output + '\n')
        except OSError as exc:
            parser.exit(2, f'Falha ao gravar relatório: {exc}\n')
    else:
        print(output)
    return code


if __name__ == '__main__':
    raise SystemExit(main())
