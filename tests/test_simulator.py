import json
import math
from pathlib import Path
import tempfile
import unittest
from evolinux.model import Simulator


class SimulatorTests(unittest.TestCase):
    def test_controls_and_solo_mute(self):
        model = Simulator()
        self.assertEqual(len(model.channels), 8)
        self.assertTrue(all(v > 0 for v in model.levels(0)))
        model.set_channel(2, 'solo', True)
        self.assertEqual([i for i, v in enumerate(model.levels(0)) if v], [2])
        model.set_channel(2, 'mute', True)
        self.assertEqual(model.levels(0), [0] * 8)

    def test_gain_pan_master_and_pause(self):
        model = Simulator()
        model.set_channel(0, 'solo', True)
        before = model.levels(0)[0]
        model.set_channel(0, 'gain', 6)
        self.assertAlmostEqual(model.levels(0)[0] / before, 10 ** .3)
        model.set_channel(0, 'pan', -1)
        left, right = model.output_levels(0)
        self.assertGreater(left, 0)
        self.assertEqual(right, 0)
        model.master = -60
        self.assertLess(model.output_levels(0)[0], left)
        model.running = False
        self.assertEqual(model.output_levels(0), (0, 0))

    def test_reject_invalid_controls(self):
        model = Simulator()
        for field, value in [('gain', 13), ('gain', math.nan), ('pan', -2),
                             ('mute', 1), ('name', ''), ('phantom', True)]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                model.set_channel(0, field, value)

    def test_scene_roundtrip_and_atomic_validation(self):
        model = Simulator()
        model.set_channel(1, 'name', 'Voz')
        model.set_channel(1, 'gain', -9)
        model.set_channel(1, 'phase', True)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'scene.json'
            model.save(path)
            other = Simulator()
            other.load(path)
            self.assertEqual(model.channels, other.channels)
            data = json.loads(path.read_text())
            data['channels'][0]['gain'] = 4
            data['channels'][7]['gain'] = 100
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                other.load(path)
            self.assertEqual(model.channels, other.channels)
            for invalid in ({}, [], {'format': 'evolinux-simulation', 'version': 1, 'channels': []}):
                path.write_text(json.dumps(invalid))
                with self.assertRaises(ValueError):
                    other.load(path)

    def test_levels_always_bounded(self):
        model = Simulator()
        for i in range(8):
            model.set_channel(i, 'gain', 12)
        for t in range(100):
            self.assertTrue(all(0 <= v <= 1 for v in model.levels(t) + list(model.output_levels(t))))
