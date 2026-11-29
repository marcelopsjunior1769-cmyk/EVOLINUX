"""Ensaio interativo Main (Speaker) pela bridge ABI2, somente leitura."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import sys

from .evo16_protocol import historical_reply, read_candidate
from .evo16_readonly import identity, transfer
from .hardware import USB_ID, detect_devices
from .phase2 import load_map
from .validate_readonly import DEVICE_NUMBER, NODE, check_node

PLAN = read_candidate('main_volume')
STEPS = (
    ('A', 'Selecione Speaker no painel e informe o nível inicial A.'),
    ('B', 'Gire o knob para um nível B menor que A e informe o visor.'),
    ('C', 'Gire o knob para um nível C menor que B e informe o visor.'),
    ('A_retorno', 'Volte o knob à posição inicial A e informe o visor.'),
)


def panel_value(prompt, accepts, requirement):
    while True:
        raw = input(f'{prompt} [Enter vazio encerra] ').strip()
        if not raw:
            raise ValueError('Ensaio encerrado pelo operador')
        try:
            value = Decimal(raw.replace(',', '.'))
            if value.is_finite() and accepts(value):
                return value
        except InvalidOperation:
            pass
        print(requirement, file=sys.stderr)


def collect(report, fd, observed):
    print('Mantenha Alt, Dim, Cut e rota fixos. Use uma posição inicial com margem '
          'para dois níveis menores. Aguarde o visor estabilizar a cada ajuste.')
    # The phase 2 code was observed on a mixer coefficient. For Main it is a hypothesis.
    silence = load_map('protocol_map')['controls']['pc1']['fader_pan']['silence']
    possible_silence = int(silence, 16).to_bytes(2, 'little')
    levels = []
    for step, prompt in STEPS:
        if step == 'A':
            accepts, requirement = lambda value: True, 'Informe um valor numérico finito.'
        elif step == 'A_retorno':
            accepts, requirement = lambda value: value == levels[0], 'Informe o nível inicial A.'
        else:
            accepts, requirement = lambda value: value < levels[-1], 'Informe um nível menor que o anterior.'
        level = panel_value(prompt, accepts, requirement)
        levels.append(level)
        position = dict(step=step, panel_level=str(level), readings=[])
        report['positions'].append(position)
        for _ in range(3):
            row = dict(observed_at=datetime.now(timezone.utc).isoformat(),
                       received_hex=None, actual_length=None, state='unknown')
            position['readings'].append(row)
            try:
                if identity(observed['path']) != observed:
                    raise ValueError('Identidade mudou antes da leitura')
                data, length = transfer(fd, PLAN, observed)
                row.update(received_hex=data.hex(), actual_length=length)
                if identity(observed['path']) != observed:
                    raise ValueError('Identidade mudou após a leitura')
                row.update(historical_reply('main_volume', None, data, usb_id=USB_ID,
                                            actual_length=length))
                if row['state'] == 'decoded_candidate':
                    row['possible_silence'] = data == possible_silence
            except (ValueError, OSError) as exc:
                row['error'] = str(exc)
                raise
        print(' • '.join(row['received_hex'] for row in position['readings']))


def interpret(positions):
    for position in positions:
        rows = position['readings']
        complete = len(rows) == 3 and all(r['state'] == 'decoded_candidate' for r in rows)
        codes = {r['received_hex'] for r in rows}
        position['status'] = ('inconclusivo' if not complete else
                              'estável' if len(codes) == 1 else 'instável')
    if len(positions) != 4 or any(p['status'] != 'estável' for p in positions):
        return 'inconclusivo', 'Ensaio incompleto, leitura inválida ou bytes instáveis no mesmo nível.'
    a, b, c, back = [p['readings'][0] for p in positions]
    if a['received_hex'] != back['received_hex']:
        return 'divergente', 'O nível inicial do painel voltou, mas os bytes diferiram.'
    if any(r['possible_silence'] for r in (a, b)):
        return 'inconclusivo', '0080 apareceu antes do nível mais baixo. O possível piso impede avaliar a ordem.'
    if a['value'] > b['value'] and (c['possible_silence'] or b['value'] > c['value']):
        return 'correlacionado', ('Três códigos distintos acompanham a ordem do painel e o código inicial retorna. '
                                  'Quando presente no nível mais baixo, 0080 é um possível piso ou silêncio.')
    return 'divergente', 'As respostas não distinguiram os três níveis na ordem do painel.'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='Novo arquivo JSON do ensaio')
    args = parser.parse_args()
    report = dict(schema=1, control='main_volume', request=PLAN,
                  hardware_writes_enabled=False, playback_enabled=False, positions=[], error=None)
    try:
        with args.output.open('x', encoding='utf-8') as stream:
            try:
                devices = detect_devices()
                if len(devices) != 1:
                    raise ValueError('É necessária exatamente uma EVO 16 conectada')
                observed = identity(devices[0].path)
                if observed['bcdDevice'] != '0130':
                    raise ValueError('bcdDevice difere da evidência 0130')
                report['identity'] = observed
                major, minor = map(int, DEVICE_NUMBER.read_text().strip().split(':'))
                fd = os.open(NODE, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
                try:
                    check_node(fd, os.makedev(major, minor))
                    if not sys.stdin.isatty():
                        raise ValueError('Execute em um terminal interativo')
                    collect(report, fd, observed)
                finally:
                    os.close(fd)
            except (OSError, ValueError, EOFError, KeyboardInterrupt) as exc:
                report['error'] = str(exc) or 'Ensaio interrompido'
            status, reason = interpret(report['positions'])
            report.update(status=status, interpretation=reason)
            json.dump(report, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
    except OSError as exc:
        parser.exit(2, f'Falha ao gravar o relatório: {exc}\n')
    print(f'{status} • {report["error"] or reason} • {args.output}')
    return {'correlacionado': 0, 'divergente': 1, 'inconclusivo': 2}[status]


if __name__ == '__main__':
    raise SystemExit(main())
