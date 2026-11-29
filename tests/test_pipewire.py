"""Fixtures sintéticas; nenhum teste consulta a sessão de áudio."""
import json
import queue
import subprocess
import unittest
from unittest.mock import Mock, patch
from evolinux.pipewire import Snapshot, parse_dump, probe
from evolinux.gui import Application


def obj(identity, kind, p=None, **info):
    return dict(id=identity, type='PipeWire:Interface:' + kind, info=dict(props=p or {}, **info))


def fixture():
    return [obj(10, 'Device', {'device.vendor.id': '0x2708', 'device.product.id': '0x000a'}),
            obj(11, 'Node', {'device.id': '10', 'media.class': 'Audio/Source', 'node.name': 'evo.capture'},
                params={'Format': [{'rate': 48000}], 'EnumFormat': [{'rate': 96000}]}),
            obj(12, 'Node', {'device.id': 10, 'media.class': 'Audio/Sink', 'node.name': 'evo.playback'}),
            obj(20, 'Port', {'node.id': 11, 'port.direction': 'out', 'port.name': 'capture_AUX0', 'audio.channel': 'AUX0'}),
            obj(21, 'Port', {'node.id': 12, 'port.direction': 'in', 'port.name': 'playback_FL', 'audio.channel': 'FL'}),
            obj(22, 'Port', {'node.id': 12, 'port.direction': 'out', 'port.monitor': 'true', 'audio.channel': 'FL'}),
            obj(23, 'Port', {'node.id': 11, 'port.direction': 'out', 'port.control': True}),
            obj(30, 'Node', {'node.name': 'recorder', 'media.class': 'Stream/Input/Audio'}),
            obj(31, 'Port', {'node.id': 30, 'port.name': 'input_FL'}),
            obj(40, 'Link', {}, **{'output-port-id': 20, 'input-port-id': 31, 'state': 'active'}),
            obj(41, 'Link', {'link.output.port': '31', 'link.input.port': '21'}, state='paused'),
            obj(42, 'Link', {}, **{'output-port-id': 31, 'input-port-id': 99})]


class ParserTests(unittest.TestCase):
    def test_usb_association_ports_counts_and_connections(self):
        s = parse_dump(fixture())
        self.assertEqual((len(s.devices), len(s.nodes), len(s.ports), s.inputs, s.outputs), (1, 2, 4, 1, 1))
        self.assertEqual([p['role'] for p in s.ports], ['captura', 'reprodução', 'monitor', 'outro'])
        self.assertEqual(len(s.links), 2)
        self.assertIn('recorder:input_FL', s.links[0]['target'])
        self.assertEqual(s.links[0]['state'], 'active')
        self.assertEqual(s.ports[0]['channel'], 'AUX0')

    def test_negotiated_rate_does_not_use_enumformat(self):
        s = parse_dump(fixture())
        self.assertEqual(s.rates, (('Node 11', 'Format.rate (negociado)', 48000),))

    def test_graph_clock_separate_from_device(self):
        data = fixture() + [dict(obj(50, 'Metadata', {'metadata.name': 'settings'}),
            metadata=[{'key': 'clock.rate', 'value': '44100'}])]
        self.assertIn(('Grafo PipeWire', 'clock.rate', '44100'), parse_dump(data).rates)

    def test_card_fallback_and_decimal_usb_ids(self):
        data = fixture()
        data[0]['info']['props'] = {'api.alsa.card': '3'}
        self.assertFalse(parse_dump(data).devices)
        self.assertEqual(parse_dump(data, (3,)).inputs, 1)
        data[0]['info']['props'] = {'device.vendor.id': 9992, 'device.product.id': 10}
        self.assertEqual(parse_dump(data).inputs, 1)

    def test_names_do_not_identify_unrelated_devices(self):
        data = fixture()
        data[0]['info']['props'] = {'device.name': 'Audient EVO 16', 'device.vendor.id': '0x1234'}
        self.assertEqual(parse_dump(data), Snapshot())

    def test_empty_and_invalid_snapshots(self):
        self.assertEqual(parse_dump([]), Snapshot())
        for data in ({}, [None], [{}], [dict(id=1, info=None)]):
            with self.subTest(data=data), self.assertRaises(ValueError):
                parse_dump(data)

    def test_direct_node_and_missing_peer(self):
        data = fixture()
        data[1]['info']['props'].update({'device.vendor.id': '0x2708', 'device.product.id': 10})
        data = data[1:]
        data = [o for o in data if o['id'] != 31]
        s = parse_dump(data)
        self.assertEqual(s.inputs, 1)
        self.assertIn('ID 31', s.links[0]['target'])

    def test_multiple_devices_and_string_ids(self):
        data = fixture() + [obj('60', 'Device', {'device.vendor.id': '0x2708', 'device.product.id': 10}),
                obj('61', 'Node', {'device.id': '60', 'media.class': 'Audio/Source'}),
                obj('62', 'Port', {'node.id': '61', 'port.direction': 'out', 'audio.channel': 'AUX1'})]
        self.assertEqual((len(parse_dump(data).devices), parse_dump(data).inputs), (2, 2))


