import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock
import wave

from evolinux.output_probe import prepare, state, digest, execute, write_tone

ROOT = Path(__file__).resolve().parents[1]


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.capture = json.loads((ROOT / 'diagnostico-saidas-20261109-230752-926704.json').read_text())
        self.measurement = dict(reference_dbu=12, evo_gain_db=0, receiver_gain_db=0,
                                indicator_threshold_dbu=-70, margin_db=6,
                                reference_source='fixture sintética', evo_gain_source='fixture sintética',
                                indicator_source='fixture sintética; não usar no hardware')
        self.plan = prepare(self.capture, 'AUX0', 'fixture: mesa desconectada, teste offline',
                            measurement=self.measurement)

    def test_candidate_is_not_physical_mapping(self):
        self.assertEqual(self.plan['physical_mapping'], 'unknown')
        self.assertEqual(self.plan['state']['node_id'], 49)
        for channel in ('AUX1', 'AUX2'):
            with self.assertRaises(ValueError):
                prepare(self.capture, channel, 'fixture')

    def test_missing_confirmation_does_no_io(self):
        collector, player = Mock(), Mock()
        with self.assertRaises(PermissionError):
            execute(self.plan, '', collector, player)
        collector.assert_not_called()
        player.assert_not_called()

    def test_changed_identity_volume_link_and_contract_abort(self):
        variants = []
        for change in ('serial', 'volume', 'link', 'usb'):
            capture = copy.deepcopy(self.capture)
            node = next(n for n in capture['pipewire']['nodes'] if n['id'] == 49)
            if change == 'serial':
                node['info']['props']['object.serial'] = 999
            elif change == 'volume':
                node['info']['params']['Props'][0]['channelVolumes'][0] = 0.5
            elif change == 'link':
                capture['pipewire']['links'] = []
            else:
                capture['devices'][0]['attributes']['devnum'] = '999'
            variants.append(capture)
        for capture in variants:
            player = Mock()
            with self.assertRaises(ValueError):
                execute(self.plan, digest(self.plan), lambda: capture, player)
            player.assert_not_called()
        plan = dict(self.plan, duration_seconds=20)
        with self.assertRaises(ValueError):
            execute(plan, digest(plan), lambda: self.capture, Mock())

    def test_revalidation_and_own_player_cleanup(self):
        process = Mock()
        process.wait.side_effect = [subprocess.TimeoutExpired('fixture', 5), 0]
        process.poll.return_value = None
        player = Mock(return_value=process)
        collector = Mock(return_value=self.capture)
        with self.assertRaises(subprocess.TimeoutExpired):
            execute(self.plan, digest(self.plan), collector, player)
        self.assertEqual(collector.call_count, 2)
        process.terminate.assert_called_once()
        command = player.call_args.args[0]
        self.assertEqual(command[command.index('--target') + 1], '51')
        self.assertIn('stream.dont-remix=true', command[command.index('--properties') + 1])

    def test_second_read_change_prevents_player(self):
        changed = copy.deepcopy(self.capture)
        changed['pipewire']['links'] = []
        collector = Mock(side_effect=[self.capture, changed])
        player = Mock()
        with self.assertRaises(ValueError):
            execute(self.plan, digest(self.plan), collector, player)
        player.assert_not_called()

    def test_tone_amplitude_envelope_and_other_23_channels(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'test.wav'
            write_tone(path, 'AUX7')
            with wave.open(str(path)) as wav:
                self.assertEqual((wav.getnchannels(), wav.getnframes(), wav.getframerate()), (24, 48000, 48000))
                data = wav.readframes(48000)
            peak = 0
            for n in range(48000):
                frame = data[n * 72:(n + 1) * 72]
                self.assertEqual(frame[:21] + frame[24:], bytes(69))
                peak = max(peak, abs(int.from_bytes(frame[21:24], 'little', signed=True)))
            self.assertLessEqual(peak, 8388)
            self.assertGreater(peak, 8300)
            self.assertEqual(data[:72], bytes(72))
            self.assertEqual(data[-72:], bytes(72))

    def test_success_returns_actual_final_state(self):
        process = Mock()
        process.wait.return_value = 0
        process.poll.return_value = 0
        result = execute(self.plan, digest(self.plan), lambda: self.capture, Mock(return_value=process))
        self.assertTrue(result['state_unchanged'])
        process.terminate.assert_not_called()

    def test_save_paths_and_refuse_overwrite(self):
        from evolinux.output_probe import save
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'capture.json'
            save(output, {'bridge_path': Path('/dev/evo16_readonly')})
            self.assertEqual(json.loads(output.read_text())['bridge_path'], '/dev/evo16_readonly')
            with self.assertRaises(FileExistsError):
                save(output, {})


    def test_unknown_speaker_and_indicator_block_even_with_confirmation(self):
        plan = prepare(self.capture, 'AUX0', 'fixture', peak_dbfs=-30, duration_seconds=3)
        player = Mock()
        self.assertFalse(plan['level_budget']['observable'])
        with self.assertRaisesRegex(ValueError, 'observabilidade'):
            execute(plan, digest(plan), lambda: self.capture, player)
        player.assert_not_called()

    def test_insufficient_level_never_auto_increases(self):
        measurement = dict(self.measurement, evo_gain_db=-112)
        plan = prepare(self.capture, 'AUX0', 'fixture', -30, 3, measurement)
        self.assertFalse(plan['level_budget']['observable'])
        self.assertEqual(plan['peak_dbfs'], -30)
        self.assertLess(plan['level_budget']['predicted_indicator_dbu'], -100)

    def test_observable_tone_duration_and_peak(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'tone.wav'
            write_tone(path, 'AUX0', -30, 3)
            with wave.open(str(path)) as wav:
                self.assertEqual(wav.getnframes(), 144000)
                data = wav.readframes(144000)
            peak = max(abs(int.from_bytes(data[n:n+3], 'little', signed=True))
                       for n in range(0, len(data), 72))
            self.assertLessEqual(peak, (2**23 - 1) * 10**(-30/20))
            self.assertGreater(peak, 260000)
        for peak, duration in [(-10, 1), (-30, 4), (float('nan'), 1)]:
            with self.assertRaises(ValueError):
                prepare(self.capture, 'AUX0', 'fixture', peak, duration)

    def test_volume_layers_are_not_double_counted(self):
        from evolinux.output_levels import budget
        props = self.plan['state']['props']
        levels = budget(props, 0, -30, self.measurement)
        self.assertAlmostEqual(levels['host_peak_dbfs'], -30.261741, places=4)
        self.assertEqual(levels['internal_routing'], 'unknown')
        self.assertFalse(budget(dict(props, volume=0.5), 0, -30, self.measurement)['observable'])
        self.assertFalse(budget(dict(props, mute=True), 0, -30, self.measurement)['observable'])
