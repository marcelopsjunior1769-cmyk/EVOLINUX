import copy
import json
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from evolinux.diagnostics_gui import DiagnosticsPanel, EXAMPLES
from evolinux.identification_capture import CHANNELS, DEFAULT_WAV, load_capture
from evolinux.mixer_diagnostics import load_mixer_diagnostic
from evolinux.route_capture import load_route_capture
from evolinux.output_identification import Identification
from evolinux.outputs import OutputController, PipeWireExecutor
from test_identification_capture import fixture


def stream_events():
    name = 'alsa_output.usb-Audient_Audient_EVO16-00.pro-output-0'
    player = {'id': 500, 'type': 'PipeWire:Interface:Node', 'info': {'props': {
        'application.name': 'pw-play', 'node.name': 'pw-play', 'object.serial': 501,
        'media.class': 'Stream/Output/Audio', 'media.filename': '/test/aux0-candidato-m60.wav',
        'target.object': name}, 'params': {}}}
    ports = [{'id': 1000+i, 'type': 'PipeWire:Interface:Port', 'info': {'props': {
        'node.id': 500, 'port.direction': 'out', 'port.id': i, 'port.name': 'output_'+c, 'audio.channel': c}}}
        for i, c in enumerate(CHANNELS)]
    links = [{'id': 2000+i, 'type': 'PipeWire:Interface:Link', 'info': {
        'output-node-id': 500, 'output-port-id': 1000+i, 'input-node-id': 700,
        'input-port-id': 800+i, 'state': 'negotiating'}} for i in range(24)]
    active = [{'id': 2000+i, 'info': {'state': 'active'}} for i in range(24)]
    removed = [{'id': o['id'], 'info': None} for o in links+ports+[player]]
    return [fixture(), [player]+ports+links, active, removed]


class MixerDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        for name in ('evo-alsa-controles.txt', 'evo-usbmixer.txt', 'evo-usb-descritores.txt'):
            shutil.copy2(EXAMPLES / name, self.folder / name)

    def change(self, file, old, new):
        p = self.folder / file
        text = p.read_text()
        self.assertIn(old, text)
        p.write_text(text.replace(old, new, 1))

    def test_real_files_cross_reference_units_clock_and_scale_without_hardware(self):
        with patch('subprocess.run', side_effect=AssertionError('offline')), \
             patch('subprocess.Popen', side_effect=AssertionError('offline')), \
             patch('ctypes.CDLL', side_effect=AssertionError('offline')):
            diag = load_mixer_diagnostic(self.folder)
        self.assertEqual(len(diag.rows), 48)
        self.assertEqual((diag.rows[0].unit, diag.rows[0].channels), (60, 6))
        self.assertEqual((diag.rows[24].unit, diag.rows[24].channels), (61, 4))
        self.assertTrue(all(r.at_minimum for r in diag.rows))
        self.assertTrue(all(r.minimum_db == -127 and r.maximum_db == 0 for r in diag.rows))
        self.assertTrue(diag.clock_valid)
        self.assertEqual(diag.clock_source, 'Audient Internal Clock')
        self.assertEqual(len(diag.warnings), 3)
        self.assertIn('captura parcial', diag.report())
        self.assertIn('não é contador', diag.report())
        exported = diag.to_dict()
        self.assertFalse(exported['physical_mapping_confirmed'])
        self.assertFalse(exported['real_control_enabled'])
        self.assertFalse(exported['live_connection_checked'])
        self.assertTrue(all(len(f['sha256']) == 64 for f in exported['files']))

    def test_nonminimum_values_are_not_reported_as_minimum(self):
        self.change('evo-alsa-controles.txt', 'values=0,0,0,0,0,0', 'values=127,0,0,0,0,0')
        diag = load_mixer_diagnostic(self.folder)
        self.assertFalse(diag.rows[0].at_minimum)
        self.assertIn('47/48', diag.report())

    def test_wrong_usb_identity_cannot_be_imported(self):
        self.change('evo-usbmixer.txt', '0x2708000a', '0x27080007')
        with self.assertRaisesRegex(ValueError, 'identifica'):
            load_mixer_diagnostic(self.folder)

    def test_descriptors_must_match_device_and_both_mixers(self):
        for old, new in [('ID 2708:000a', 'ID 2708:0007'),
                         ('bUnitID                60', 'bUnitID                63'),
                         ('bNrChannels            34', 'bNrChannels            33')]:
            with self.subTest(old=old):
                shutil.copy2(EXAMPLES / 'evo-usb-descritores.txt', self.folder / 'evo-usb-descritores.txt')
                self.change('evo-usb-descritores.txt', old, new)
                with self.assertRaises(ValueError):
                    load_mixer_diagnostic(self.folder)

    def test_bad_scale_mask_and_missing_controls_refused(self):
        original = (self.folder / 'evo-usbmixer.txt').read_text()
        for old, new in [('dBmin=-12700', 'dBmin=-10000'), ('cmask=0x3f', 'cmask=0x1f'),
                         ('index=23', 'index=24'), ('control=24', 'control=23')]:
            with self.subTest(old=old):
                (self.folder / 'evo-usbmixer.txt').write_text(original)
                self.change('evo-usbmixer.txt', old, new)
                with self.assertRaises(ValueError):
                    load_mixer_diagnostic(self.folder)

    def test_invalid_values_and_clock_options_refused(self):
        original = (self.folder / 'evo-alsa-controles.txt').read_text()
        for old, new in [('values=0,0,0,0,0,0', 'values=128,0,0,0,0,0'),
                         ('values=0,0,0,0,0,0', 'values=0,0'),
                         ("Item #0 'Audient Internal Clock'", "Item #0 'Audient Optical1 Clock'")]:
            with self.subTest(old=old):
                (self.folder / 'evo-alsa-controles.txt').write_text(original)
                self.change('evo-alsa-controles.txt', old, new)
                with self.assertRaises(ValueError):
                    load_mixer_diagnostic(self.folder)

    def test_driver_error_policy_is_warning_not_error_counter(self):
        self.change('evo-usbmixer.txt', 'ctlerr=0', 'ctlerr=1')
        diag = load_mixer_diagnostic(self.folder)
        self.assertTrue(any('ignorar erros' in warning for warning in diag.warnings))


class RouteDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'events.txt'

    def load(self, events=None):
        self.path.write_text('\n'.join(json.dumps(batch) for batch in (events if events is not None else stream_events())))
        return load_route_capture(self.path)

    def test_real_event_stream_has_24_links_and_competing_ardour_routes(self):
        with patch('subprocess.run', side_effect=AssertionError('offline')), \
             patch('subprocess.Popen', side_effect=AssertionError('offline')):
            route = load_route_capture(EXAMPLES / 'conexoes.txt', EXAMPLES / 'reproducao.txt')
        self.assertTrue(route.confirmed)
        self.assertEqual((route.block, route.block_count), (6, 57))
        self.assertEqual(route.player['id'], 209)
        self.assertEqual(len(route.concurrent_links), 3)
        self.assertIn('stream drained', route.player_log_status)
        self.assertIn('alsa_output.pci-0000_00_1b.0.analog-stereo', route.report())
        self.assertIn('NÃO CONFIRMADO', route.report())
        self.assertFalse(route.to_dict()['physical_mapping_confirmed'])

    def test_partial_updates_removal_and_changed_ids_are_reconstructed(self):
        route = self.load()
        self.assertTrue(route.confirmed)
        self.assertEqual(route.player['id'], 500)
        self.assertEqual(route.capture.node['id'], 700)
        self.assertEqual(route.block, 3)
        self.assertEqual(len(route.rows), 24)
        self.assertTrue(all(row['matching_active'] for row in route.rows))

    def test_pending_or_missing_link_does_not_confirm_route(self):
        for mode in ('pending', 'missing'):
            events = stream_events()
            if mode == 'pending':
                events[2][0]['info']['state'] = 'paused'
            else:
                events[1] = [o for o in events[1] if o['id'] != 2000]
                events[2] = [o for o in events[2] if o['id'] != 2000]
            route = self.load(events)
            self.assertFalse(route.confirmed)
            self.assertFalse(route.rows[0]['matching_active'])

    def test_mismatched_channel_or_extra_link_blocks_confirmation(self):
        events = stream_events()
        next(o for o in events[1] if o['id'] == 2000)['info']['input-port-id'] = 801
        route = self.load(events)
        self.assertFalse(route.confirmed)
        self.assertTrue(route.conflicts)
        events = stream_events()
        extra = copy.deepcopy(events[1][-24])
        extra['id'] = 3000
        extra['info']['state'] = 'active'
        events[1].append(extra)
        self.assertFalse(self.load(events).confirmed)

    def test_later_bad_route_cannot_be_hidden_by_earlier_good_state(self):
        events = stream_events()
        events.insert(3, [{'id': 2000, 'info': {'input-port-id': 801}}])
        route = self.load(events)
        self.assertEqual(sum(r['matching_active'] for r in route.rows), 24)
        self.assertFalse(route.confirmed)

    def test_identity_loss_during_test_blocks_confirmation(self):
        events = stream_events()
        events.insert(3, [{'id': 10, 'info': {'props': {'device.vendor.id': '0xffff'}}}])
        self.assertFalse(self.load(events).confirmed)

    def test_id_reuse_or_two_players_is_ambiguous(self):
        events = stream_events()
        repeat = copy.deepcopy(events[1])
        repeat[0]['info']['props']['object.serial'] = 777
        events += [repeat, events[2]]
        with self.assertRaisesRegex(ValueError, 'Mais de um'):
            self.load(events)

    def test_malformed_and_conflicting_json_is_refused(self):
        for content in ('{}', '[] trailing text', '[[1]]', '[{"id": true}]',
                        '[{"id": 1, "id": 2}]', '[{"id": 1,"info":{"props": []}}]',
                        '[{"id": []}]'):
            with self.subTest(content=content):
                self.path.write_text(content)
                with self.assertRaises(ValueError):
                    load_route_capture(self.path)

    def test_log_from_another_player_is_not_claimed_as_confirmed(self):
        self.load()
        log = self.path.with_name('reproducao.txt')
        log.write_text((EXAMPLES / 'reproducao.txt').read_text())
        route = load_route_capture(self.path, log)
        self.assertTrue(route.confirmed)  # Links independem da correlação do log.
        self.assertIn('Não correlacionado', route.player_log_status)

    def test_snapshot_importer_directs_events_to_correct_tab(self):
        self.load()
        with self.assertRaisesRegex(ValueError, 'Registro de eventos'):
            load_capture(self.path)

    def test_no_mapping_or_executor_is_unlocked_by_import(self):
        self.load()
        self.assertTrue(all(not m.confirmed and m.logical is None for m in OutputController().mappings))
        for executor in (Identification(), PipeWireExecutor()):
            with self.assertRaises(PermissionError):
                executor.execute(None, None, authorized=True)

    def test_preview_preserves_validated_wav_and_targets_explicit_sink(self):
        capture = load_capture(EXAMPLES / 'pipewire-20261108-185714.json')
        preview = capture.preview(DEFAULT_WAV)
        self.assertIn('node.dont-fallback = true', preview)
        self.assertIn('node.dont-reconnect = true', preview)
        self.assertIn('timeout --signal=INT --kill-after=1s 5s', preview)
        self.assertIn('PRÉVIA SOMENTE', preview)


