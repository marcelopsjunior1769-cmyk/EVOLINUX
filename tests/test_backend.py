from dataclasses import asdict
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evolinux.backend import collect, compare_amixer, main
from evolinux.hardware import Device, Snapshot
from evolinux.pipewire import Snapshot as PWSnapshot
from evolinux.evo16_protocol import phantom_candidate, decode_phantom_reply

ROOT = Path(__file__).resolve().parents[1]
TEXT = (ROOT / 'comparacao-volume-OV1oP1/antes.txt').read_text()


class BackendTests(unittest.TestCase):
    def test_supplied_comparison_does_not_assert_physical_change(self):
        result = compare_amixer(TEXT, (ROOT / 'comparacao-volume-OV1oP1/depois.txt').read_text())
        self.assertTrue(result['identical_observed_controls'])
        self.assertFalse(result['physical_change_confirmed'])

    def test_index_and_single_matrix_position_are_preserved(self):
        changed = TEXT.replace(': values=0,0,0,0,0,0', ': values=0,0,1,0,0,0', 1)
        row, = compare_amixer(TEXT, changed)['changes']
        self.assertEqual((row['index'], row['status']), (0, 'values_changed'))
        self.assertEqual(row['before']['values'], (0,) * 6)
        self.assertEqual(row['after']['values'], (0, 0, 1, 0, 0, 0))

    def test_numid_is_not_persistent_identity(self):
        changed = TEXT.replace('numid=3,', 'numid=900,')
        self.assertTrue(compare_amixer(TEXT, changed)['identical_observed_controls'])

    def test_removed_and_metadata_are_not_level_changes(self):
        changed = TEXT.replace('min=0,max=127', 'min=0,max=128', 1)
        self.assertEqual(compare_amixer(TEXT, changed)['changes'][0]['status'], 'metadata_changed')
        with self.assertRaises(ValueError):
            compare_amixer(TEXT, TEXT + TEXT)

    def test_collection_retains_access_errors_and_no_fake_values(self):
        with patch('evolinux.backend.hardware.detect_devices', return_value=()), \
             patch('evolinux.backend.hardware.probe', return_value=Snapshot(errors=('no device',))), \
             patch('evolinux.backend.pipewire.probe', return_value=PWSnapshot(errors=('no session',))):
            result = collect()
        self.assertEqual(result['alsa']['controls'], ())
        self.assertEqual(result['pipewire']['errors'], ('no session',))
        self.assertFalse(result['hardware_writes_enabled'])
        self.assertTrue(result['historical'])

    def test_disconnect_discards_proc_files(self):
        with tempfile.TemporaryDirectory() as directory:
            device = Device(Path(directory), ())
            for key in ('idVendor', 'idProduct', 'bcdDevice', 'bConfigurationValue', 'busnum', 'devnum'):
                (device.path / key).write_text('1')
            with patch('evolinux.backend.hardware.detect_devices', side_effect=[(device,), ()]), \
                 patch('evolinux.backend.hardware.probe', return_value=Snapshot()), \
                 patch('evolinux.backend.pipewire.probe', return_value=PWSnapshot()):
                result = collect()
            self.assertEqual(result['devices'], [])
            self.assertTrue(any('descartados' in error for error in result['errors']))

    def test_cli_refuses_to_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'evidence.json'
            output.write_text('original')
            with self.assertRaises(SystemExit) as exc:
                main(['compare', str(ROOT / 'comparacao-volume-OV1oP1/antes.txt'),
                      str(ROOT / 'comparacao-volume-OV1oP1/depois.txt'), '--output', str(output)])
            self.assertEqual(exc.exception.code, 1)
            self.assertEqual(output.read_text(), 'original')


class PhantomCodecTests(unittest.TestCase):
    def test_all_eight_inputs_have_distinct_candidate_addresses(self):
        for channel in range(1, 9):
            for enabled in (False, True):
                candidate = phantom_candidate(channel, enabled)
                self.assertEqual((candidate.request_type, candidate.request, candidate.index,
                                  candidate.value), (0x21, 1, 0x3a00, channel - 1))
                self.assertEqual(decode_phantom_reply(candidate.payload), enabled)
                self.assertFalse(candidate.to_dict()['executable'])
                self.assertFalse(candidate.to_dict()['locally_verified'])

    def test_no_adat_or_implicit_boolean(self):
        for channel in (0, 9, 24, True, '1', 1.0):
            with self.assertRaises(ValueError):
                phantom_candidate(channel, True)
        for state in (0, 1, None, 'on'):
            with self.assertRaises(ValueError):
                phantom_candidate(1, state)

    def test_unknown_reply_never_appears_as_off(self):
        for payload in (b'', b'\0', b'\x02\0\0\0', b'\0\1\0\0', [0]*4):
            with self.assertRaises(ValueError):
                decode_phantom_reply(payload)

class DescriptorTests(unittest.TestCase):
    def test_active_uac2_only_and_no_semantic_inference(self):
        from evolinux.backend import extension_inventory
        extension = bytes.fromhex('1024093a000001011800000000ff0000')
        interface = bytes((9, 4, 0, 0, 0, 1, 1, 32, 0))
        config = lambda value: bytes((9, 2, 34, 0, 1, value, 0, 128, 50))
        raw = config(1) + interface + extension + config(2) + interface + extension
        row, = extension_inventory(raw, 1)
        self.assertEqual((row['configuration'], row['unit'], row['channels'], row['sources']),
                         (1, 58, 24, [1]))
        self.assertFalse(row['control_semantics_verified'])
        self.assertEqual(extension_inventory(raw, 3), [])
        for invalid in (b'\0\x24', extension[:-1], config(1) + interface + b'\x03\x24\x09'):
            with self.assertRaises(ValueError):
                extension_inventory(invalid, 1)
