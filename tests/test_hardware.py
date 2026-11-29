import ctypes
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from evolinux.hardware import AlsaReader, Control, Device, Snapshot, detect_devices, probe


class DetectionTests(unittest.TestCase):
    def test_exact_usb_identity_card_ancestry_and_disconnect(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            usb, sound = base / 'usb', base / 'sound'
            usb.mkdir()
            sound.mkdir()
            for name, vendor, product in [('evo', '2708', '000a'), ('other', '2708', '000b')]:
                node = usb / name
                node.mkdir()
                (node / 'idVendor').write_text(vendor)
                (node / 'idProduct').write_text(product)
                (node / 'audio' / 'card7').mkdir(parents=True)
            (usb / 'interface-without-id').mkdir()
            (sound / 'card7').symlink_to(usb / 'evo' / 'audio' / 'card7')
            devices = detect_devices(usb, sound)
            self.assertEqual(devices, (Device((usb / 'evo').resolve(), (7,)),))
            (usb / 'evo' / 'idProduct').unlink()
            self.assertEqual(detect_devices(usb, sound), ())

    def test_usb_connected_without_alsa(self):
        device = Device(Path('/fake'), ())
        with patch('evolinux.hardware.detect_devices', return_value=(device,)), patch('evolinux.hardware.AlsaReader'):
            result = probe()
        self.assertTrue(result.devices)
        self.assertIn('nenhuma placa ALSA', result.errors[0])

    def test_disconnected_does_not_open_alsa(self):
        with patch('evolinux.hardware.detect_devices', return_value=()), patch('evolinux.hardware.AlsaReader') as reader:
            self.assertEqual(probe(), Snapshot())
            reader.assert_not_called()

    def test_probe_values_and_errors(self):
        device = Device(Path('/fake'), (3,))
        control = Control(3, 1, 'Real ALSA', 'integer', (12, 34))
        with patch('evolinux.hardware.detect_devices', return_value=(device,)), patch('evolinux.hardware.AlsaReader') as reader:
            reader.return_value.read_card.return_value = (control,)
            self.assertEqual(probe().controls, (control,))
            reader.return_value.read_card.side_effect = PermissionError('acesso negado')
            result = probe()
            self.assertTrue(result.devices)
            self.assertEqual(result.controls, ())
            self.assertIn('acesso negado', result.errors[0])

    def test_hotplug_discards_stale_values(self):
        device = Device(Path('/fake'), (3,))
        with patch('evolinux.hardware.detect_devices', side_effect=[(device,), (device,), ()]), patch('evolinux.hardware.AlsaReader') as reader:
            reader.return_value.read_card.return_value = (Control(3, 1, 'Stale', 'integer', (99,)),)
            result = probe()
            self.assertEqual(result.controls, ())
            self.assertTrue(result.errors)


class NativeReaderTests(unittest.TestCase):
    def library(self):
        lib = Mock()
        for name in ['snd_ctl_open', 'snd_ctl_close', 'snd_ctl_elem_list',
                     'snd_ctl_elem_list_alloc_space', 'snd_ctl_elem_info', 'snd_ctl_elem_read']:
            getattr(lib, name).return_value = 0
        for kind in ('list', 'id', 'info', 'value'):
            getattr(lib, f'snd_ctl_elem_{kind}_malloc').return_value = 0
        lib.snd_ctl_elem_list_get_count.return_value = 1
        lib.snd_ctl_elem_list_get_used.return_value = 1
        lib.snd_ctl_elem_id_get_numid.return_value = 7
        lib.snd_ctl_elem_id_get_name.return_value = b'Test Volume'
        lib.snd_ctl_elem_info_get_type.return_value = 2
        lib.snd_ctl_elem_info_get_count.return_value = 2
        lib.snd_ctl_elem_info_is_readable.return_value = 1
        lib.snd_ctl_elem_value_get_integer.side_effect = [45, 67]
        lib.snd_ctl_elem_id_get_index.return_value = 0
        lib.snd_ctl_elem_id_get_interface.return_value = 2
        lib.snd_ctl_elem_info_is_writable.return_value = 1
        for kind in ('integer', 'integer64'):
            for bound, value in [('min', 0), ('max', 127), ('step', 1)]:
                getattr(lib, f'snd_ctl_elem_info_get_{bound}' + ('64' if kind == 'integer64' else '')).return_value = value
        lib.snd_strerror.return_value = b'permission denied'
        return lib

    def test_readonly_handle_and_real_values(self):
        lib = self.library()
        rows = AlsaReader(lib).read_card(3)
        self.assertEqual(rows, (Control(3, 7, 'Test Volume', 'integer', (45, 67), '', 0, 2, True, True, 0, 127, 1),))
        self.assertEqual(lib.snd_ctl_open.call_args.args[1:], (b'hw:3', 4))
        lib.snd_ctl_close.assert_called_once()
        self.assertFalse(any('write' in call[0] or 'lock' in call[0] for call in lib.mock_calls))
        for kind in ('list', 'id', 'info', 'value'):
            getattr(lib, f'snd_ctl_elem_{kind}_free').assert_called_once()

    def test_index_range_and_permissions_survive_read(self):
        lib = self.library()
        lib.snd_ctl_elem_id_get_index.return_value = 47
        lib.snd_ctl_elem_info_is_writable.return_value = 0
        lib.snd_ctl_elem_info_get_min.return_value = -100
        row, = AlsaReader(lib).read_card(3)
        self.assertEqual((row.index, row.interface, row.minimum, row.maximum, row.step),
                         (47, 2, -100, 127, 1))
        self.assertTrue(row.readable)
        self.assertFalse(row.writable)

    def test_read_failure_closes_handle(self):
        lib = self.library()
        lib.snd_ctl_elem_read.return_value = -13
        with self.assertRaises(OSError):
            AlsaReader(lib).read_card(3)
        lib.snd_ctl_close.assert_called_once()
        lib.snd_ctl_elem_list_free_space.assert_called_once()

    def test_unreadable_control_is_not_read(self):
        lib = self.library()
        lib.snd_ctl_elem_info_is_readable.return_value = 0
        row, = AlsaReader(lib).read_card(3)
        self.assertEqual(row.values, ())
        lib.snd_ctl_elem_read.assert_not_called()

    def test_open_failure_and_invalid_card(self):
        lib = self.library()
        reader = AlsaReader(lib)
        for card in (-1, '0', True):
            with self.assertRaises(ValueError):
                reader.read_card(card)
        lib.snd_ctl_open.return_value = -13
        with self.assertRaises(OSError):
            reader.read_card(0)
        lib.snd_ctl_close.assert_not_called()

    def test_supported_types(self):
        for kind, getter, expected in [(1, 'boolean', (0, 1)), (3, 'enumerated', (0, 1)),
                (4, 'byte', (0, 1)), (6, 'integer64', (0, 1))]:
            with self.subTest(kind=kind):
                lib = self.library()
                lib.snd_ctl_elem_info_get_type.return_value = kind
                getattr(lib, f'snd_ctl_elem_value_get_{getter}').side_effect = [0, 1]
                lib.snd_ctl_elem_info_get_items.return_value = 2
                lib.snd_ctl_elem_info_get_item_name.side_effect = [b'Internal', b'Optical']
                row, = AlsaReader(lib).read_card(0)
                self.assertEqual(row.values, expected)
                if kind == 3:
                    self.assertEqual(row.detail, 'Internal, Optical')
        lib = self.library()
        lib.snd_ctl_elem_info_get_type.return_value = 5
        row, = AlsaReader(lib).read_card(0)
        self.assertEqual(row.values, ('00' * 176,))

    def test_changed_list_rejected_and_resources_freed(self):
        lib = self.library()
        lib.snd_ctl_elem_list_get_count.side_effect = [1, 2]
        with self.assertRaises(OSError):
            AlsaReader(lib).read_card(0)
        lib.snd_ctl_close.assert_called_once()
        lib.snd_ctl_elem_list_free_space.assert_called_once()


class PollingTests(unittest.TestCase):
    def test_queue_is_applied_in_main_thread_and_stops_after_close(self):
        import queue
        from evolinux.gui import Application
        app = Application.__new__(Application)
        app.closed = False
        app.hardware_queue = queue.Queue()
        app.hardware_queue.put(Snapshot())
        app.hardware_busy = True
        app.root = Mock()
        app.apply_snapshot = Mock()
        with patch('evolinux.gui.threading.Thread') as thread:
            app.poll_hardware()
            app.apply_snapshot.assert_called_once_with(Snapshot())
            thread.assert_not_called()
            app.root.after.assert_called_once()
            app.closed = True
            app.root.reset_mock()
            app.poll_hardware()
            app.root.after.assert_not_called()

    def test_worker_only_enqueues_results_and_errors(self):
        import queue
        from evolinux.gui import Application
        app = Application.__new__(Application)
        app.hardware_queue = queue.Queue()
        app.probe_function = Mock(return_value=Snapshot())
        app.read_hardware()
        self.assertEqual(app.hardware_queue.get_nowait(), Snapshot())
        app.probe_function.side_effect = OSError('erro de leitura')
        app.read_hardware()
        self.assertIsInstance(app.hardware_queue.get_nowait(), OSError)
