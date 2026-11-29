from contextlib import contextmanager
from dataclasses import asdict
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from evolinux.probe_output_pair import inspect, run, with_levels
from evolinux.output_probe import prepare as prepare_tone, digest, execute
from evolinux.pipewire import parse_dump

ROOT = Path(__file__).resolve().parents[1]


def idle_capture():
    capture = json.loads((ROOT / 'inventario-soundcraft.jsonl').read_text().splitlines()[0])['capture']
    dump = json.loads((ROOT / 'diagnostico-pipewire-atual.json').read_text())
    capture['pipewire'] = asdict(parse_dump(dump, capture['devices'][0]['cards']))
    return capture


def test_idle_pipewire_dump_validates_order_and_requires_approval():
    capture = idle_capture()
    original = inspect(capture)
    assert [(port['aux'], port['alsa_channel']) for port in original['ports']] == [
        ('AUX2', 3), ('AUX3', 4)]

    ask, setter, player, negotiator = Mock(return_value=''), Mock(), Mock(), Mock()
    assert run(Mock(), ask=ask, collector=lambda: capture, setter=setter,
               player=player, negotiator=negotiator) == 1
    assert 'NEGOCIAR' in ask.call_args.args[0]
    setter.assert_not_called()
    player.assert_not_called()
    negotiator.assert_not_called()

    node, = [node for node in capture['pipewire']['nodes'] if node['id'] == original['node_id']]
    positions = node['info']['params']['EnumFormat'][0]['position']
    positions[2], positions[3] = positions[3], positions[2]
    with pytest.raises(ValueError, match='Ordem AUX0–AUX23'):
        inspect(capture)


@pytest.mark.parametrize('negotiated_rate', [48000, 44100])
def test_idle_negotiation_checks_rate_before_tones_and_restores(negotiated_rate):
    capture = idle_capture()
    original = inspect(capture)
    node_id = original['node_id']
    writes = []
    silence = []

    def params():
        return next(node for node in capture['pipewire']['nodes'] if node['id'] == node_id)['info']['params']

    def setter(node, values):
        nonlocal capture
        writes.append(values)
        capture = with_levels(capture, node, values)

    @contextmanager
    def negotiate(serial, channel):
        assert serial == original['serial']
        assert channel not in ('AUX2', 'AUX3')
        silence.append('opened')
        params()['Format'] = [dict(params()['EnumFormat'][0], rate=negotiated_rate)]
        try:
            yield Mock(poll=Mock(return_value=None))
        finally:
            params()['Format'] = []
            silence.append('closed')

    answers = iter(('NEGOCIAR', 'AJUSTAR', 'TOCAR', '3=CH11', 'TOCAR', '4=CH12'))
    player = Mock(return_value={'state_unchanged': True})
    kwargs = dict(ask=lambda _: next(answers), collector=lambda: capture, setter=setter,
                  player=player, negotiator=negotiate)
    if negotiated_rate == 48000:
        assert run(Mock(), **kwargs) == 0
        assert player.call_count == 2
    else:
        with pytest.raises(ValueError, match='Formato atual deve ser 48 kHz'):
            run(Mock(), **kwargs)
        player.assert_not_called()
    assert silence == ['opened', 'closed']
    assert len(writes) == 2
    assert inspect(capture) == original


def test_idle_graph_at_wrong_rate_blocks_before_authorization():
    capture = idle_capture()
    capture['pipewire']['rates'] = [('Grafo PipeWire', 'clock.rate', 44100)]
    ask, setter, player, negotiator = Mock(), Mock(), Mock(), Mock()
    with pytest.raises(ValueError, match='Clock atual do grafo'):
        run(Mock(), ask=ask, collector=lambda: capture, setter=setter,
            player=player, negotiator=negotiator)
    for action in (ask, setter, player, negotiator):
        action.assert_not_called()


