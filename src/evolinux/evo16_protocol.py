"""Codec offline de hipótese publicada para EVO16; não abre USB.

Fonte: evo16-API-web commit f01fcf3fb5db8bab090fcf7a75333c70ba023102,
backend/service.py e docs/PROTOCOLO-EVO16.md. Ver docs/PESQUISA-PUBLICA-EVO16.md.
A presença de EU58 no descritor não valida seletores, bytes ou efeito físico.
Nenhum transporte ou executor é implementado aqui.
"""
from dataclasses import dataclass, asdict
from hashlib import sha256

from .evo_protocol import main_level_query_candidate

SOURCE_COMMIT = 'f01fcf3fb5db8bab090fcf7a75333c70ba023102'


# Perfil da coleta validacao-main-20261121-190152.json.
MAIN_PANEL_CONFIRMED = 'Leitura confirmada por correlação com o painel físico'
MAIN_PROFILE_SHA256 = '4aadf0a18a887227b0aadfa2b2d993a59f09ebed9fc824a3e1248aa2e9cbfe3f'


def main_panel_profile(identity):
    if (identity.get('idVendor'), identity.get('idProduct'),
            identity.get('bConfigurationValue'), identity.get('bcdDevice')) != (
                '2708', '000a', '1', '0130'):
        return False
    descriptors = identity.get('descriptors_hex')
    if not isinstance(descriptors, str):
        return False
    try:
        return sha256(bytes.fromhex(descriptors)).hexdigest() == MAIN_PROFILE_SHA256
    except ValueError:
        return False


def _analogue_input(number):
    if type(number) is not int or not 1 <= number <= 8:
        raise ValueError('Entrada analógica deve estar entre 1 e 8')
    return number


def read_candidate(control, input_number=None):
    """Plano offline fechado: nunca constrói Cue, ADAT ou comandos arbitrários.

    Interface 0 é a hipótese da referência; deve ser conferida nos descritores
    ativos antes de uma futura leitura autorizada. Não há executor.
    """
    if control == 'main_volume':
        if input_number is not None:
            raise ValueError('Main não é volume individual de saída')
        main = main_level_query_candidate()
        unit, selector, channel, length = main.entity, main.selector, main.channel, main.length
    elif control in ('phantom', 'link', 'instrument'):
        channel = _analogue_input(input_number) - 1
        if control == 'instrument' and input_number > 2:
            raise ValueError('Instrument local existe somente nas entradas 1 e 2')
        unit, selector, length = 0x3a, {'phantom': 0, 'link': 3, 'instrument': 4}[control], 4
    else:
        raise ValueError('Controle sem referência EVO16 delimitada')
    plan = dict(control=control, input=input_number, request_type=0xa1, request=1,
                value=(selector << 8) | channel, index=unit << 8, length=length,
                timeout_ms=1000, usb_id='2708:000a', source_commit=SOURCE_COMMIT,
                executable=False, locally_verified=False,
                requires_specific_confirmation=True)

    if control == 'main_volume':
        plan['read_evidence'] = 'panel_correlated_for_validated_usb_profile'
    return plan


def decode_main_volume_reply(payload):
    """Q8.8 signed little-endian; não converte piso em silêncio físico."""
    if not isinstance(payload, bytes) or len(payload) != 2:
        raise ValueError('Main exige exatamente dois bytes')
    return int.from_bytes(payload, 'little', signed=True) / 256


def decode_control_reply(control, payload):
    if control == 'main_volume':
        return decode_main_volume_reply(payload)
    if control in ('phantom', 'link'):
        return decode_phantom_reply(payload)
    if control == 'instrument':
        if not isinstance(payload, bytes) or len(payload) != 4:
            raise ValueError('Flags exigem exatamente quatro bytes')
        # EVO16: bit 1 segundo a referência macOS. EVO8 usa outro mapa.
        return dict(enabled=bool(int.from_bytes(payload, 'little') & 2),
                    raw_flags=payload.hex())
    raise ValueError('Controle desconhecido')


def historical_reply(control, input_number, payload, *, usb_id, actual_length,
                     error=None):
    """Normaliza evidência fornecida, sem promovê-la a estado atual/validado.

    Mesmo bytes válidos são desconhecidos quando o transporte reportou erro.
    Nunca preenche resposta curta com zeros ou reutiliza último valor.
    """
    plan = read_candidate(control, input_number)
    result = dict(control=control, input=input_number, historical=True,
                  locally_verified=False, state='unknown', value=None)
    try:
        if error:
            raise ValueError(str(error))
        if usb_id != plan['usb_id']:
            raise ValueError('Identidade USB incompatível')
        if (not isinstance(payload, bytes) or type(actual_length) is not int
                or actual_length != plan['length'] or len(payload) != actual_length):
            raise ValueError('Comprimento efetivo incompatível')
        result.update(state='decoded_candidate', value=decode_control_reply(control, payload))
    except ValueError as exc:
        result['error'] = str(exc)
    return result


@dataclass(frozen=True)
class PhantomCandidate:
    input: int
    enabled: bool
    request_type: int
    request: int
    value: int
    index: int
    payload: bytes

    def to_dict(self):
        result = asdict(self)
        result['payload'] = self.payload.hex()
        return dict(result, usb_id='2708:000a', locally_verified=False,
                    executable=False, requires_specific_confirmation=True)


def phantom_candidate(input_number, enabled):
    """Somente oito entradas analógicas; numeração pública começa em 1."""
    if type(input_number) is not int or not 1 <= input_number <= 8:
        raise ValueError('Entrada analógica deve estar entre 1 e 8')
    if type(enabled) is not bool:
        raise ValueError('Estado Phantom deve ser booleano')
    return PhantomCandidate(input_number, enabled, 0x21, 1,
                            input_number - 1, 0x3a00, bytes((int(enabled), 0, 0, 0)))


def decode_phantom_reply(payload):
    """Recusa respostas truncadas ou campos desconhecidos; não presume OFF."""
    if not isinstance(payload, bytes) or len(payload) != 4:
        raise ValueError('Resposta deve conter exatamente quatro bytes')
    if payload[0] not in (0, 1) or payload[1:] != b'\0\0\0':
        raise ValueError('Resposta Phantom desconhecida; estado indisponível')
    return bool(payload[0])
