"""Orçamento de nível condicional; nunca transforma silêncio em ausência de rota."""
import math


def finite(value, name):
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError(f'{name}: esperado número finito')
    return value


def attenuation(value):
    finite(value, 'volume')
    if not 0 <= value <= 1:
        raise ValueError('Volume fora de 0…1')
    return None if value == 0 else 20 * math.log10(value)


def budget(volumes, index, peak_dbfs, measurement=None):
    """Referência dBu deve ser para seno full-scale, não pico instantâneo em volts.

    volume global não é multiplicado novamente sobre channelVolumes: sua
    relação depende da implementação. Exige unidade para remover a ambiguidade.
    O ganho elétrico exige medição externa, inclusive para Main.
    """
    channel = volumes['channelVolumes'][index]
    soft = volumes['softVolumes'][index]
    channel_db, soft_db = attenuation(channel), attenuation(soft)
    result = dict(pipewire=dict(global_volume=volumes.get('volume'),
                               channel_volume=channel, channel_db=channel_db,
                               soft_volume=soft, soft_db=soft_db,
                               mute=volumes.get('mute'), soft_mute=volumes.get('softMute')),
                  source_peak_dbfs=peak_dbfs,
                  speaker=dict(display='0 relatado pelo usuário; não significa 0 dB',
                               documented_gain_db=None),
                  internal_routing='unknown', observable=False,
                  no_indication_means='inconclusivo; não demonstra ausência de rota')
    reasons = []
    if channel_db is None or soft_db is None:
        reasons.append('Canal zerado no PipeWire')
    if volumes.get('mute') is not False or volumes.get('softMute') is not False:
        reasons.append('Mute/softMute ativo ou desconhecido')
    if volumes.get('volume') != 1:
        reasons.append('Semântica do volume global não unitário requer revisão')
    host = None if channel_db is None or soft_db is None else peak_dbfs + channel_db + soft_db
    result['host_peak_dbfs'] = host
    # Referência oficial DAC de linha: 0 dBFS = +12 dBu; não usar a de fones.
    result['unity_path_example_dbu'] = None if host is None else 12 + host
    result['example_condition'] = 'Seno full-scale como referência, sem atenuação adicional EVO/cabo; não é medição'
    if measurement is None:
        reasons.append('Faltam referência de nível, atenuação EVO e sensibilidade do indicador')
    else:
        required = ('reference_dbu', 'evo_gain_db', 'receiver_gain_db', 'indicator_threshold_dbu', 'margin_db')
        for key in required:
            finite(measurement.get(key), key)
        if not 0 <= measurement['margin_db'] <= 20 or measurement['evo_gain_db'] > 0:
            raise ValueError('Margem ou ganho EVO inválido')
        for key in ('reference_source', 'evo_gain_source', 'indicator_source'):
            if not isinstance(measurement.get(key), str) or not measurement[key].strip():
                raise ValueError(f'Falta evidência: {key}')
        result['measurement'] = dict(measurement)
        result['speaker']['documented_gain_db'] = measurement['evo_gain_db']
        predicted = None if host is None else (measurement['reference_dbu'] + host
                    + measurement['evo_gain_db'] + measurement['receiver_gain_db'])
        result['predicted_indicator_dbu'] = predicted
        if predicted is None or predicted < measurement['indicator_threshold_dbu'] + measurement['margin_db']:
            reasons.append('Nível previsto insuficiente para margem do indicador')
    result['blockers'] = reasons
    result['observable'] = not reasons
    return result
