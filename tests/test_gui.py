import tempfile
from pathlib import Path
import tkinter as tk
import unittest
from unittest.mock import patch
from evolinux.gui import Application


class GuiTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f'Display indisponível: {exc}')
        self.root.withdraw()
        self.app = Application(self.root)
        self.root.update()

    def tearDown(self):
        if hasattr(self, 'app'):
            self.app.close()

    def test_identification_defaults_and_real_controls_blocked(self):
        panel = self.app.identification_panel
        self.assertEqual(panel.output.get(), '1')
        self.assertEqual(panel.candidate.get(), 'AUX0')
        self.assertEqual(panel.source.get(), 'simulado')
        self.assertFalse(any(var.get() for var in panel.checks.values()))
        self.assertIn('disabled', panel.real_button.state())
        panel.record()
        self.assertFalse(panel.model.records)
        self.assertIn('incompletas', panel.status.get())

    def test_diagnostics_examples_are_historical_and_preserve_manual_records(self):
        parent = self.app.identification_panel
        panel = parent.diagnostics_panel
        self.assertFalse(panel.mixer_tree.get_children())
        self.assertFalse(panel.route_tree.get_children())
        panel.load_examples()
        self.root.update()
        self.assertEqual(len(panel.mixer_tree.get_children()), 48)
        self.assertEqual(len(panel.route_tree.get_children()), 24)
        self.assertIn('24 ligações verificadas', panel.summary.get())
        self.assertIn('−127 dB', panel.pending_text.get('1.0', 'end'))
        self.assertIn('captura parcial', panel.mixer_text.get('1.0', 'end'))
        self.assertIn('Master do Ardour', panel.route_text.get('1.0', 'end'))
        self.assertFalse(parent.model.records)
        self.assertFalse(any(var.get() for var in parent.checks.values()))
        self.assertIn('disabled', parent.real_button.state())
        self.assertTrue(all(not m.confirmed for m in self.app.outputs_panel.model.mappings))

    def test_diagnostics_failed_import_clears_table_and_exports_unconfirmed_state(self):
        import json
        panel = self.app.identification_panel.diagnostics_panel
        panel.load_examples()
        panel.load_mixer('/missing-capture-folder')
        self.assertFalse(panel.mixer_tree.get_children())
        self.assertEqual(len(panel.route_tree.get_children()), 24)
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / 'diagnostic.json'
            with patch('evolinux.diagnostics_gui.filedialog.asksaveasfilename', return_value=str(destination)):
                panel.export()
            data = json.loads(destination.read_text())
            self.assertIsNone(data['mixer'])
            self.assertTrue(data['route']['logical_links_confirmed'])
            self.assertFalse(data['real_control_enabled'])
            self.assertFalse(data['physical_mapping_confirmed'])

    def test_diagnostics_table_and_details_remain_visible_in_small_window(self):
        parent = self.app.identification_panel
        panel = parent.diagnostics_panel
        self.root.deiconify()
        self.root.geometry('880x600')
        parent.frame.master.select(parent.frame)
        panel.frame.master.select(panel.frame)
        panel.load_examples()
        for tab, tree, details in [(0, panel.mixer_tree, panel.mixer_text),
                                   (1, panel.route_tree, panel.route_text)]:
            panel.tabs.select(tab)
            self.root.update()
            self.assertGreater(tree.winfo_height(), 40)
            self.assertGreater(details.winfo_height(), 40)
            self.assertTrue(details.winfo_viewable())

    def test_windows_reference_is_readonly_and_lists_five_buses(self):
        panel = self.app.phase2_panel
        self.assertEqual(tuple(panel.mix_tables), ('Main', 'Cue A', 'Cue B', 'Cue C', 'Cue D'))
        self.assertTrue(all(len(tree.get_children()) == 68 for tree in panel.mix_tables.values()))
        self.assertEqual(len(panel.output_table.get_children()), 14)
        self.assertEqual(len(panel.route_table.get_children()), 96)
        routes = [panel.route_table.item(row, 'values') for row in panel.route_table.get_children()]
        self.assertTrue(any(row[3] == '1 / 2' for row in routes))
        panel.load_path('/missing-abi2-capture.json')
        self.assertIn('indisponível', panel.capture_text.get())

    def test_physical_mapping_inventory(self):
        tree = self.app.mapping_panel.tree
        self.assertEqual(len(tree.get_children()), 36)
        self.assertEqual(tree.item(tree.get_children()[0], 'values')[0], 'AUX0')
        self.assertEqual(tree.item(tree.get_children()[32], 'values')[0], 'Fone 1')

    def test_volume_simulation_widgets_and_disabled_real_apply(self):
        from evolinux.pipewire import Snapshot
        from test_volume import snapshot
        self.assertEqual(len(self.app.volume_vars), 14)
        self.assertIn('disabled', self.app.volume_apply_button.state())
        self.app.change_volume('Par lógico 01', '-12')
        self.assertEqual(self.app.volume_model.levels['Par lógico 01'], -12)
        self.assertEqual(self.app.volume_model.levels['Par lógico 02'], 0)
        self.assertIn('-12.0 dB', self.app.volume_preview.get('1.0', 'end'))
        self.app.apply_volume_snapshot(snapshot())
        target = next(iter(self.app.volume_targets))
        self.app.volume_destination.set(target)
        self.app.render_volume_plan()
        self.assertIn('softVolumes', self.app.volume_preview.get('1.0', 'end'))
        self.app.apply_volume_snapshot(Snapshot(errors=('negado',)))
        self.assertEqual(self.app.volume_destination.get(), 'Destino virtual')
        self.assertFalse(self.app.volume_targets)
        self.assertIn('disabled', self.app.volume_apply_button.state())

    def test_offline_24_channels_simulation_restore_and_invalid_capture(self):
        self.assertEqual(len(self.app.channel_tree.get_children()), 24)
        self.assertIn('disabled', self.app.channel_real_button.state())
        original = self.app.channel_capture
        self.app.simulate_channel_pair()
        self.assertEqual(self.app.channel_plan.pair, (0, 1))
        self.assertEqual(self.app.channel_plan.after.channel_volumes[2:], original.channel_volumes[2:])
        self.app.restore_channel_pair()
        self.assertIs(self.app.channel_capture, original)
        self.assertIsNone(self.app.channel_plan)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'bad.txt'
            path.write_text('invalid')
            self.app.load_channel_capture(path)
        self.assertIsNone(self.app.channel_capture)
        self.assertFalse(self.app.channel_tree.get_children())
        self.assertIn('disabled', self.app.channel_real_button.state())

    def test_controls_reset_and_timer(self):
        self.assertEqual(len(self.app.meters), 8)
        self.app.variables[1].set(-18)
        # Invoke actual scale callback through widget configuration.
        column = self.app.mixer.winfo_children()[0]
        scale = next(w for w in column.winfo_children() if w.winfo_class() == 'TScale')
        scale.set(-18)
        self.root.update()
        self.assertEqual(self.app.model.channels[0].gain, -18)
        self.app.pause()
        self.assertFalse(self.app.model.running)
        self.app.set_master('-20')
        self.assertEqual(self.app.model.master, -20)
        self.app.reset()
        self.assertTrue(self.app.model.running)
        self.assertEqual(self.app.model.channels[0].gain, 0)
        self.assertIsNotNone(self.app.timer)

    def test_scene_dialogs_and_invalid_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'scene.json'
            self.app.model.set_channel(0, 'name', 'Teste')
            with patch('evolinux.gui.filedialog.asksaveasfilename', return_value=str(path)):
                self.app.save()
            self.app.reset()
            with patch('evolinux.gui.filedialog.askopenfilename', return_value=str(path)):
                self.app.load()
            self.assertEqual(self.app.model.channels[0].name, 'Teste')
            path.write_text('invalid')
            with patch('evolinux.gui.filedialog.askopenfilename', return_value=str(path)), patch('evolinux.gui.messagebox.showerror') as error:
                self.app.load()
                error.assert_called_once()
            self.assertEqual(self.app.model.channels[0].name, 'Teste')

    def test_simulation_never_probes_hardware(self):
        self.assertFalse(self.app.real)
        self.assertIsNone(self.app.hardware_timer)
        self.assertFalse(self.app.hardware_busy)
        self.assertIsNone(self.app.pipewire_timer)
        self.assertFalse(self.app.pipewire_busy)

    def test_real_status_values_disconnect_and_error(self):
        from evolinux.hardware import Control, Device, Snapshot
        self.app.close()
        self.root = tk.Tk()
        self.root.withdraw()
        from evolinux.pipewire import Snapshot as PipeWireSnapshot
        self.app = Application(self.root, real=True, probe_function=lambda: Snapshot(),
                               pipewire_probe_function=lambda: PipeWireSnapshot())
        self.app.apply_snapshot(Snapshot((Device(Path('/fake'), (2,)),),
            (Control(2, 7, 'Hardware Volume', 'integer', (42, 56)),)))
        self.assertIn('conectada', self.app.connection_text.get())
        row, = self.app.control_tree.get_children()
        self.assertIn('42, 56', self.app.control_tree.item(row, 'values'))
        self.app.apply_snapshot(Snapshot())
        self.assertIn('desconectada', self.app.connection_text.get())
        self.assertEqual(self.app.control_tree.get_children(), ())
        self.app.apply_snapshot(PermissionError('sem acesso'))
        self.assertIn('indisponível', self.app.connection_text.get())
        self.assertEqual(self.app.hardware_message.get(), 'sem acesso')
        self.assertIsNotNone(self.app.hardware_timer)

    def test_pipewire_tab_widgets_and_error_clear(self):
        from evolinux.hardware import Snapshot as AlsaSnapshot
        from evolinux.pipewire import Snapshot, parse_dump
        from test_pipewire import fixture
        self.app.close()
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = Application(self.root, real=True, probe_function=lambda: AlsaSnapshot(),
                               pipewire_probe_function=lambda: Snapshot())
        self.app.apply_pipewire_snapshot(parse_dump(fixture()))
        self.assertIn('1 entradas', self.app.pipewire_status.get())
        self.assertTrue(self.app.pipewire_tree.get_children())
        self.assertEqual(len(self.app.real_trees['captura'].get_children()), 1)
        self.assertEqual(len(self.app.real_trees['reprodução'].get_children()), 1)
        row = self.app.real_trees['captura'].get_children()[0]
        self.assertIn('Não identificado', self.app.real_trees['captura'].item(row, 'values'))
        self.assertIn('48000', self.app.real_rates.get())
        self.app.apply_pipewire_snapshot(Snapshot(errors=('Consulta negada',)))
        self.assertEqual(self.app.pipewire_tree.get_children(), ())
        self.assertEqual(self.app.pipewire_status.get(), 'Consulta negada')
        for tree in self.app.real_trees.values():
            self.assertEqual(tree.get_children(), ())
        self.assertEqual(self.app.real_status.get(), 'Consulta negada')
        self.assertIn('não informada', self.app.real_rates.get())
        self.assertEqual(len(self.app.meters), 8)
        self.assertIsNotNone(self.app.pipewire_timer)
