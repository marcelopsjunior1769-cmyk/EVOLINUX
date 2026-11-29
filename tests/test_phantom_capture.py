import copy
import json
from pathlib import Path
import tempfile
import unittest

from evolinux.evo16_protocol import historical_reply, read_candidate
from evolinux.phantom_capture import load_capture, parse_capture, MAX_CAPTURE_BYTES

FIXTURE = Path(__file__).parent / 'fixtures/phantom-manual-20261109.json'


def sample_capture(observation=-1):
    """Synthetic envelope for tests; only the Phantom bytes come from the transcript."""
    observed = json.loads(FIXTURE.read_text())['observations'][observation]
    rows = []
    for number in range(1, 9):
        for control in ('phantom', 'link', 'instrument') if number <= 2 else ('phantom', 'link'):
            payload = bytes.fromhex(observed['phantom_hex'][number - 1]) if control == 'phantom' else b'\0' * 4
            row = historical_reply(control, number, payload, usb_id='2708:000a', actual_length=4)
            row.update(request=read_candidate(control, number), received_hex=payload.hex(), actual_length=4)
            rows.append(row)
    return dict(schema=1, transport='kernel-readonly-abi2',
                started='2026-11-09T22:37:48-03:00', finished='2026-11-09T22:37:49-03:00',
                identity=dict(idVendor='2708', idProduct='000a', bConfigurationValue='1', bcdDevice='0130'),
                reads=rows, errors=[])