def session():
    capture = json.loads((ROOT / 'inventario-soundcraft.jsonl').read_text().splitlines()[0])['capture']
    original = inspect(capture)
    levels = original['props']['channelVolumes']
    writes = []

    def set_levels(node, values):
        nonlocal capture
        writes.append(values)
        capture = with_levels(capture, node, values)

    return original, levels, writes, lambda: capture, set_levels


def test_no_setting_or_player_without_approval():
    _, _, writes, collector, setter = session()
    player = Mock()
    result = run(Mock(), ask=lambda _: '', collector=collector, setter=setter, player=player)
    assert result == 1
    assert not writes
    player.assert_not_called()


def test_separate_tones_then_restore_full_snapshot():
    original, levels, writes, collector, setter = session()
    answers = iter(('AJUSTAR', 'TOCAR', '3=CH11', 'TOCAR', '4=CH12'))
    player = Mock(return_value={'state_unchanged': True})
    assert run(Mock(), ask=lambda _: next(answers), collector=collector, setter=setter, player=player) == 0
    assert writes == [levels[:2] + [1.0, 1.0] + levels[4:], levels]
    assert inspect(collector()) == original
    assert [call.args[0]['channel'] for call in player.call_args_list] == ['AUX2', 'AUX3']
    assert all(call.args[0]['peak_dbfs'] == -60 for call in player.call_args_list)


def test_restores_if_interrupted_while_waiting_for_consent():
    original, _, writes, collector, setter = session()

    def ask(_):
        if not writes:
            return 'AJUSTAR'
        raise KeyboardInterrupt

    player = Mock()
    with pytest.raises(KeyboardInterrupt):
        run(Mock(), ask=ask, collector=collector, setter=setter, player=player)
    assert inspect(collector()) == original
    player.assert_not_called()


def test_detects_concurrent_volume_change_and_does_not_overwrite():
    _, levels, writes, collector, setter = session()

    def ask(_):
        if not writes:
            return 'AJUSTAR'
        changed = list(writes[0])
        changed[0] = 0.25
        setter(inspect(collector())['node_id'], changed)
        return 'TOCAR'

    player = Mock(side_effect=lambda *args, collector, **kwargs: collector())
    with pytest.raises(RuntimeError, match='Restauração pendente'):
        run(Mock(), ask=ask, collector=collector, setter=setter, player=player)
    assert len(writes) == 2
    assert inspect(collector())['props']['channelVolumes'][0] == 0.25
    assert levels[0] != 0.25


def test_exploratory_mode_is_limited_to_the_fixed_test_tone():
    initial, levels, _, collector, _ = session()
    capture = with_levels(collector(), initial['node_id'], levels[:2] + [1.0, 1.0] + levels[4:])
    plan = prepare_tone(capture, 'AUX2', 'fixture')
    fake_player = Mock()
    fake_player.return_value.wait.return_value = 0
    fake_player.return_value.poll.return_value = 0
    result = execute(plan, digest(plan), lambda: capture, fake_player, exploratory=True)
    assert result['state_unchanged']
    fake_player.assert_called_once()
    louder = prepare_tone(capture, 'AUX2', 'fixture', peak_dbfs=-59)
    with pytest.raises(ValueError, match='observabilidade'):
        execute(louder, digest(louder), lambda: capture, fake_player, exploratory=True)
    fake_player.assert_called_once()



