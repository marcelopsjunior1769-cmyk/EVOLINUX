"""Validate read-controls snapshots without opening a device or trusting cached booleans."""
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path

from .evo16_protocol import (MAIN_PANEL_CONFIRMED, decode_control_reply,
                             main_panel_profile, read_candidate)

MAX_CAPTURE_BYTES = 2 * 1024 * 1024


@dataclass(frozen=True)
class Reading:
    control: str
    input: int | None
    value: object = None
    raw: str = ''
    error: str = ''
    panel_correlated: bool = False

    @property
    def label(self):
        if self.error or self.value is None:
            return 'Desconhecido'
        if self.control == 'main_volume':
            classification = MAIN_PANEL_CONFIRMED if self.panel_correlated else 'Leitura candidata'
            level = ('Possível piso ou silêncio (−128 dB decodificados)' if self.raw.lower() == '0080'
                     else f'{self.value:.8f}'.rstrip('0').rstrip('.') + ' dB')
            return f'{level} • Q8.8 • bytes {self.raw} • {classification}'
        value = self.value.get('enabled') if isinstance(self.value, dict) else self.value
        return 'Ligado' if value else 'Desligado'


@dataclass(frozen=True)
class Capture:
    started: str
    finished: str
    identity: str
    readings: tuple
    errors: tuple
    main: Reading = Reading('main_volume', None, error='Leitura ausente')

    def get(self, control, number):
        return next(r for r in self.readings if r.control == control and r.input == number)


def _timestamp(value):
    if not isinstance(value, str):
        raise ValueError('Data da coleta ausente')
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('A data da coleta precisa incluir fuso horário')
    return parsed


def display_time(value):
    return _timestamp(value).astimezone().strftime('%d/%m/%Y %H:%M:%S %Z')


def parse_capture(data):
    if not isinstance(data, dict) or type(data.get('schema')) is not int or data['schema'] != 1:
        raise ValueError('Esperada uma coleta JSON do comando read-controls (schema 1)')
    if data.get('transport') != 'kernel-readonly-abi2':
        raise ValueError('O arquivo não é uma leitura da ponte EVO16 ABI2')
    started, finished = data.get('started'), data.get('finished')
    if _timestamp(finished) < _timestamp(started):
        raise ValueError('Fim da coleta anterior ao início')
    errors = data.get('errors')
    if not isinstance(errors, list) or any(not isinstance(e, str) for e in errors):
        raise ValueError('Lista de erros ausente ou inválida')
    errors = list(errors)
    identity = data.get('identity', {})
    if not isinstance(identity, dict):
        raise ValueError('Identidade USB inválida')
    if (identity.get('idVendor') != '2708' or identity.get('idProduct') != '000a'
            or identity.get('bConfigurationValue') != '1'):
        errors.append('Identidade EVO16/configuração não confirmada na coleta')
    raw_rows = data.get('reads')
    if not isinstance(raw_rows, list) or len(raw_rows) > 64:
        raise ValueError('Lista de leituras ausente ou excessiva')
    rows = {}
    duplicates = set()
    for row in raw_rows:
        if not isinstance(row, dict):
            raise ValueError('Entrada de leitura inválida')
        control, number = row.get('control'), row.get('input')
        if control == 'main_volume':
            continue
        if control not in ('phantom', 'link', 'instrument') or type(number) is not int:
            raise ValueError('Controle ou número de entrada desconhecido')
        read_candidate(control, number)
        key = control, number
        if key in rows:
            duplicates.add(key)
        rows[key] = row
    result = []
    for number in range(1, 9):
        for control in ('phantom', 'link', 'instrument') if number <= 2 else ('phantom', 'link'):
            key = control, number
            row = rows.get(key)
            result.append(_reading(control, number, row, errors, key in duplicates))
    mains = [row for row in raw_rows if row['control'] == 'main_volume']
    main_errors = list(errors)
    if str(identity.get('bcdDevice', '')).lower() != '0130':
        main_errors.append('bcdDevice diferente da referência Windows 0130')
    main = _reading('main_volume', None, mains[0] if mains else None, main_errors, len(mains) > 1)
    main = replace(main, panel_correlated=not main.error and main_panel_profile(identity))
    summary = ('Audient EVO16 • USB 2708:000a • configuração 1 • bcdDevice '
               + str(identity.get('bcdDevice', '?'))) if not errors else 'Identidade/estado indisponível'
    return Capture(started, finished, summary, tuple(result), tuple(errors), main)


