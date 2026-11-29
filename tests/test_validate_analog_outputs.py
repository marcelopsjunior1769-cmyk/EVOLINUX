import json
from pathlib import Path
from unittest.mock import Mock

from evolinux.validate_analog_outputs import linux_channel, observation, run, windows_channels

ROOT = Path(__file__).resolve().parents[1]


def capture():
    return json.loads((ROOT / 'diagnostico-saidas-20261109-230752-926704.json').read_text())


def test_windows_and_linux_join_all_eight_channels():
    snapshot = capture()
    channels = list(windows_channels())
    assert [row['pair'] for row in channels[::2]] == ['1/2', '3/4', '5/6', '7/8']
    for index, row in enumerate(channels):
        linux = linux_channel(snapshot, row)
        assert linux['aux'] == f'AUX{index}'
        assert linux['alsa_channel'] == index + 1
        assert row['windows']['payload'] == f'{index:02x}'


def test_default_only_records_inventory_and_correlation():
    ask, executor, record = Mock(), Mock(), Mock()
    assert run(record, ask=ask, collector=capture, executor=executor) == 0
    ask.assert_not_called()
    executor.assert_not_called()
    assert len([call for call in record.call_args_list if call.args == ('correlacao',)]) == 8


def test_signal_requires_explicit_consent_and_observation():
    setup = dict(equipment='fixture', outputs={'1': {'measurement': dict(
        reference_dbu=12, evo_gain_db=0, receiver_gain_db=0, indicator_threshold_dbu=-70,
        margin_db=6, reference_source='fixture', evo_gain_source='fixture',
        indicator_source='fixture')}})
    executor = Mock(return_value={'state_unchanged': True})
    record = Mock()
    run(record, setup=setup, ask=Mock(return_value='não'), collector=capture, executor=executor)
    executor.assert_not_called()

    run(record, setup=setup, ask=Mock(side_effect=['AUTORIZO', '1=CH7']),
        collector=capture, executor=executor)
    executor.assert_called_once()
    assert any(call.kwargs.get('status') == 'confirmado' for call in record.call_args_list)
    assert record.call_args.kwargs['pairs']['1/2'] is False
    assert observation('1=CH7, 2=CH8', 1)['status'] == 'divergente'
    assert observation('nenhum', 1)['status'] == 'sem_sinal'