class DiagnosticCallbacksTests(unittest.TestCase):
    def test_failed_import_clears_only_corresponding_evidence_and_export_flags(self):
        panel = SimpleNamespace(mixer=object(), route=object(), mixer_error='', route_error='', render=lambda: None)
        original_route = panel.route
        DiagnosticsPanel.load_mixer(panel, '/definitely-missing-evo-capture')
        self.assertIsNone(panel.mixer)
        self.assertIs(panel.route, original_route)
        self.assertIn('recusada', panel.mixer_error)
        DiagnosticsPanel.load_route(panel, '/definitely-missing-evo-capture.txt')
        self.assertIsNone(panel.route)
        doc = DiagnosticsPanel.document(panel)
        self.assertFalse(doc['real_control_enabled'])
        self.assertFalse(doc['physical_mapping_confirmed'])
        self.assertEqual(len(doc['errors']), 2)

    def test_successful_import_then_failure_does_not_export_stale_state(self):
        panel = SimpleNamespace(mixer=None, route=None, mixer_error='', route_error='', render=lambda: None)
        DiagnosticsPanel.load_mixer(panel, EXAMPLES)
        DiagnosticsPanel.load_route(panel, EXAMPLES / 'conexoes.txt')
        self.assertTrue(DiagnosticsPanel.document(panel)['route']['logical_links_confirmed'])
        DiagnosticsPanel.load_route(panel, EXAMPLES / 'README-missing.txt')
        doc = DiagnosticsPanel.document(panel)
        self.assertIsNone(doc['route'])
        self.assertIsNotNone(doc['mixer'])
