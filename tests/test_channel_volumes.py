"""Captura em disco e dados sintéticos; nenhum acesso à sessão de áudio."""
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
import unittest
from unittest.mock import patch
from evolinux.channel_volumes import parse_capture, plan_reduction, MAP

TEXT = (Path(__file__).resolve().parents[1] / 'docs/pipewire-volumes-reais.txt').read_text()


class ChannelVolumesTests(unittest.TestCase):
    def setUp(self):
        self.capture = parse_capture(TEXT)

    def test_real_capture_vectors(self):
        c = self.capture
        self.assertEqual(c.channel_map, MAP)
        self.assertEqual(c.soft_volumes, (Decimal('1.000000'),) * 24)
        self.assertEqual([(i, v) for i, v in enumerate(c.channel_volumes) if v],
                         [(0, Decimal('.778683')), (1, Decimal('.346710')), (6, Decimal('.000042'))])
        self.assertEqual(dict(c.identity)['object.serial'], '131')
        self.assertEqual(parse_capture(TEXT.replace('Float 0,', 'Float 0.').replace('Float 1,', 'Float 1.')).channel_volumes,
                         c.channel_volumes)

    def test_all_pairs_both_vectors_exact_preservation(self):
        for c in (self.capture, replace(self.capture,
                    channel_volumes=tuple(Decimal(i) / 29 for i in range(24)),
                    soft_volumes=tuple(Decimal(i) / 31 for i in range(24)))):
            for vector in ('channel_volumes', 'soft_volumes'):
                for pair in range(1, 13):
                    with self.subTest(vector=vector, pair=pair):
                        plan = plan_reduction(c, pair, vector)
                        self.assertFalse(plan.executable)
                        self.assertEqual(len(plan.comparison()), 24)
                        self.assertEqual(plan.restore(plan.after), c)
                        other = 'soft_volumes' if vector == 'channel_volumes' else 'channel_volumes'
                        self.assertIs(getattr(c, other), getattr(plan.after, other))
                        for i, value in enumerate(getattr(c, vector)):
                            actual = getattr(plan.after, vector)[i]
                            if i not in plan.pair or value == 0:
                                self.assertIs(actual, value)
                                self.assertEqual(actual.as_tuple(), value.as_tuple())
                            else:
                                self.assertAlmostEqual(float(actual / value), 10 ** (-3 / 20), places=14)

    def test_invalid_identity_map_vectors_and_ambiguity(self):
        invalid = [TEXT.replace('USB2708:000a', 'USB2708:000b'),
                   TEXT.replace('Audio/Sink', 'Audio/Source'),
                   TEXT.replace('audio.channels = "24"', 'audio.channels = "23"', 1),
                   TEXT.replace('Id 4096', 'Id 4097', 1),
                   TEXT.replace('AudioChannel:AUX1)', 'AudioChannel:AUX0)', 1),
                   TEXT.replace('Float 0,778683', 'Float NaN'),
                   TEXT.replace('Float 0,778683', 'Float -1,000000'),
                   TEXT.replace('Float 0,778683', 'Float 11,000000'),
                   TEXT.replace('        Float 0,778683\n', ''),
                   TEXT.replace('child.type Spa:Float', 'child.type Spa:Id', 1),
                   TEXT + TEXT,
                   TEXT.replace('*\t\tobject.serial = "131"\n', '')]
        for text in invalid:
            with self.subTest(text=text[:40]), self.assertRaises(ValueError):
                parse_capture(text)

    def test_comparison_restore_reject_changes(self):
        p = plan_reduction(self.capture, 1)
        for i in range(24):
            values = list(p.after.channel_volumes)
            values[i] += Decimal('.000001')
            changed = replace(p.after, channel_volumes=tuple(values))
            with self.assertRaises(ValueError):
                p.comparison(changed)
            with self.assertRaises(ValueError):
                p.restore(changed)
        for changed in (replace(p.after, identity=tuple((k, '999' if k == 'object.serial' else v)
                                                       for k, v in p.after.identity)),
                        replace(p.after, channel_map=tuple(reversed(MAP))),
                        replace(p.after, soft_volumes=(Decimal('.5'),) * 24),
                        replace(p.after, source='outro contexto')):
            with self.assertRaises(ValueError):
                p.restore(changed)

    def test_invalid_selection(self):
        for pair in (0, 13, True, 1.0, '1', None):
            with self.assertRaises(ValueError):
                plan_reduction(self.capture, pair)
        with self.assertRaises(ValueError):
            plan_reduction(self.capture, 1, 'volume')

    @patch('subprocess.run', side_effect=AssertionError('Proibido'))
    def test_no_commands(self, run):
        c = parse_capture(TEXT)
        p = plan_reduction(c, 1)
        p.comparison()
        p.restore(p.after)
        run.assert_not_called()

class OfflineGuiTests(unittest.TestCase):
    def test_gui_handlers_without_display_or_audio(self):
        from unittest.mock import Mock
        from evolinux.gui import Application
        app = Application.__new__(Application)
        app.channel_tree = Mock()
        app.channel_tree.get_children.return_value = ()
        app.channel_status = Mock()
        app.channel_pair = Mock()
        app.channel_pair.get.return_value = '4'
        app.channel_vector = Mock()
        app.channel_vector.get.return_value = 'channel_volumes'
        path = Path(__file__).resolve().parents[1] / 'docs/pipewire-volumes-reais.txt'
        app.load_channel_capture(path)
        c = app.channel_capture
        self.assertIsNotNone(c)
        self.assertEqual(app.channel_tree.insert.call_count, 24)
        app.simulate_channel_pair()
        self.assertEqual(app.channel_plan.pair, (6, 7))
        self.assertEqual(app.channel_plan.after.channel_volumes[7], Decimal(0))
        self.assertLess(app.channel_plan.after.channel_volumes[6], c.channel_volumes[6])
        app.restore_channel_pair()
        self.assertIs(app.channel_capture, c)
        self.assertIsNone(app.channel_plan)
        with patch('pathlib.Path.read_text', return_value='invalid'):
            app.load_channel_capture(path)
        self.assertIsNone(app.channel_capture)
        self.assertIsNone(app.channel_plan)