@pytest.mark.parametrize('refuse', [False, True])
@pytest.mark.parametrize('aux0', [None, 1.331022])
def test_progressive_approval_and_restore(refuse, aux0):
    original, levels, writes, collector, setter = session()
    if aux0 is not None:
        levels[0] = aux0
    answers = ['AJUSTAR', 'tocar', '3=CH11', 'ToCaR', '4=CH12']
    if refuse:
        answers += ['não']
    else:
        answers += ['TOCAR', 'nenhum', 'TOCAR', 'nenhum'] * 2
    answers = iter(answers)
    record = Mock()
    player = Mock(return_value={'state_unchanged': True, 'active_link': {'id': 123}})
    assert run(record, ask=lambda _: next(answers), collector=collector, setter=setter,
               player=player, progressive=True) == int(refuse)
    expected = [(channel, peak, 3) for peak in (-60, -45, -30) for channel in ('AUX2', 'AUX3')]
    if refuse:
        expected = expected[:2]
    plans = [call.args[0] for call in player.call_args_list]
    assert [(p['channel'], p['peak_dbfs'], p['duration_seconds']) for p in plans] == expected
    assert sum(call.args == ('reproducao_concluida',)
               for call in record.call_args_list) == len(expected)
    corrected = [1.0, *levels[1:]] if aux0 is not None else levels
    temporary = corrected[:2] + [1.0, 1.0] + corrected[4:]
    assert writes == ([corrected] if aux0 is not None else []) + [temporary, levels]
    assert inspect(collector()) == original


def test_progressive_restores_aux0_if_pair_adjustment_fails():
    original, levels, writes, collector, setter = session()
    levels[0] = 1.331022
    corrected = [1.0, *levels[1:]]

    def fail_on_pair(node, values):
        if values[2:4] == [1.0, 1.0]:
            raise RuntimeError('Falha no ajuste do par')
        setter(node, values)

    player = Mock()
    with pytest.raises(RuntimeError, match='Falha no ajuste do par'):
        run(Mock(), ask=Mock(return_value='AJUSTAR'), collector=collector,
            setter=fail_on_pair, player=player, progressive=True)
    assert writes == [corrected, levels]
    assert inspect(collector()) == original
    player.assert_not_called()


def test_progressive_execution_records_active_link(monkeypatch):
    from evolinux import output_probe

    initial, levels, _, collector, _ = session()
    capture = with_levels(collector(), initial['node_id'], levels[:2] + [1.0, 1.0] + levels[4:])
    plan = prepare_tone(capture, 'AUX2', 'fixture', peak_dbfs=-30, duration_seconds=3)
    target = initial['ports'][0]['pipewire_port']
    link = dict(target_id=target, state='active', source='evolinux-output-probe:output_AUX2 [ID 99]')
    monkeypatch.setattr(output_probe, 'probe', Mock(return_value=Mock(links=[link])))
    fake_player = Mock()
    fake_player.return_value.wait.return_value = 0
    fake_player.return_value.poll.side_effect = [None, 0]
    result = execute(plan, digest(plan), lambda: capture, fake_player, progressive=True)
    assert result['active_link'] == link
    assert result['state_unchanged']


def test_resume_keeps_silence_through_observations_and_restoration():
    original, _, _, collector, setter = session()
    collector()["pipewire"]["rates"] = [("Grafo PipeWire", "clock.rate", 48000)]
    process = Mock(poll=Mock(return_value=None))
    active = False

    @contextmanager
    def negotiate(serial, channel):
        nonlocal active
        assert serial == original['serial']
        assert channel not in ('AUX2', 'AUX3')
        active = True
        try:
            yield process
        finally:
            assert inspect(collector()) == original
            active = False

    answers = iter(['NEGOCIAR', 'AJUSTAR', 'TOCAR', '3=CH11', 'TOCAR', '4=CH12',
                    'TOCAR', 'nenhum', 'TOCAR', 'nenhum'])

    def ask(prompt):
        if prompt.startswith(('Saída esperada', 'Registre')):
            assert active
        return next(answers)

    player = Mock(return_value={'state_unchanged': True, 'active_link': {'id': 123}})
    assert run(Mock(), ask=ask, collector=collector, setter=setter, player=player,
               negotiator=negotiate, resume=True) == 0
    assert [(call.args[0]['channel'], call.args[0]['peak_dbfs'])
            for call in player.call_args_list] == [
        ('AUX2', -45), ('AUX3', -45), ('AUX2', -30), ('AUX3', -30),
    ]
    assert not active
