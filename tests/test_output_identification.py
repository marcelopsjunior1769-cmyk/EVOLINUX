import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave
from evolinux.output_identification import (Identification, IdentificationPanel, write_tone,
                                           SAFETY, RETURN_SAFETY, CONTEXT)
from evolinux.outputs import OutputController, PipeWireExecutor


class IdentificationTests(unittest.TestCase):
    def context(self):
        return {k: 'SIMULADO: evidência sintética ' + k for k in CONTEXT}

    def record(self, model, **changes):
        args = dict(output=1, candidate='AUX0', source='simulado', result='presente',
                    context=self.context(), checks=SAFETY)
        args.update(changes)
        return model.record(**args)

    def test_initial_state_and_all_real_mappings_blocked(self):
        model = Identification()
        self.assertEqual(model.records, [])
        self.assertTrue(all(not m.confirmed and m.logical is None for m in OutputController().mappings))

    def test_every_safety_check_is_mandatory(self):
        for missing in SAFETY:
            with self.subTest(missing=missing), self.assertRaises(ValueError):
                self.record(Identification(), checks=tuple(c for c in SAFETY if c != missing))

    def test_return_requires_phantom_and_both_monitoring_paths_off(self):
        for missing in RETURN_SAFETY:
            with self.subTest(missing=missing), self.assertRaises(ValueError):
                self.record(Identification(), checks=SAFETY + tuple(c for c in RETURN_SAFETY if c != missing),
                            line_return=True)
        self.record(Identification(), checks=SAFETY + RETURN_SAFETY, line_return=True)

    def test_context_cannot_omit_measurement_isolation_or_repeat(self):
        for key in CONTEXT:
            context = self.context()
            context[key] = ' '
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.record(Identification(), context=context)

    def test_reject_invalid_channel_output_source_result(self):
        for change in ({'output': 0}, {'output': 9}, {'output': True}, {'candidate': 'AUX24'},
                       {'source': 'hardware automático'}, {'result': 'confirmado'}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.record(Identification(), **change)

    def test_every_association_requires_manual_confirmation(self):
        model = Identification()
        for i in range(1, 9):
            row = self.record(model, output=i, candidate=f'AUX{i+4}')
            self.assertFalse(row.confirmed)
            self.assertTrue(model.confirm(i-1).confirmed)
        self.assertTrue(all(not m.confirmed for m in OutputController().mappings))

    def test_absence_and_inconclusive_cannot_confirm(self):
        for result in ('absente', 'ausente', 'inconclusivo'):
            model = Identification()
            with self.assertRaises(ValueError):
                self.record(model, result=result)
                model.confirm(0)

    def test_export_preserves_simulated_provenance_and_manual_context(self):
        model = Identification()
        self.record(model)
        model.confirm(0)
        self.record(model, source='observação manual', candidate='AUX7')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'results.json'
            model.export(path)
            document = json.loads(path.read_text())
        self.assertFalse(document['real_control_enabled'])
        a, b = document['records']
        self.assertEqual(a['source'], 'simulado')
        self.assertTrue(a['confirmed'])
        self.assertEqual(b['candidate'], 'AUX7')
        self.assertFalse(b['confirmed'])
        self.assertEqual(b['context'], self.context())
        self.assertTrue(b['timestamp'])

    def test_wav_amplitude_frequency_envelope_and_all_other_channels_silent(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'tone.wav'
            with patch('subprocess.run', side_effect=AssertionError('Comando externo proibido')):
                metadata = write_tone(path)
            with wave.open(str(path), 'rb') as wav:
                self.assertEqual((wav.getnchannels(), wav.getsampwidth(), wav.getframerate(), wav.getnframes()),
                                 (24, 3, 48000, 48000))
                data = wav.readframes(48000)
            samples = []
            for frame in range(48000):
                offset = frame * 72
                samples.append(int.from_bytes(data[offset:offset+3], 'little', signed=True))
                self.assertEqual(data[offset+3:offset+72], bytes(69))
            self.assertGreater(max(samples), 8000)
            self.assertLessEqual(max(map(abs, samples)), (2**23 - 1) * 10**(-60/20))
            self.assertEqual(samples[0], 0)
            self.assertEqual(samples[-1], 0)
            self.assertLess(max(map(abs, samples[:48])), 1000)
            crossings = sum(samples[i] <= 0 < samples[i+1] for i in range(4800, 43199))
            self.assertEqual(crossings, 800)
            self.assertEqual(metadata['sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertEqual(json.loads(path.with_suffix('.wav.json').read_text())['candidate'], 'AUX0')
            with self.assertRaises(FileExistsError):
                write_tone(path)

    def test_existing_metadata_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'tone.wav'
            metadata_path = path.with_suffix('.wav.json')
            metadata_path.write_text('evidência anterior')
            with self.assertRaises(FileExistsError):
                write_tone(path)
            self.assertFalse(path.exists())
            self.assertEqual(metadata_path.read_text(), 'evidência anterior')

    def test_no_execution_even_after_confirmation_and_authorization(self):
        model = Identification()
        self.record(model)
        model.confirm(0)
        with patch('subprocess.run', side_effect=AssertionError('Comando externo proibido')):
            for executor in (model, PipeWireExecutor()):
                with self.assertRaises(PermissionError):
                    executor.execute(None, None, authorized=True)

    def test_gui_callbacks_without_display(self):
        from types import SimpleNamespace
        class Value:
            def __init__(self, value): self.value = value
            def get(self): return self.value
            def set(self, value): self.value = value
        panel = SimpleNamespace(model=Identification(), output=Value('1'), candidate=Value('AUX0'),
            source=Value('simulado'), result=Value('presente'),
            context={k: Value(v) for k, v in self.context().items()},
            checks={k: Value(True) for k in SAFETY}, line_return=Value(False), status=Value(''), refresh=lambda: None)
        IdentificationPanel.record(panel)
        self.assertEqual(len(panel.model.records), 1)
        panel.checks[SAFETY[0]].set(False)
        IdentificationPanel.record(panel)
        self.assertEqual(len(panel.model.records), 1)
        self.assertIn('incompletas', panel.status.get())