class ProbeTests(unittest.TestCase):
    @patch('evolinux.hardware.detect_devices', return_value=())
    @patch('evolinux.pipewire.subprocess.run')
    def test_query_is_fixed_readonly_command(self, run, detect):
        run.return_value = Mock(returncode=0, stdout=json.dumps(fixture()))
        self.assertEqual(probe().inputs, 1)
        run.assert_called_once_with(['pw-dump'], capture_output=True, text=True, timeout=5, check=False)

    @patch('evolinux.pipewire.subprocess.run')
    def test_unavailable_permission_timeout_and_bad_json(self, run):
        for error in (FileNotFoundError('pw-dump'), PermissionError('negado'), subprocess.TimeoutExpired('pw-dump', 5)):
            run.side_effect = error
            self.assertTrue(probe().errors)
        run.side_effect = None
        run.return_value = Mock(returncode=1, stderr='Operation not permitted')
        self.assertIn('Operation not permitted', probe().errors[0])
        run.return_value = Mock(returncode=0, stdout='invalid')
        with patch('evolinux.hardware.detect_devices', return_value=()):
            self.assertTrue(probe().errors)


class IntegrationTests(unittest.TestCase):
    def app(self):
        app = Application.__new__(Application)
        app.closed = False
        app.pipewire_busy = False
        app.pipewire_queue = queue.Queue()
        app.root = Mock()
        return app

    def test_worker_enqueues_success_and_failure(self):
        app = self.app()
        app.pipewire_probe_function = Mock(return_value=Snapshot())
        app.read_pipewire()
        self.assertEqual(app.pipewire_queue.get_nowait(), Snapshot())
        app.pipewire_probe_function.side_effect = OSError('erro')
        app.read_pipewire()
        self.assertIsInstance(app.pipewire_queue.get_nowait(), OSError)

    def test_refresh_does_not_overlap_and_stops(self):
        app = self.app()
        app.apply_pipewire_snapshot = Mock()
        with patch('evolinux.gui.threading.Thread') as thread:
            app.poll_pipewire()
            app.poll_pipewire()
            thread.assert_called_once()
            app.pipewire_queue.put(Snapshot())
            app.poll_pipewire()
            app.apply_pipewire_snapshot.assert_called_once_with(Snapshot())
            self.assertFalse(app.pipewire_busy)
            app.closed = True
            app.root.reset_mock()
            app.poll_pipewire()
            app.root.after.assert_not_called()

    def test_display_rows_and_clear_on_failure_or_disconnect(self):
        app = self.app()
        app.pipewire_tree = Mock()
        app.pipewire_tree.get_children.return_value = ('old',)
        app.pipewire_status = Mock()
        app.apply_pipewire_snapshot(parse_dump(fixture()))
        self.assertIn('1 entradas', app.pipewire_status.set.call_args.args[0])
        self.assertTrue(any('Conexão' in c.kwargs.get('values', ()) for c in app.pipewire_tree.insert.call_args_list))
        app.pipewire_tree.reset_mock()
        app.apply_pipewire_snapshot(Snapshot(errors=('negado',)))
        app.pipewire_tree.delete.assert_called_once_with('old')
        app.pipewire_tree.insert.assert_not_called()
        app.apply_pipewire_snapshot(Snapshot())
        self.assertIn('não exposta', app.pipewire_status.set.call_args.args[0])

    def test_close_cancels_all_timers(self):
        app = self.app()
        app.pipewire_timer, app.hardware_timer, app.timer = 'pw', 'alsa', 'mixer'
        app.close()
        self.assertEqual([c.args[0] for c in app.root.after_cancel.call_args_list], ['pw', 'alsa', 'mixer'])
        app.root.destroy.assert_called_once()
