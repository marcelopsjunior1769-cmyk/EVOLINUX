import unittest
from unittest.mock import Mock
from evolinux.gui import Application
from evolinux.pipewire import Snapshot, parse_dump
from evolinux.real_mixer import channels, classification, MeterReading
from test_pipewire import fixture, obj


class RealMixerTests(unittest.TestCase):
    def test_24_channels_each_monitors_separate_natural_order(self):
        data = fixture()[:3]
        for i in reversed(range(24)):
            for node, direction, prefix, offset in [(11, 'out', 'capture', 100), (12, 'in', 'playback', 200)]:
                data.append(obj(offset+i, 'Port', {'node.id': node, 'port.direction': direction,
                    'port.name': f'{prefix}_AUX{i}', 'audio.channel': f'AUX{i}'}))
            data.append(obj(300+i, 'Port', {'node.id': 12, 'port.direction': 'out', 'port.monitor': True}))
        snapshot = parse_dump(data)
        for role in ('captura', 'reprodução'):
            rows = channels(snapshot, role)
            self.assertEqual(len(rows), 24)
            self.assertEqual([r.position for r in rows], [f'AUX{i}' for i in range(24)])
            self.assertTrue(all(r.family == 'Não identificado' for r in rows))
            self.assertTrue(all('Indisponível' in r.meter for r in rows))

    def test_label_is_not_physical_verification(self):
        for label, expected in [('ADAT 1', 'Digital'), ('S/PDIF 2', 'Digital'),
                                ('Analog 8', 'Analógico'), ('capture_AUX0', 'Não identificado'),
                                ('playback_FL', 'Não identificado'), ('ADAT Analog', 'Não identificado')]:
            family, evidence = classification({'name': label})
            self.assertEqual(family, expected)
            self.assertNotIn('confirmado', evidence)

    def test_connections_use_ids_and_include_peer_and_state(self):
        s = parse_dump(fixture())
        self.assertIn('recorder:input_FL', channels(s, 'captura')[0].connections)
        self.assertIn('[active]', channels(s, 'captura')[0].connections)
        self.assertIn('[paused]', channels(s, 'reprodução')[0].connections)
        s.links[0]['source_id'] = '20'
        self.assertIn('#40', channels(s, 'captura')[0].connections)

    def test_no_links_and_missing_meter_are_not_silence(self):
        s = parse_dump(fixture()[:-3])
        self.assertEqual(channels(s, 'captura')[0].connections, 'Sem links no snapshot')
        self.assertIsNone(MeterReading(11, 20).peak)

    def test_ui_refresh_clears_stale_rows_and_rates(self):
        app = Application.__new__(Application)
        app.real_trees = {'captura': Mock(), 'reprodução': Mock()}
        app.real_status, app.real_rates = Mock(), Mock()
        for tree in app.real_trees.values():
            tree.get_children.return_value = ('old',)
        app.apply_real_snapshot(parse_dump(fixture()))
        for tree in app.real_trees.values():
            tree.insert.assert_called_once()
            tree.reset_mock()
        self.assertIn('48000', app.real_rates.set.call_args.args[0])
        for snapshot in (Snapshot(errors=('negado',)), OSError('falha'), Snapshot()):
            app.apply_real_snapshot(snapshot)
            for tree in app.real_trees.values():
                tree.insert.assert_not_called()
            self.assertIn('não informada', app.real_rates.set.call_args.args[0])