def _reading(control, number, row, errors, duplicate):
    raw = row.get('received_hex', '') if row else ''
    if not isinstance(raw, str):
        raw = ''
    try:
        if errors:
            raise ValueError('; '.join(errors))
        if row is None:
            raise ValueError('Leitura ausente')
        if duplicate:
            raise ValueError('Leitura duplicada para este controle')
        if type(row.get('input')) is not type(number) or 'input' not in row or row['input'] != number:
            raise ValueError('Entrada incompatível com o controle')
        if row.get('error') or row.get('state') != 'decoded_candidate':
            raise ValueError(str(row.get('error') or 'Estado não decodificado'))
        expected = read_candidate(control, number)
        length = expected['length']
        payload = bytes.fromhex(raw)
        if (type(row.get('actual_length')) is not int or row['actual_length'] != length
                or len(raw) != 2 * length or len(payload) != length):
            raise ValueError(f'Resposta incompleta: são necessários {length} bytes')
        request = row.get('request')
        if not isinstance(request, dict) or any(
            type(request.get(k)) is not type(expected[k]) or request[k] != expected[k]
            for k in ('control', 'input', 'request_type', 'request', 'value', 'index', 'length', 'usb_id')
        ):
            raise ValueError('Endereço de leitura ausente ou incompatível com a entrada')
        decoded = decode_control_reply(control, payload)
        if type(row.get('value')) is not type(decoded) or row['value'] != decoded:
            raise ValueError('Valor salvo diverge dos bytes recebidos')
        return Reading(control, number, decoded, raw)
    except ValueError as exc:
        return Reading(control, number, raw=raw, error=str(exc))


def format_main_capture(data):
    if not isinstance(data, dict) or data.get('control') != 'main_volume':
        capture = parse_capture(data)
        main = capture.main
        label = f'Indisponível • {main.error}' if main.error else main.label
        return (f'Captura histórica • {display_time(capture.finished)}\n'
                f'{capture.identity}\nMain (Speaker) • {label}')

    if (type(data.get('schema')) is not int or data['schema'] != 1 or data.get('error')
            or data.get('hardware_writes_enabled') is not False
            or data.get('playback_enabled') is not False):
        raise ValueError('Ensaio Main inválido ou interrompido')
    identity = data.get('identity')
    if not isinstance(identity, dict) or not main_panel_profile(identity):
        raise ValueError('Perfil USB do ensaio Main não confirmado')
    positions = data.get('positions')
    if not isinstance(positions, list) or len(positions) != 4:
        raise ValueError('Ensaio Main incompleto')
    levels, values, lines = [], [], []
    for step, position in zip(('A', 'B', 'C', 'A_retorno'), positions):
        if not isinstance(position, dict) or position.get('step') != step:
            raise ValueError('Sequência Main inválida')
        try:
            level = Decimal(str(position.get('panel_level')))
        except InvalidOperation as exc:
            raise ValueError('Nível de painel inválido') from exc
        rows = position.get('readings')
        if (not level.is_finite() or not isinstance(rows, list) or len(rows) != 3
                or any(not isinstance(row, dict) or row.get('control') != 'main_volume' for row in rows)):
            raise ValueError('Patamar Main inválido')
        readings = [_reading('main_volume', None, dict(row, request=data.get('request')), (), False)
                    for row in rows]
        main = readings[0]
        if (any(reading.error or reading.raw != main.raw for reading in readings)
                or main.raw.lower() == '0080'):
            raise ValueError('Ensaio Main exige três leituras iguais por patamar, fora do possível piso')
        levels.append(level)
        values.append(main.value)
        lines.append(f'{step} • painel {level} • {main.value:.8f}'.rstrip('0').rstrip('.')
                     + f' dB • bytes {main.raw}')
    if not (levels[0] > levels[1] > levels[2] and levels[0] == levels[3]
            and values[0] > values[1] > values[2] and values[0] == values[3]):
        raise ValueError('Ensaio Main sem correlação reversível')
    last = display_time(positions[-1]['readings'][-1].get('observed_at'))
    return '\n'.join([f'Ensaio histórico Main (Speaker) • {last}', MAIN_PANEL_CONFIRMED, *lines])


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Chave JSON duplicada: ' + key)
        result[key] = value
    return result


def _load_json(path):
    with Path(path).open('rb') as stream:
        contents = stream.read(MAX_CAPTURE_BYTES + 1)
    if len(contents) > MAX_CAPTURE_BYTES:
        raise ValueError('Captura maior que 2 MiB')
    def invalid_constant(value):
        raise ValueError('Constante JSON inválida: ' + value)
    return json.loads(contents, object_pairs_hook=_unique_object, parse_constant=invalid_constant)


def load_capture(path):
    return parse_capture(_load_json(path))


def load_main_capture(path):
    return format_main_capture(_load_json(path))
