from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from evolinux.channel_volumes import parse_capture, MAP, NODE
from evolinux.outputs import (OutputController, PhysicalMapping, PipeWireExecutor,
                              plan_channels, read_current)
from evolinux.pipewire import Snapshot

TEXT = (Path(__file__).resolve().parents[1] / 'docs/pipewire-volumes-reais.txt').read_text()


class OutputsTests(unittest.TestCase):
    def setUp(self):
        self.capture = parse_capture(TEXT)
        self.model = OutputController()

    def test_eight_independent_controls(self):
        self.assertEqual(len(self.model.mappings), 8)
        self.assertEqual(self.model.links, [False] * 4)
        for i in range(8):
            model = OutputController()
            model.simulate(i, -3, True)
            self.assertEqual([j for j, v in enumerate(model.levels) if v], [i])
            self.assertEqual([j for j, v in enumerate(model.mutes) if v], [i])

    def test_optional_links_all_pairs(self):
        for pair in range(4):
            model = OutputController()
            model.links[pair] = True
            self.assertEqual(model.levels, [0] * 8)
            model.simulate(pair * 2 + 1, -9, True)
            self.assertEqual([i for i, v in enumerate(model.levels) if v], [pair*2, pair*2+1])
            model.links[pair] = False
            model.simulate(pair * 2, -12)
            self.assertEqual(model.levels[pair*2+1], -9)

    def test_unknown_mappings(self):
        self.assertTrue(all(m.logical is None and not m.confirmed for m in self.model.mappings))
        self.model.update(self.capture)
        with self.assertRaisesRegex(ValueError, 'NÃO CONFIRMADO'):
            self.model.prepare(0, self.capture)

    def test_each_channel_and_pair_preserves_remaining_values(self):
        c = replace(self.capture, channel_volumes=tuple(Decimal(i)/24 for i in range(24)))
        for vector in ('channel_volumes', 'soft_volumes'):
            for indices in [(i,) for i in range(24)] + [(i, i+1) for i in range(0, 24, 2)]:
                plan = plan_channels(c, indices, vector=vector)
                for i in range(24):
                    if i not in indices:
                        self.assertIs(getattr(plan.after, vector)[i], getattr(c, vector)[i])
                other = 'soft_volumes' if vector == 'channel_volumes' else 'channel_volumes'
                self.assertIs(getattr(plan.after, other), getattr(c, other))
                self.assertEqual(len(plan.comparison()), 24)
                self.assertIs(plan.restore(plan.after), c)

    def test_zero_never_raised(self):
        plan = plan_channels(self.capture, (2, 3))
        self.assertEqual(plan.after.channel_volumes[2:4], (Decimal(0), Decimal(0)))

    def test_relative_three_db(self):
        plan = plan_channels(self.capture, (0,))
        self.assertAlmostEqual(float(plan.after.channel_volumes[0]/self.capture.channel_volumes[0]), 10**(-3/20))

    def test_mute_selected_only(self):
        plan = plan_channels(self.capture, (0,), mute=True)
        self.assertEqual(plan.after.channel_volumes[0], 0)
        self.assertEqual(plan.after.channel_volumes[1:], self.capture.channel_volumes[1:])

    def test_restore_rejects_external_change(self):
        plan = plan_channels(self.capture, (0,))
        v = list(plan.after.channel_volumes)
        v[23] = Decimal('.1')
        with self.assertRaises(ValueError):
            plan.restore(replace(plan.after, channel_volumes=tuple(v)))
        with self.assertRaises(ValueError):
            plan.restore(replace(plan.after, source='external'))

    def test_disconnect_and_read_error_clear_plan(self):
        for error in ('desconectada', 'erro de leitura'):
            self.model.update(self.capture)
            self.model.plan = plan_channels(self.capture, (0,))
            self.model.update(error=error)
            self.assertIsNone(self.model.capture)
            self.assertIsNone(self.model.plan)
            with self.assertRaises(ValueError):
                self.model.prepare(0, self.capture)

    def test_confirmed_mapping_plan_and_session_change(self):
        self.model.mappings = tuple(PhysicalMapping(i+1, MAP[i], True, 'fixture de teste') for i in range(8))
        self.model.update(self.capture)
        self.assertEqual(self.model.prepare(0, self.capture).pair, (0,))
        self.model.links[0] = True
        self.assertEqual(self.model.prepare(1, self.capture).pair, (0, 1))
        p = dict(self.capture.identity)
        p['object.id'] = '999'
        with self.assertRaises(ValueError):
            self.model.prepare(0, replace(self.capture, identity=tuple(sorted(p.items()))))

    def test_invalid_selection_values_and_map(self):
        for selection in ((), (True,), (24,), (-1,), (0, 0), (0, 1, 2)):
            with self.assertRaises(ValueError):
                plan_channels(self.capture, selection)
        for db in (3, 'NaN', '-Infinity', -121):
            with self.assertRaises(ValueError):
                plan_channels(self.capture, (0,), db)
        with self.assertRaises(ValueError):
            plan_channels(replace(self.capture, channel_map=MAP[::-1]), (0,))

    def test_executor_cannot_write_even_if_enabled(self):
        executor = PipeWireExecutor()
        self.assertFalse(executor.enabled)
        with patch('subprocess.run', side_effect=AssertionError('escrita proibida')):
            for authorized in (False, True):
                executor.enabled = authorized
                with self.assertRaises(PermissionError):
                    executor.execute(plan_channels(self.capture, (0,)), self.capture, authorized)

    def snapshot(self, identity, serial='131'):
        return Snapshot(nodes=({'id': identity, 'info': {'props': {
            'node.name': NODE, 'media.class': 'Audio/Sink', 'object.serial': serial}}},))

    def test_dynamic_node_id_and_read_only_commands(self):
        for identity in (63, 909):
            text = TEXT.replace('object.id = "63"', f'object.id = "{identity}"')
            info, params = text.split('Object:', 1)
            def runner(args, **kwargs):
                self.assertIn(args[1], ('info', 'enum-params'))
                self.assertEqual(args[2], str(identity))
                return SimpleNamespace(returncode=0, stdout=info if args[1] == 'info' else 'Object:'+params, stderr='')
            c = read_current(self.snapshot(identity), runner)
            self.assertEqual(dict(c.identity)['object.id'], str(identity))

    def test_read_failures_disconnect_ambiguity(self):
        for snapshot in (Snapshot(), Snapshot(errors=('negado',)), ValueError('falha')):
            with self.assertRaises(ValueError):
                read_current(snapshot)
        def runner(*args, **kwargs):
            return SimpleNamespace(returncode=1, stderr='negado')
        with self.assertRaises(ValueError):
            read_current(self.snapshot(63), runner)
        with self.assertRaises(ValueError):
            read_current(Snapshot(nodes=self.snapshot(63).nodes*2), runner)

    def test_three_connection_states(self):
        from evolinux.outputs import OutputReadError
        cases = ((Snapshot(), 'disconnected'),
                 (Snapshot(errors=('Operation not permitted',)), 'inaccessible'))
        for snapshot, expected in cases:
            with self.subTest(state=expected):
                with self.assertRaises(OutputReadError) as caught:
                    read_current(snapshot)
                self.model.update(error=caught.exception)
                self.assertEqual(self.model.state, expected)
                self.assertIsNone(self.model.capture)
        info, params = TEXT.split('Object:', 1)
        def runner(args, **kwargs):
            return SimpleNamespace(returncode=0, stderr='',
                                   stdout=info if args[1] == 'info' else 'Object:' + params)
        self.model.update(read_current(self.snapshot(63), runner))
        self.assertEqual(self.model.state, 'connected')
        self.assertTrue(all(not m.confirmed for m in self.model.mappings))
        self.assertEqual(self.model.capture.channel_map, MAP)
        self.assertEqual(self.model.capture.channel_volumes, self.capture.channel_volumes)
        self.assertEqual(self.model.capture.soft_volumes, self.capture.soft_volumes)

    def test_observed_device_does_not_become_disconnected_on_read_error(self):
        from evolinux.outputs import OutputReadError
        for result in ('malformed', None):
            def runner(*args, **kwargs):
                if result is None:
                    raise PermissionError('negado')
                return SimpleNamespace(returncode=0, stderr='', stdout=result)
            with self.assertRaises(OutputReadError) as caught:
                read_current(self.snapshot(63), runner)
            self.model.update(error=caught.exception)
            self.assertEqual(self.model.state, 'observed')
        with self.assertRaises(OutputReadError) as caught:
            read_current(Snapshot(devices=({'id': 10},)))
        self.assertEqual(caught.exception.state, 'observed')

    def test_reused_id_rejected(self):
        info, params = TEXT.split('Object:', 1)
        def runner(args, **kwargs):
            return SimpleNamespace(returncode=0, stdout=info if args[1] == 'info' else 'Object:'+params, stderr='')
        with self.assertRaises(ValueError):
            read_current(self.snapshot(63, '999'), runner)


