import copy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from evolinux.identification_capture import CHANNELS, load_capture, DEFAULT_WAV
from evolinux.output_identification import IdentificationPanel, Identification
from evolinux.outputs import PipeWireExecutor


def fixture():
    def obj(i, kind, props, params=None):
        return {'id': i, 'type': 'PipeWire:Interface:' + kind,
                'info': {'props': props, 'params': params or {}, 'state': 'suspended'}}
    return [obj(10, 'Device', {'device.vendor.id': '0x2708', 'device.product.id': '0x000a', 'alsa.card': 2}),
            obj(700, 'Node', {'device.id': 10, 'media.class': 'Audio/Sink',
                'node.name': 'alsa_output.usb-Audient_Audient_EVO16-00.pro-output-0',
                'audio.channels': 24, 'audio.position': ','.join(CHANNELS)},
                {'Props': [{'channelMap': CHANNELS, 'channelVolumes': [0.274617] + [0.0] * 23,
                            'mute': False, 'softMute': False}],
                 'Format': [], 'EnumFormat': [{'format': 'S24LE', 'rate': {'default': 48000}}]})] + [
            obj(800+i, 'Port', {'node.id': 700, 'port.id': i, 'port.direction': 'in',
                'audio.channel': c, 'port.name': 'playback_' + c}) for i, c in enumerate(CHANNELS)]


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'capture.json'

    def load(self, data=None):
        self.path.write_text(json.dumps(fixture() if data is None else data))
        return load_capture(self.path)

    def test_historical_discovery_does_not_assume_id_or_run_commands(self):
        with patch('subprocess.run', side_effect=AssertionError('No transport')):
            capture = self.load()
            self.assertEqual(capture.node['id'], 700)
            report = capture.report()
            self.assertIn('CAPTURA HISTÓRICA', report)
            self.assertIn('NÃO é conexão ao vivo', report)
            self.assertIn('0.274617', report)
            self.assertIn('Format: []', report)
            self.assertIn('Links do sink/monitores: 0', report)
            command = capture.preview()
            self.assertIn('--target=alsa_output.usb-Audient_Audient_EVO16-00.pro-output-0', command)
            self.assertIn('stream.dont-remix = true', command)
            self.assertIn('channelmix.disable = true', command)
            self.assertIn('CONDIÇÕES PENDENTES', command)
            for executor in (Identification(), PipeWireExecutor()):
                with self.assertRaises(PermissionError):
                    executor.execute(None, None, authorized=True)

    def test_reject_identity_ambiguity_and_bad_maps(self):
        cases = []
        data = fixture(); data[0]['info']['props']['device.vendor.id'] = '0xffff'; cases.append(data)
        data = fixture(); data.append(copy.deepcopy(data[1])); data[-1]['id'] = 701; cases.append(data)
        data = fixture(); data[1]['info']['params']['Props'][0]['channelMap'] = list(reversed(CHANNELS)); cases.append(data)
        data = fixture(); data[-1]['info']['props']['audio.channel'] = 'FL'; cases.append(data)
        data = fixture(); data[1]['info']['params']['Props'][0]['channelVolumes'] = [1]; cases.append(data)
        data = fixture(); data[1]['info']['params']['Props'][0]['mute'] = 'false'; cases.append(data)
        data = fixture(); data.append({'id': 900, 'type': 'PipeWire:Interface:Link',
            'info': {'input-node-id': 700, 'input-port-id': 999}}); cases.append(data)
        for data in cases:
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.load(data)

    def test_json_duplicate_policy(self):
        self.path.write_text(json.dumps(fixture()).replace('"state": "suspended"', '"state": "suspended", "state": "suspended"'))
        self.assertTrue(load_capture(self.path).warnings)
        self.path.write_text(self.path.read_text().replace('"state": "suspended", "state": "suspended"', '"state": "suspended", "state": "running"'))
        with self.assertRaises(ValueError):
            load_capture(self.path)

    def test_corrupt_wav_blocks_preview(self):
        capture = self.load()
        path = Path(self.temp.name) / 'tone.wav'
        raw = bytearray(DEFAULT_WAV.read_bytes()); raw[-1] ^= 1; path.write_bytes(raw)
        with self.assertRaisesRegex(ValueError, 'WAV diferente'):
            capture.preview(path)

    def test_import_callback_failure_clears_stale_report_without_touching_records(self):
        class Text:
            value = ''
            def configure(self, **kwargs): pass
            def delete(self, *args): self.value = ''
            def insert(self, index, value): self.value = value
        messages = []
        panel = SimpleNamespace(capture=object(), capture_text=Text(), status=SimpleNamespace(set=messages.append))
        self.load()
        with patch('tkinter.filedialog.askopenfilename', return_value=str(self.path)):
            IdentificationPanel.import_capture(panel)
            self.assertIsNotNone(panel.capture)
            self.assertIn('PRÉVIA SOMENTE', panel.capture_text.value)
            self.path.write_text('{}')
            IdentificationPanel.import_capture(panel)
        self.assertIsNone(panel.capture)
        self.assertIn('Importação recusada', panel.capture_text.value)
        self.assertNotIn('pw-play', panel.capture_text.value)
