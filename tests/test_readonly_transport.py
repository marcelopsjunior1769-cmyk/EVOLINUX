import ctypes
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from evolinux.evo16_readonly import Request, IOCTL, read_controls, transfer


class ReadonlyTransportTests(unittest.TestCase):
    def run_read(self, exchange, identify=None):
        return read_controls(detect=lambda: [SimpleNamespace(path=Path('/fake'))],
                             identify=identify or (lambda p: {'fixed': True}),
                             exchange=exchange, node='/dev/null')

    def test_finite_plan_and_codecs(self):
        calls = []
        def exchange(fd, plan, observed):
            calls.append(plan)
            if plan['control'] == 'main_volume':
                return b'\x00\xf6', 2
            if plan['control'] == 'instrument':
                return b'\x02\x00\x00\x00', 4
            return b'\x01\x00\x00\x00', 4
        result = self.run_read(exchange)
        self.assertEqual(len(calls), 19)
        self.assertEqual(result['reads'][0]['value'], -10)
        self.assertTrue(result['reads'][1]['value'])
        instrument = [r for r in result['reads'] if r['control'] == 'instrument']
        self.assertEqual([r['input'] for r in instrument], [1, 2])
        self.assertTrue(instrument[0]['value']['enabled'])
        self.assertTrue(all(p['timeout_ms'] == 1000 and p['request_type'] == 0xa1 for p in calls))
        self.assertEqual(result['physical_output_mapping'], 'unknown')

    def test_bridge_snapshot_import_preserves_main_candidate(self):
        from evolinux.phantom_capture import parse_capture

        identity = dict(idVendor='2708', idProduct='000a',
                        bConfigurationValue='1', bcdDevice='0130')
        data = self.run_read(lambda fd, plan, observed: (b'\x00\x80', 2),
                             identify=lambda path: identity)
        main = parse_capture(data).main
        self.assertEqual((main.value, main.raw, main.error), (-128, '0080', ''))
        data['reads'][0]['request']['request_type'] = 0x21
        self.assertIsNone(parse_capture(data).main.value)
        data['reads'][0]['request']['request_type'] = 0xa1
        data['reads'].append(data['reads'][0])
        self.assertIsNone(parse_capture(data).main.value)
        data['reads'].pop()
        identity['bcdDevice'] = '0100'
        self.assertIsNone(parse_capture(data).main.value)

    def test_main_correlation_requires_matching_usb_profile_and_valid_reading(self):
        from evolinux.phantom_capture import parse_capture

        report = Path(__file__).resolve().parents[1] / 'validacao-main-20261121-190152.json'
        identity = json.loads(report.read_text())['identity']
        data = self.run_read(lambda fd, plan, observed: (bytes.fromhex('cdcc'), 2),
                             identify=lambda path: identity)
        main = parse_capture(data).main
        self.assertTrue(main.panel_correlated)
        self.assertIn('-51.19921875 dB', main.label)
        self.assertTrue(data['reads'][0]['panel_correlated'])
        self.assertFalse(data['hardware_writes_enabled'])
        identity['descriptors_hex'] = '00'
        self.assertFalse(parse_capture(data).main.panel_correlated)
        data['reads'][0]['actual_length'] = 1
        self.assertIsNone(parse_capture(data).main.value)

    def test_main_validation_report_rechecks_wire_values(self):
        from evolinux.phantom_capture import format_main_capture

        report = Path(__file__).resolve().parents[1] / 'validacao-main-20261121-190152.json'
        data = json.loads(report.read_text())
        summary = format_main_capture(data)
        self.assertIn('Ensaio histórico', summary)
        self.assertIn('painel 30 • -51.19921875 dB • bytes cdcc', summary)
        self.assertIn('painel 10 • -96 dB • bytes 00a0', summary)
        data['positions'][3]['readings'][0]['value'] = 0.0
        with self.assertRaises(ValueError):
            format_main_capture(data)

    def test_short_reply_preserves_bytes(self):
        result = self.run_read(lambda *a: (b'\x00', 1))
        self.assertTrue(all(r['state'] == 'unknown' and r['value'] is None for r in result['reads']))
        self.assertEqual(result['reads'][0]['received_hex'], '00')

    def test_timeout_never_off(self):
        def fail(*a):
            raise TimeoutError('timeout')
        result = self.run_read(fail)
        self.assertTrue(all(r['state'] == 'unknown' and r['value'] is None for r in result['reads']))

    def test_identity_change_invalidates_even_decoded_rows(self):
        count = 0
        def identify(path):
            nonlocal count
            count += 1
            return {'generation': 0 if count < 40 else 1}
        result = self.run_read(lambda fd, p, o: (b'\0' * p['length'], p['length']), identify)
        self.assertTrue(all(r['state'] == 'unknown' for r in result['reads']))
        self.assertTrue(result['errors'])

    def test_missing_module_all_unknown(self):
        with patch('evolinux.evo16_readonly.os.open', side_effect=FileNotFoundError('bridge ausente')):
            result = self.run_read(lambda *a: self.fail('USB must not be called'))
        self.assertEqual(len(result['reads']), 19)
        self.assertTrue(all(r['value'] is None for r in result['reads']))

    def test_ioctl_layout_and_actual_length(self):
        self.assertEqual(ctypes.sizeof(Request), 4124)
        self.assertEqual(Request.data.offset, 28)
        self.assertEqual(IOCTL, 0xd01ce602)
        def ioctl(fd, command, req, mutate):
            self.assertEqual(req.timeout, 1000)
            self.assertEqual(req.unit, 54)
            self.assertEqual(req.bcd, 0x130)
            req.actual = 1
            req.data[0] = 0xab
        from evolinux.evo16_protocol import read_candidate
        with patch('evolinux.evo16_readonly.fcntl.ioctl', side_effect=ioctl):
            self.assertEqual(transfer(1, read_candidate('main_volume'),
                                     dict(busnum='1', devnum='3', bcdDevice='0130')), (b'\xab', 1))


if __name__ == '__main__':
    unittest.main()