class OutputPanelCallbacksTests(unittest.TestCase):
    def test_callbacks_independent_link_and_offline_restore(self):
        from unittest.mock import Mock
        from evolinux.output_gui import OutputsPanel
        panel = OutputsPanel.__new__(OutputsPanel)
        panel.model = OutputController()
        panel.render = Mock()
        panel.draw = Mock()
        panel.reading = Mock()
        panel.logical = Mock()
        panel.logical.get.return_value = 'AUX6'
        panel.change(7, -3)
        self.assertEqual(panel.model.levels, [0]*7+[-3])
        panel.links = [Mock() for _ in range(4)]
        panel.links[3].get.return_value = True
        panel.set_link(3)
        self.assertEqual(panel.model.levels, [0]*7+[-3])
        panel.change(7, -12, True)
        self.assertEqual(panel.model.levels[6:], [-12, -12])
        self.assertEqual(panel.model.mutes[6:], [True, True])
        original = parse_capture(TEXT)
        panel.model.update(original)
        panel.reduce()
        self.assertEqual(panel.model.plan.pair, (6,))
        panel.restore()
        self.assertIs(panel.model.capture, original)
        self.assertIsNone(panel.model.plan)

    def test_async_read_error_clears_display_data(self):
        import queue
        from unittest.mock import Mock
        from evolinux.output_gui import OutputsPanel
        panel = OutputsPanel.__new__(OutputsPanel)
        panel.model = OutputController()
        panel.model.update(parse_capture(TEXT))
        panel.closed = False
        panel.messages = queue.Queue()
        panel.messages.put(PermissionError('leitura negada'))
        panel.draw = Mock()
        panel.poll()
        self.assertIsNone(panel.model.capture)
        self.assertIn('negada', panel.model.error)
        panel.draw.assert_called_once()

    def test_draw_connection_states_and_actual_vectors_without_display(self):
        from unittest.mock import Mock
        from evolinux.output_gui import OutputsPanel
        panel = OutputsPanel.__new__(OutputsPanel)
        panel.model = OutputController()
        panel.tree = Mock()
        panel.tree.get_children.return_value = ()
        panel.connections = [Mock() for _ in range(8)]
        panel.status = Mock()
        panel.reading = Mock()
        panel.origin = 'LEITURA REAL pontual'
        for state, label in (('disconnected', 'EVO 16 desconectada'),
                             ('inaccessible', 'PipeWire inacessível'),
                             ('observed', 'EVO observada')):
            panel.model.update(error='detalhe', state=state)
            panel.draw()
            for connection in panel.connections:
                self.assertIn(label, connection.set.call_args.args[0])
            self.assertEqual(panel.tree.insert.call_count, 0)
        panel.model.update(parse_capture(TEXT))
        panel.draw()
        self.assertEqual(panel.tree.insert.call_count, 24)
        row = panel.tree.insert.call_args_list[0].kwargs['values']
        self.assertEqual(row[0], 'AUX0')
        self.assertIn('0.778683', row[1])
        self.assertIn('1.000000', row[2])
        for connection in panel.connections:
            self.assertIn('conectada ao PipeWire', connection.set.call_args.args[0])
            self.assertIn('físico NÃO CONFIRMADO', connection.set.call_args.args[0])
        panel.origin = 'CAPTURA OFFLINE • não é leitura atual'
        panel.draw()
        self.assertIn('OFFLINE', panel.connections[0].set.call_args.args[0])
        self.assertNotIn('PipeWire confirmado', panel.status.set.call_args.args[0])

    def test_gui_eight_faders_and_links_default_off(self):
        import tkinter as tk
        from tkinter import ttk
        from evolinux.output_gui import OutputsPanel
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        try:
            root.withdraw()
            panel = OutputsPanel(ttk.Notebook(root))
            self.assertEqual(len(panel.faders), 8)
            self.assertTrue(all(not v.get() for v in panel.links))
            self.assertIn('disabled', panel.write_button.state())
            self.assertEqual(len(panel.tree.get_children()), 24)
            panel.close()
        finally:
            root.destroy()
