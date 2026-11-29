import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evolinux.backend import main
from evolinux.evidence import inspect_capture, read_proposal
from evolinux.evo16_protocol import read_candidate, historical_reply, decode_main_volume_reply

ROOT = Path(__file__).resolve().parents[1]


class PublicEvidenceTests(unittest.TestCase):
    def test_finite_read_proposal_does_not_enable_transport(self):
        proposal = read_proposal()
        self.assertFalse(proposal['executable'])
        self.assertEqual(len(proposal['reads']), 19)
        for plan in proposal['reads']:
            self.assertEqual((plan['request_type'], plan['request'], plan['timeout_ms']), (0xa1, 1, 1000))
            self.assertFalse(plan['locally_verified'])
        for number in range(1, 9):
            self.assertEqual(read_candidate('phantom', number)['value'], number - 1)
            self.assertEqual(read_candidate('link', number)['value'], 0x300 + number - 1)
        self.assertEqual(read_candidate('main_volume')['value'], 0x1200)

    def test_no_adat_cue_model_or_implicit_channel(self):
        for control, channel in [('cue', None), ('phantom', 9), ('instrument', 3),
                                 ('main_volume', 1), ('phantom', True), ('link', 1.0)]:
            with self.subTest(control=control, channel=channel), self.assertRaises(ValueError):
                read_candidate(control, channel)

    def test_reported_knob_bytes_and_signed_extremes(self):
        for payload, expected in [(b'\xae\xc7', -56.3203125), (b'\x00\xa0', -96),
                                  (b'\x00\x80', -128), (b'\0\0', 0), (b'\xff\x7f', 127.99609375)]:
            self.assertEqual(decode_main_volume_reply(payload), expected)
        for payload in (b'', b'\0', b'\0\0\0', [0, 0]):
            with self.assertRaises(ValueError):
                decode_main_volume_reply(payload)

    def test_transport_errors_never_become_off_or_zero(self):
        for error in ('timeout', 'stall', 'disconnect', 'access_denied'):
            result = historical_reply('phantom', 1, b'\0'*4, usb_id='2708:000a', actual_length=4, error=error)
            self.assertEqual((result['state'], result['value']), ('unknown', None))
        for payload, length, usb in [(b'\0', 1, '2708:000a'), (b'\0'*4, 0, '2708:000a'),
                                     (b'\0'*4, 4, '2708:0007'), (b'\x02\0\0\0', 4, '2708:000a')]:
            self.assertIsNone(historical_reply('phantom', 1, payload, usb_id=usb, actual_length=length)['value'])

    def test_decoded_flags_preserve_raw_without_claiming_current_state(self):
        result = historical_reply('instrument', 1, b'\x07\x01\0\0', usb_id='2708:000a', actual_length=4)
        self.assertEqual(result['value'], dict(enabled=True, raw_flags='07010000'))
        self.assertTrue(result['historical'])
        self.assertFalse(result['locally_verified'])

    def test_actual_terminal_capture_separates_host_from_physical(self):
        capture = json.loads((ROOT / 'coleta-terminal-20261109-004844.json').read_text())
        before = copy.deepcopy(capture)
        result = inspect_capture(capture)
        node, = result['playback_nodes']
        self.assertEqual(node['channels'], 24)
        self.assertEqual({p['channel'] for p in node['playback_ports']}, {f'AUX{i}' for i in range(24)})
        self.assertFalse(node['physical_jacks_verified'])
        self.assertEqual(result['phantom_state'], 'unknown')
        self.assertEqual(len(result['alsa_matrix_controls']), 48)
        self.assertEqual([len(c['values']) for c in result['alsa_matrix_controls']], [6]*24 + [4]*24)
        self.assertEqual(result['errors'], dict(collection=[], alsa=[], pipewire=[]))
        self.assertEqual(capture, before)
        # IDs pertencem à captura: nada é fixado em 118/50/card1.
        capture['devices'][0]['cards'] = [9]
        for device in capture['pipewire']['devices']:
            device['id'] = 900
            device['info']['props']['api.alsa.card'] = 9
        for n in capture['pipewire']['nodes']:
            n['info']['props'].update({'device.id': 900, 'api.alsa.pcm.card': 9})
        self.assertEqual(len(inspect_capture(capture)['playback_nodes']), 1)
        capture['devices'][0]['attributes']['idProduct'] = '0007'
        self.assertEqual(inspect_capture(capture)['playback_nodes'], [])

    def test_independent_errors_are_retained(self):
        capture = dict(schema=1, usb_id='2708:000a', errors=['sysfs'],
                       alsa={'errors': ['denied']}, pipewire={'errors': ['session']})
        self.assertEqual(inspect_capture(capture)['errors'],
                         dict(collection=['sysfs'], alsa=['denied'], pipewire=['session']))

    def test_offline_cli_never_calls_collect_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as directory, patch('evolinux.backend.collect', side_effect=AssertionError):
            output = Path(directory) / 'proposal.json'
            main(['read-proposal', '--output', str(output)])
            original = output.read_bytes()
            with self.assertRaises(SystemExit):
                main(['read-proposal', '--output', str(output)])
            self.assertEqual(output.read_bytes(), original)
