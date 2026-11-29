from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

from evolinux.soundcraft import DAW, Session

BASE = [0x3f, 0x40, 0x41, 0x42, 0x43, 0x44, 0x43, 0x44]


class FakeRoute:
    def __init__(self):
        self.identity = None
        self.device = {'busnum': '2', 'devnum': '11'}
        self.values = list(BASE)
        self.writes = []
        self.interrupt = False

    def read(self, jacks):
        if self.identity not in (None, self.device):
            raise ValueError('Identidade USB mudou')
        self.identity = self.device.copy()
        return tuple(self.values[jack - 1] for jack in jacks)

    def write(self, jack, old, new):
        assert self.values[jack - 1] == old
        self.values[jack - 1] = new
        self.writes.append((jack, old, new))
        if self.interrupt:
            raise OSError('USB interrompido depois da escrita')


class SessionTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'backup.json'
        self.route = FakeRoute()
        self.pw = dict(node_id=126, usb=self.route.device.copy(),
                       props=dict(channelVolumes=[0.2] * 24))
        self.session = self.new_session()

    def new_session(self):
        session = Session(path=self.path, route=self.route, setter=self.set_levels)
        session.read_volumes = self.read_volumes
        return session

    def read_volumes(self, *, idle):
        return deepcopy(self.pw)

    def set_levels(self, node, levels):
        self.assertEqual(node, self.pw['node_id'])
        self.pw['props']['channelVolumes'] = levels.copy()

    def configure(self, jacks, *, original=False):
        routes, _, _, identity, _ = self.session.snapshot()
        self.session.configure(identity, routes, jacks, original=original)

    def test_individual_batch_volume_and_restore(self):
        self.configure((5,))
        self.assertEqual(self.route.writes, [(5, 0x43, 4)])
        self.configure((5,), original=True)
        self.assertEqual(self.route.values, BASE)
        self.configure(range(1, 9))
        self.assertEqual(self.route.values, DAW)

        routes, pw, _, identity, _ = self.session.snapshot()
        self.session.volume(identity, routes, pw, 5, 0.5)
        self.assertEqual(self.pw['props']['channelVolumes'], [0.2] * 4 + [0.5] + [0.2] * 19)
        self.new_session().restore()
        self.assertEqual(self.route.values, BASE)
        self.assertEqual(self.pw['props']['channelVolumes'], [0.2] * 24)
        self.assertFalse(self.path.exists())

    def test_restore_recovers_write_completed_before_interruption(self):
        self.route.interrupt = True
        with self.assertRaises(OSError):
            self.configure(range(1, 9))
        self.assertEqual(self.route.values, [0, *BASE[1:]])
        self.assertIsNotNone(self.session.load()['pending'])
        self.route.interrupt = False
        self.new_session().restore()
        self.assertEqual(self.route.values, BASE)
        self.assertFalse(self.path.exists())

    def test_refuse_stale_route_and_external_replacement(self):
        routes, _, _, identity, _ = self.session.snapshot()
        self.route.values[0] = 0x32
        with self.assertRaisesRegex(ValueError, 'Roteamento mudou'):
            self.session.configure(identity, routes, (1,))
        self.assertFalse(self.route.writes)
        self.configure((1,))
        self.route.values[1] = 0x33
        with self.assertRaisesRegex(ValueError, 'Estado externo divergiu'):
            self.session.restore()
        self.assertTrue(self.path.exists())
        self.assertEqual(len(self.route.writes), 1)

    def test_unknown_route_aborts_batch_before_any_write(self):
        self.route.values[-1] = 0xff
        with self.assertRaisesRegex(ValueError, 'fora do mapa'):
            self.configure(range(1, 9))
        self.assertFalse(self.route.writes)
        self.assertFalse(self.path.exists())
