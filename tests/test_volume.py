"""Testes puros e mocks: nenhum comando ou consulta de áudio real."""
import math
import unittest
from unittest.mock import Mock, patch
from evolinux.volume import inspect_outputs, plan_volume, VolumeSimulation
from evolinux.pipewire import Snapshot, parse_dump
from evolinux.gui import Application
from test_pipewire import fixture


def snapshot(values=None):
    data = fixture()
    data[2]['info']['props']['object.serial'] = '123'
    data[2]['info']['params'] = {'Props': [values if values is not None else {
        'softVolumes': [1.0, 0.9, 0.8, 0.7], 'channelMap': ['AUX0', 'AUX1', 'AUX2', 'AUX3']} ]}
    return parse_dump(data)


class VolumeTests(unittest.TestCase):
    def test_only_evo_sink_candidates(self):
        outputs = inspect_outputs(snapshot())
        self.assertEqual(len(outputs), 1)
        self.assertEqual(outputs[0].node_id, 12)
        self.assertEqual(outputs[0].pairs, ((0, 1), (2, 3)))
        self.assertEqual(outputs[0].serial, '123')
        self.assertIn('não verificados', outputs[0].evidence)
        self.assertEqual(inspect_outputs(Snapshot()), ())
        self.assertEqual(inspect_outputs(Snapshot(errors=('negado',))), ())

    def test_global_or_hardware_possible_volume_is_not_software_evidence(self):
        for values in ({'volume': 1.0}, {'channelVolumes': [1.0, 1.0], 'channelMap': ['FL', 'FR']},
                       {'softVolumes': [1.0, 1.0]}, {'softVolumes': [1], 'channelMap': ['FL', 'FR']},
                       {'softVolumes': [math.nan, 1], 'channelMap': ['FL', 'FR']},
                       {'softVolumes': [-1, 1], 'channelMap': ['FL', 'FR']},
                       {'softVolumes': [True, 1], 'channelMap': ['FL', 'FR']},
                       {'softVolumes': [1, 1], 'channelMap': ['UNK', 'UNK']}):
            with self.subTest(values=values):
                output, = inspect_outputs(snapshot(values))
                self.assertFalse(output.pairs)
                self.assertIn('Investigar', output.evidence)

    def test_ambiguous_props_no_candidate(self):
        s = snapshot()
        s.nodes[1]['info']['params']['Props'] *= 2
        self.assertFalse(inspect_outputs(s)[0].pairs)

    def test_plan_preserves_other_channels_and_snapshot(self):
        output, = inspect_outputs(snapshot())
        plan = plan_volume(-6, output, (2, 3))
        self.assertEqual(plan.payload['softVolumes'][:2], [1.0, 0.9])
        self.assertAlmostEqual(plan.payload['softVolumes'][2], 10**(-6/20))
        self.assertEqual(plan.payload['softVolumes'][2], plan.payload['softVolumes'][3])
        self.assertEqual(output.soft_volumes, (1.0, 0.9, 0.8, 0.7))
        self.assertFalse(plan.executable)
        self.assertIn('123', plan.destination)
        self.assertIn('NÃO EXECUTADO', plan.warning)
        self.assertEqual(set(plan.payload), {'softVolumes'})

    def test_legacy_preview_keeps_selected_zero(self):
        output, = inspect_outputs(snapshot({'softVolumes': [0, 1, 0, 0.5],
                                            'channelMap': ['AUX0', 'AUX1', 'AUX2', 'AUX3']}))
        plan = plan_volume(-3, output)
        self.assertEqual(plan.payload['softVolumes'][0], 0)
        self.assertEqual(plan.payload['softVolumes'][2:], [0, 0.5])

    def test_invalid_values_and_indices_rejected(self):
        output, = inspect_outputs(snapshot())
        for value in (-61, 1, math.inf, math.nan, '0', True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                plan_volume(value)
        for pair in ((-1, 0), (0, 4), (0, 0), (0,), (True, 1)):
            with self.subTest(pair=pair), self.assertRaises(ValueError):
                plan_volume(-6, output, pair)

    def test_simulation_independent_pairs_and_headphones(self):
        sim = VolumeSimulation()
        self.assertEqual(len(sim.levels), 14)
        names = list(sim.levels)
        sim.set_level(names[0], -20)
        sim.set_level(names[-2], -30)
        sim.set_level(names[-1], -40)
        self.assertEqual([sim.levels[n] for n in (names[0], names[1], names[-2], names[-1])], [-20, 0, -30, -40])
        with self.assertRaises(ValueError):
            sim.set_level('missing', 0)
        with self.assertRaises(ValueError):
            sim.set_level(names[0], -100)
        self.assertEqual(sim.levels[names[0]], -20)
        self.assertEqual(plan_volume(0).linear, 1)
        self.assertAlmostEqual(plan_volume(-60).linear, .001)
        self.assertIsNone(plan_volume(-10).payload)

    @patch('subprocess.run', side_effect=AssertionError('Nenhum subprocesso permitido'))
    def test_planning_never_executes_commands(self, run):
        output, = inspect_outputs(snapshot())
        plan_volume(-10, output)
        sim = VolumeSimulation()
        sim.set_level(next(iter(sim.levels)), -10)
        run.assert_not_called()

    def test_refresh_invalidates_target_but_keeps_simulation(self):
        app = Application.__new__(Application)
        app.volume_model = VolumeSimulation()
        app.volume_model.set_level('Par lógico 01', -25)
        app.volume_destination = Mock()
        app.volume_diagnostics = Mock()
        app.volume_target_combo = Mock()
        app.render_volume_plan = Mock()
        app.apply_volume_snapshot(snapshot())
        self.assertEqual(len(app.volume_targets), 2)
        app.volume_destination.set.assert_called_with('Destino virtual')
        for s in (Snapshot(errors=('negado',)), OSError('falha'), Snapshot()):
            app.apply_volume_snapshot(s)
            self.assertFalse(app.volume_targets)
            app.volume_target_combo.configure.assert_called_with(values=('Destino virtual',))
            self.assertEqual(app.volume_model.levels['Par lógico 01'], -25)