class PhantomCaptureTests(unittest.TestCase):
    def test_reported_physical_change_preserves_neighbor_and_other_inputs(self):
        before, after = parse_capture(sample_capture(0)), parse_capture(sample_capture(2))
        self.assertEqual([before.get('phantom', i).value for i in range(1, 9)],
                         [False, False, True, True, False, False, False, False])
        self.assertEqual([after.get('phantom', i).value for i in range(1, 9)],
                         [False, False, True, False, False, False, False, False])
        self.assertEqual(after.get('phantom', 3).raw, '01000000')
        self.assertEqual(after.get('phantom', 4).label, 'Desligado')

    def test_raw_bytes_override_neither_saved_false_nor_saved_true_silently(self):
        data = sample_capture()
        for row in data['reads']:
            if row['control'] == 'phantom':
                row['value'] = not row['value']
        capture = parse_capture(data)
        self.assertTrue(all(capture.get('phantom', i).value is None for i in range(1, 9)))

    def test_timeout_and_short_zero_are_unknown_not_off(self):
        for change in [dict(error='timeout'), dict(actual_length=1, received_hex='00'),
                       dict(state='unknown', value=None), dict(actual_length=True),
                       dict(value=0), dict(received_hex='00000100')]:
            with self.subTest(change=change):
                data = sample_capture()
                data['reads'][0].update(change)
                row = parse_capture(data).get('phantom', 1)
                self.assertIsNone(row.value)
                self.assertEqual(row.label, 'Desconhecido')

    def test_address_swap_or_write_request_is_not_accepted(self):
        for change in [dict(value=3), dict(request_type=0x21), dict(index=0x3600), dict(input=4)]:
            with self.subTest(change=change):
                data = sample_capture()
                row = next(r for r in data['reads'] if r['control'] == 'phantom' and r['input'] == 3)
                row['request'].update(change)
                self.assertIsNone(parse_capture(data).get('phantom', 3).value)

    def test_missing_request_or_duplicate_row_remains_unknown(self):
        data = sample_capture()
        del data['reads'][0]['request']
        self.assertIsNone(parse_capture(data).get('phantom', 1).value)
        data = sample_capture()
        data['reads'].append(copy.deepcopy(data['reads'][0]))
        self.assertIsNone(parse_capture(data).get('phantom', 1).value)

    def test_missing_row_does_not_inherit_previous_snapshot(self):
        data = sample_capture()
        data['reads'] = [r for r in data['reads'] if not (r['input'] == 3 and r['control'] == 'phantom')]
        capture = parse_capture(data)
        self.assertIsNone(capture.get('phantom', 3).value)
        self.assertFalse(capture.get('phantom', 4).value)

    def test_general_errors_or_wrong_device_invalidate_all_states(self):
        for change in [dict(errors=['Identidade mudou']), dict(identity={}),
                       dict(identity=dict(idVendor='2708', idProduct='0004', bConfigurationValue='1'))]:
            with self.subTest(change=change):
                data = sample_capture()
                data.update(change)
                self.assertTrue(all(r.value is None for r in parse_capture(data).readings))

    def test_wrong_format_and_naive_or_reversed_times_rejected(self):
        for change in [dict(schema=True), dict(transport='pipewire'), dict(errors=None),
                       dict(reads=None), dict(started='2026-11-09T22:00:00'),
                       dict(finished='2020-01-01T00:00:00Z')]:
            with self.subTest(change=change):
                data = sample_capture()
                data.update(change)
                with self.assertRaises(ValueError):
                    parse_capture(data)

    def test_import_does_not_access_hardware(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'capture.json'
            path.write_text(json.dumps(sample_capture()))
            with patch('evolinux.evo16_readonly.read_controls', side_effect=AssertionError('USB forbidden')):
                self.assertTrue(load_capture(path).get('phantom', 3).value)

    def test_duplicate_json_keys_invalid_constants_and_oversize_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'bad.json'
            for content in ['{"schema":1,"schema":1}', '{"schema":NaN}', ' ' * (MAX_CAPTURE_BYTES + 1)]:
                with self.subTest(length=len(content)):
                    path.write_text(content)
                    with self.assertRaises(ValueError):
                        load_capture(path)


class PhantomCallbacksTests(unittest.TestCase):
    def panel(self):
        import queue
        from unittest.mock import Mock
        from evolinux.phantom_gui import PhantomPanel
        panel = PhantomPanel.__new__(PhantomPanel)
        panel.closed, panel.busy, panel.real = False, False, False
        panel.generation, panel.timer = 0, None
        panel.queue = queue.Queue()
        for name in ('refresh_button', 'origin', 'identity', 'details', 'frame'):
            setattr(panel, name, Mock())
        panel.details.get.return_value = 'Estado desconhecido'
        panel.apply_capture, panel.clear, panel.text = Mock(), Mock(), Mock()
        return panel

    def test_simulation_callback_cannot_probe(self):
        panel = self.panel()
        panel.probe = lambda: self.fail('USB em modo simulação')
        panel.refresh()
        self.assertFalse(panel.busy)
        panel.clear.assert_not_called()

    def test_late_query_does_not_replace_newer_import_without_display(self):
        panel = self.panel()
        panel.generation = 2
        panel.queue.put((1, parse_capture(sample_capture())))
        panel.poll()
        panel.apply_capture.assert_not_called()
        panel.clear.assert_not_called()
        self.assertFalse(panel.busy)

    def test_failed_query_clears_states_instead_of_reusing_previous_values(self):
        panel = self.panel()
        panel.queue.put((0, PermissionError('sem acesso')))
        panel.poll()
        panel.clear.assert_called_once_with('sem acesso')
        panel.apply_capture.assert_not_called()
        self.assertIn('estado desconhecido', panel.origin.set.call_args.args[0])


class PhantomGuiTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        from tkinter import ttk
        from evolinux.phantom_gui import PhantomPanel
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest('Display indisponível: ' + str(exc))
        self.root.withdraw()
        self.notebook = ttk.Notebook(self.root)
        self.panel = PhantomPanel(self.notebook, real=False)

    def tearDown(self):
        if hasattr(self, 'root'):
            self.panel.close()
            self.root.destroy()

    def test_import_labels_historical_clears_bad_file_and_keeps_writes_blocked(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'capture.json'
            path.write_text(json.dumps(sample_capture()))
            self.panel.load_path(path)
            self.assertIn('HISTÓRICO', self.panel.origin.get())
            self.assertEqual(self.panel.tree.item('3', 'values')[1], 'Ligado')
            self.assertEqual(self.panel.tree.item('4', 'values')[1], 'Desligado')
            path.write_text('{}')
            self.panel.load_path(path)
            self.assertTrue(all(self.panel.tree.item(str(i), 'values')[1] == 'Desconhecido' for i in range(1, 9)))
            self.assertIn('disabled', self.panel.write_button.state())

    def test_simulation_cannot_invoke_probe(self):
        self.panel.probe = lambda: self.fail('USB not allowed in simulation')
        self.panel.refresh()
        self.assertFalse(self.panel.busy)
        self.assertIn('disabled', self.panel.refresh_button.state())

    def test_late_query_never_overwrites_newer_import(self):
        capture = parse_capture(sample_capture())
        self.panel.apply_capture(capture, historical_path='test.json')
        self.panel.generation = 2
        self.panel.queue.put((1, ValueError('resultado atrasado')))
        self.panel.poll()
        self.assertIs(self.panel.capture, capture)
        self.assertIn('HISTÓRICO', self.panel.origin.get())

    def test_live_failure_replaces_previous_values_with_unknown(self):
        self.panel.apply_capture(parse_capture(sample_capture()))
        self.panel.queue.put((self.panel.generation, OSError('ponte indisponível')))
        self.panel.poll()
        self.assertIsNone(self.panel.capture)
        self.assertEqual(self.panel.tree.item('3', 'values')[1], 'Desconhecido')
        self.assertIn('disabled', self.panel.write_button.state())


if __name__ == '__main__':
    unittest.main()
