"""Mixer simulado e inspeção opcional de hardware somente de leitura."""
import argparse
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from .model import Simulator


class Application:
    def __init__(self, root, real=False, probe_function=None, pipewire_probe_function=None,
                 phantom_probe_function=None, phantom_capture=None, bridge_readonly=False,
                 soundcraft=False):
        self.root = root
        self.real = real
        self.pipewire_timer = None
        self.pipewire_queue = queue.Queue()
        self.pipewire_busy = False
        self.pipewire_probe_function = pipewire_probe_function
        self.hardware_timer = None
        self.hardware_queue = queue.Queue()
        self.hardware_busy = False
        self.closed = False
        self.probe_function = probe_function
        self.model = Simulator()
        self.timer = None
        root.title('EVOLINUX • EVO 16 — ' + ('Diagnóstico ALSA/PipeWire + simulação' if real else 'Simulação'))
        root.geometry('1120x720')
        root.minsize(880, 600)
        style = ttk.Style(root)
        style.theme_use('clam')
        style.configure('TFrame', background='#18232f')
        style.configure('TLabel', background='#18232f', foreground='#e3edf5')
        style.configure('Title.TLabel', font=('Sans', 22, 'bold'))
        style.configure('TCheckbutton', background='#18232f', foreground='#e3edf5')
        frame = ttk.Frame(root, padding=20)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='EVOLINUX', style='Title.TLabel').pack(anchor='w')
        ttk.Label(frame, text=('EVO 16 • Soundcraft — DAW THRU' if soundcraft else
            'EVO 16 • ALSA / PIPEWIRE SOMENTE LEITURA • Mixer simulado' if real else
            'EVO 16 • SIMULAÇÃO LOCAL • Nenhum dispositivo conectado pelo aplicativo')).pack(anchor='w', pady=(2, 12))
        toolbar = ttk.Frame(frame)
        toolbar.pack(fill='x', pady=8)
        for label, command in [('Salvar cena', self.save), ('Abrir cena', self.load), ('Restaurar padrão', self.reset)]:
            ttk.Button(toolbar, text=label, command=command).pack(side='left', padx=(0, 8))
        self.pause_text = tk.StringVar(value='Pausar sinais')
        ttk.Button(toolbar, textvariable=self.pause_text, command=self.pause).pack(side='left')
        notebook = ttk.Notebook(frame)
        notebook.pack(fill='both', expand=True)
        self.mixer = ttk.Frame(notebook, padding=10)
        notebook.add(self.mixer, text='Mixer simulado')
        from .phase2_gui import Phase2Panel
        self.phase2_panel = Phase2Panel(notebook)
        from .phantom_gui import PhantomPanel
        self.phantom_panel = PhantomPanel(notebook, real=real or bridge_readonly, probe=phantom_probe_function)
        if phantom_capture is not None:
            self.phantom_panel.load_path(phantom_capture)
        if phantom_capture is not None or bridge_readonly:
            notebook.select(self.phantom_panel.frame)
        if real:
            self.build_hardware(notebook)
            self.build_pipewire(notebook)
            self.build_real_mixer(notebook)
        if soundcraft:
            from .soundcraft_gui import SoundcraftPanel
            self.soundcraft_panel = SoundcraftPanel(notebook)
            notebook.select(self.soundcraft_panel.frame)
        self.build_volume_simulation(notebook)
        self.build_channel_volumes(notebook)
        from .output_gui import OutputsPanel
        self.outputs_panel = OutputsPanel(notebook, real=real)
        from .physical_mapping import MappingPanel
        self.mapping_panel = MappingPanel(notebook)
        from .output_identification import IdentificationPanel
        self.identification_panel = IdentificationPanel(notebook)
        info = ttk.Frame(notebook, padding=20)
        notebook.add(info, text='Sobre a simulação')
        ttk.Label(info, text=('Oito entradas sintéticas e saída estéreo de demonstração.\n\n'
            'Ganho, panorama, mute, solo e fase são estados locais.\n'
            'Os medidores mostram amplitudes sintéticas; fase não altera essas amplitudes.\n'
            'Este mixer não captura áudio nem modifica a EVO 16.\n'
            'Com --real, as abas ALSA e PipeWire consultam o estado disponível.\n\n'
            'A documentação recuperada registra 16 posições FU11 e matrizes ALSA\n'
            '24×6/24×4, sem correspondência física validada. Esta tela não mapeia\n'
            'essas posições. A aba Phantom mostra leituras USB ou capturas históricas.\n'
            'Escrita de Phantom, Smartgain e firmware não são implementados.'),
            justify='left', wraplength=760).pack(anchor='nw')
        self.status = tk.StringVar(value='Pronto • todas as alterações permanecem na simulação')
        ttk.Label(frame, textvariable=self.status).pack(
            before=notebook, side='bottom', anchor='w', pady=(4, 0))
        self.build_mixer()
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.tick()
        if real:
            self.poll_hardware()
            self.poll_pipewire()

    def build_channel_volumes(self, notebook):
        from pathlib import Path
        frame = ttk.Frame(notebook, padding=12)
        notebook.add(frame, text='24 canais • captura offline')
        self.channel_capture = None
        self.channel_plan = None
        self.channel_status = tk.StringVar(value='Nenhuma captura carregada')
        ttk.Label(frame, text='OFFLINE • Valores da captura, não leitura atual do dispositivo. '
                  'Pares lógicos sem correspondência física confirmada.', wraplength=960).pack(anchor='w')
        ttk.Label(frame, textvariable=self.channel_status, wraplength=960).pack(anchor='w')
        bar = ttk.Frame(frame)
        bar.pack(fill='x', pady=8)
        ttk.Button(bar, text='Abrir diagnóstico capturado', command=self.open_channel_capture).pack(side='left')
        self.channel_pair = tk.StringVar(value='1')
        ttk.Combobox(bar, textvariable=self.channel_pair, values=tuple(str(i) for i in range(1, 13)),
                     state='readonly', width=4).pack(side='left', padx=8)
        self.channel_vector = tk.StringVar(value='channel_volumes')
        ttk.Combobox(bar, textvariable=self.channel_vector, values=('channel_volumes', 'soft_volumes'),
                     state='readonly', width=20).pack(side='left')
        ttk.Button(bar, text='Simular −3 dB no par', command=self.simulate_channel_pair).pack(side='left', padx=8)
        ttk.Button(bar, text='Restaurar simulação', command=self.restore_channel_pair).pack(side='left')
        self.channel_tree = ttk.Treeview(frame, columns=('index', 'map', 'volume', 'soft', 'after', 'change'),
                                        show='headings', height=24)
        for key, title in zip(self.channel_tree['columns'],
                              ('Índice', 'Canal lógico', 'channelVolumes capturado', 'softVolumes capturado',
                               'Após simulação (vetor escolhido)', 'Comparação')):
            self.channel_tree.heading(key, text=title)
            self.channel_tree.column(key, width=150)
        scroll = ttk.Scrollbar(frame, command=self.channel_tree.yview)
        scroll.pack(side='right', fill='y')
        self.channel_tree.configure(yscrollcommand=scroll.set)
        self.channel_tree.pack(fill='both', expand=True)
        self.channel_real_button = ttk.Button(frame, text='Controle real bloqueado • sem executor', state='disabled')
        self.channel_real_button.pack(anchor='w', pady=6)
        path = Path(__file__).resolve().parents[2] / 'docs' / 'pipewire-volumes-reais.txt'
        if path.is_file():
            self.load_channel_capture(path)

    def open_channel_capture(self):
        path = filedialog.askopenfilename(filetypes=[('Diagnóstico PipeWire', '*.txt')])
        if path:
            self.load_channel_capture(path)

    def load_channel_capture(self, path):
        from pathlib import Path
        from .channel_volumes import parse_capture
        self.channel_capture = None
        self.channel_plan = None
        self.channel_tree.delete(*self.channel_tree.get_children())
        try:
            self.channel_capture = parse_capture(Path(path).read_text(encoding='utf-8'))
            p = dict(self.channel_capture.identity)
            self.channel_status.set(f'Captura validada • nó {p["object.id"]} • serial de sessão '
                                    f'{p["object.serial"]} • 24 canais • {path}')
            self.render_channel_capture()
        except (OSError, ValueError, UnicodeError) as exc:
            self.channel_status.set(f'Captura inválida: {exc}')

    def render_channel_capture(self):
        self.channel_tree.delete(*self.channel_tree.get_children())
        if self.channel_capture is None:
            return
        c = self.channel_capture
        rows = self.channel_plan.comparison() if self.channel_plan else None
        for i, channel in enumerate(c.channel_map):
            diff = rows[i] if rows else None
            self.channel_tree.insert('', 'end', values=(i, channel, str(c.channel_volumes[i]),
                str(c.soft_volumes[i]), str(diff.after) if diff else '—',
                ('Selecionado • alterado' if diff.before != diff.after else 'Selecionado • zero preservado')
                if diff and diff.selected else 'Preservado'))

    def simulate_channel_pair(self):
        from .channel_volumes import plan_reduction
        if self.channel_capture is None:
            return
        # Cada prévia parte da captura original; não acumula reduções.
        self.channel_plan = plan_reduction(self.channel_capture, int(self.channel_pair.get()),
                                          self.channel_vector.get())
        self.channel_status.set('SIMULAÇÃO −3 dB relativa à captura • 22 canais preservados exatamente • '
                                'zeros preservados • nenhuma escrita executada')
        self.render_channel_capture()

    def restore_channel_pair(self):
        if self.channel_plan:
            self.channel_capture = self.channel_plan.restore(self.channel_plan.after)
            self.channel_plan = None
            self.channel_status.set('Simulação restaurada à captura original • nenhuma escrita executada')
            self.render_channel_capture()

    def build_volume_simulation(self, notebook):
        from .volume import VolumeSimulation
        self.volume_model = VolumeSimulation()
        self.volume_targets = {}
        self.volume_snapshot_error = 'Metadados reais não consultados no modo simulação'
        frame = ttk.Frame(notebook, padding=12)
        notebook.add(frame, text='Volumes • simulação')
        ttk.Label(frame, text='SIMULAÇÃO • Pares lógicos e fones sem correspondência física confirmada. '
                  '0 dB = fator 1; −60 dB é atenuação, não mute.', wraplength=960).pack(anchor='w')
        self.volume_diagnostics = tk.StringVar(value=self.volume_snapshot_error)
        ttk.Label(frame, textvariable=self.volume_diagnostics, wraplength=960).pack(anchor='w')
        controls = ttk.Frame(frame)
        controls.pack(fill='x', pady=6)
        self.volume_vars = {}
        self.volume_labels = {}
        for index, (name, level) in enumerate(self.volume_model.levels.items()):
            row, col = divmod(index, 2)
            area = ttk.Frame(controls)
            area.grid(row=row, column=col, sticky='ew', padx=8)
            controls.columnconfigure(col, weight=1)
            label = tk.StringVar(value=f'{name} • {level:.1f} dB')
            self.volume_labels[name] = label
            ttk.Label(area, textvariable=label).pack(side='left')
            var = tk.DoubleVar(value=level)
            self.volume_vars[name] = var
            ttk.Scale(area, from_=-60, to=0, variable=var,
                      command=lambda value, n=name: self.change_volume(n, value)).pack(side='right', fill='x', expand=True)
        selection = ttk.Frame(frame)
        selection.pack(fill='x')
        self.volume_control = tk.StringVar(value=next(iter(self.volume_model.levels)))
        chooser = ttk.Combobox(selection, textvariable=self.volume_control,
                               values=tuple(self.volume_model.levels), state='readonly', width=38)
        chooser.pack(side='left')
        chooser.bind('<<ComboboxSelected>>', lambda event: self.render_volume_plan())
        self.volume_destination = tk.StringVar(value='Destino virtual')
        self.volume_target_combo = ttk.Combobox(selection, textvariable=self.volume_destination,
                                               values=('Destino virtual',), state='readonly', width=65)
        self.volume_target_combo.pack(side='left', fill='x', expand=True)
        self.volume_target_combo.bind('<<ComboboxSelected>>', lambda event: self.render_volume_plan())
        ttk.Label(frame, text='Destino selecionado apenas para a prévia; não associa fones a conectores.').pack(anchor='w')
        self.volume_preview = tk.Text(frame, height=9, wrap='word')
        self.volume_preview.pack(fill='both', expand=True, pady=6)
        self.volume_apply_button = ttk.Button(frame, text='Aplicar ao áudio real • indisponível', state='disabled')
        self.volume_apply_button.pack(anchor='w')
        self.render_volume_plan()

    def change_volume(self, name, value):
        self.volume_model.set_level(name, float(value))
        self.volume_labels[name].set(f'{name} • {float(value):.1f} dB')
        self.volume_control.set(name)
        self.render_volume_plan()

    def render_volume_plan(self):
        import json
        from .volume import plan_volume
        name = self.volume_control.get()
        target = self.volume_targets.get(self.volume_destination.get())
        plan = plan_volume(self.volume_model.levels[name], *(target or ()), label=name + ' • virtual')
        text = (f'{name}: {plan.db:.1f} dB • fator linear {plan.linear:.6f}\n'
                f'Destino: {plan.destination}\nOperação: {plan.operation}\n'
                f'Payload proposto: {json.dumps(plan.payload, ensure_ascii=False)}\n{plan.warning}\n'
                'Todos os controles permanecem locais. Nenhuma operação de escrita disponível.')
        self.volume_preview.configure(state='normal')
        self.volume_preview.delete('1.0', 'end')
        self.volume_preview.insert('1.0', text)
        self.volume_preview.configure(state='disabled')

    def apply_volume_snapshot(self, snapshot):
        from .volume import inspect_outputs
        self.volume_targets = {}
        if isinstance(snapshot, Exception) or snapshot.errors:
            diagnostic = str(snapshot) if isinstance(snapshot, Exception) else '; '.join(snapshot.errors)
        else:
            outputs = inspect_outputs(snapshot)
            diagnostic = '\n'.join(f'{o.name} (nó {o.node_id}): {o.evidence}' for o in outputs) or 'Nenhuma saída EVO exposta'
            for output in outputs:
                for pair in output.pairs:
                    label = f'Nó {output.node_id} • índices {pair} • {output.name}'
                    self.volume_targets[label] = (output, pair)
        self.volume_diagnostics.set(diagnostic)
        # Invalidar escolha em todo refresh: IDs e vetor podem ter mudado.
        self.volume_destination.set('Destino virtual')
        self.volume_target_combo.configure(values=('Destino virtual', *self.volume_targets))
        self.render_volume_plan()

    def build_real_mixer(self, notebook):
        frame = ttk.Frame(notebook, padding=12)
        notebook.add(frame, text='Mixer real')
        self.real_status = tk.StringVar(value='Aguardando metadados PipeWire…')
        ttk.Label(frame, textvariable=self.real_status, wraplength=960).pack(anchor='w')
        ttk.Label(frame, text='Somente leitura • nomes/posições lógicos não confirmam conectores físicos. '
                  'Medidores indisponíveis; nenhum stream aberto.', wraplength=960).pack(anchor='w')
        self.real_rates = tk.StringVar()
        ttk.Label(frame, textvariable=self.real_rates, wraplength=960).pack(anchor='w', pady=6)
        groups = ttk.Notebook(frame)
        groups.pack(fill='both', expand=True)
        self.real_trees = {}
        for role, title in [('captura', 'Captura'), ('reprodução', 'Reprodução')]:
            area = ttk.Frame(groups)
            groups.add(area, text=title)
            columns = [('node_id', 'Nó', 55), ('port_id', 'Porta ID', 65),
                       ('name', 'Nome', 150), ('alias', 'Alias', 220),
                       ('position', 'Posição lógica', 100), ('family', 'Tipo (metadado)', 130),
                       ('evidence', 'Evidência / limite', 390),
                       ('connections', 'Links e estado', 620), ('meter', 'Medidor real', 280)]
            tree = ttk.Treeview(area, columns=[c[0] for c in columns], show='headings')
            for key, label, width in columns:
                tree.heading(key, text=label)
                tree.column(key, width=width, stretch=False)
            vertical = ttk.Scrollbar(area, command=tree.yview)
            horizontal = ttk.Scrollbar(area, orient='horizontal', command=tree.xview)
            tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
            tree.grid(row=0, column=0, sticky='nsew')
            vertical.grid(row=0, column=1, sticky='ns')
            horizontal.grid(row=1, column=0, sticky='ew')
            area.rowconfigure(0, weight=1)
            area.columnconfigure(0, weight=1)
            self.real_trees[role] = tree

    def apply_real_snapshot(self, snapshot):
        from dataclasses import astuple
        from .real_mixer import channels
        for tree in self.real_trees.values():
            tree.delete(*tree.get_children())
        self.real_rates.set('Frequência atual não informada; clock físico não confirmado.')
        if isinstance(snapshot, Exception) or snapshot.errors:
            self.real_status.set(str(snapshot) if isinstance(snapshot, Exception) else '; '.join(snapshot.errors))
            return
        self.real_status.set(f'{snapshot.inputs} canais de captura • {snapshot.outputs} de reprodução • '
                             f'{sum(p["role"] == "monitor" for p in snapshot.ports)} monitores separados • '
                             f'{len(snapshot.links)} links • ' +
                             ('EVO 16 não exposta' if not snapshot.nodes else 'Atualização somente leitura'))
        for role, tree in self.real_trees.items():
            for channel in channels(snapshot, role):
                tree.insert('', 'end', values=astuple(channel))
        if snapshot.rates:
            self.real_rates.set(' | '.join(f'{owner}: {key} = {value}' for owner, key, value in snapshot.rates)
                                + ' • Clock físico não confirmado.')

    def build_pipewire(self, notebook):
        frame = ttk.Frame(notebook, padding=12)
        notebook.add(frame, text='PipeWire')
        self.pipewire_status = tk.StringVar(value='Consultando PipeWire…')
        ttk.Label(frame, textvariable=self.pipewire_status, wraplength=960).pack(anchor='w')
        ttk.Label(frame, text='Captura = portas out de Source; reprodução = portas in de Sink. '
                  'Monitores separados. Consulta a cada 2 s.').pack(anchor='w')
        area = ttk.Frame(frame)
        area.pack(fill='both', expand=True)
        self.pipewire_tree = ttk.Treeview(area, columns=('kind', 'id', 'name', 'detail'), show='headings')
        for key, title, width in [('kind', 'Tipo', 100), ('id', 'ID', 60),
                                  ('name', 'Nome / propriedade', 310), ('detail', 'Detalhes', 660)]:
            self.pipewire_tree.heading(key, text=title)
            self.pipewire_tree.column(key, width=width, stretch=False)
        vertical = ttk.Scrollbar(area, command=self.pipewire_tree.yview)
        horizontal = ttk.Scrollbar(area, orient='horizontal', command=self.pipewire_tree.xview)
        self.pipewire_tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.pipewire_tree.grid(row=0, column=0, sticky='nsew')
        vertical.grid(row=0, column=1, sticky='ns')
        horizontal.grid(row=1, column=0, sticky='ew')
        area.rowconfigure(0, weight=1)
        area.columnconfigure(0, weight=1)

    def apply_pipewire_snapshot(self, snapshot):
        import json
        if hasattr(self, 'volume_model'):
            self.apply_volume_snapshot(snapshot)
        if hasattr(self, 'real_trees'):
            self.apply_real_snapshot(snapshot)
        self.pipewire_tree.delete(*self.pipewire_tree.get_children())
        if isinstance(snapshot, Exception) or snapshot.errors:
            self.pipewire_status.set(str(snapshot) if isinstance(snapshot, Exception) else '; '.join(snapshot.errors))
            return
        self.pipewire_status.set(
            f'{len(snapshot.devices)} dispositivos • {len(snapshot.nodes)} nós • '
            f'{snapshot.inputs} entradas de captura • {snapshot.outputs} saídas de reprodução • '
            f'{len(snapshot.ports)} portas totais • {len(snapshot.links)} conexões EVO 16' +
            (' • EVO 16 não exposta no PipeWire' if not snapshot.nodes else ''))
        def row(kind, identity, name, detail):
            self.pipewire_tree.insert('', 'end', values=(kind, identity, name, detail))
        for kind, objects in [('Dispositivo', snapshot.devices), ('Nó', snapshot.nodes)]:
            for obj in objects:
                info = obj.get('info', {})
                p = info.get('props', {})
                row(kind, obj['id'], p.get('node.name', p.get('device.name', '?')),
                    json.dumps(info, ensure_ascii=False))
        for p in snapshot.ports:
            row('Porta', p['id'], p['name'],
                f"{p['role']} • canal {p['channel']} • {p['direction']} • nó {p['node']} • " +
                json.dumps(p['properties'], ensure_ascii=False))
        for link in snapshot.links:
            row('Conexão', link['id'], link['source'], f"→ {link['target']} • {link['state']}")
        for owner, key, value in snapshot.rates:
            row('Taxa / grafo', owner, key, str(value))
        if not snapshot.rates:
            row('Taxa', '', 'Frequência não informada', 'Não se presume 48 kHz nem clock físico.')

    def read_pipewire(self):
        from .pipewire import probe
        try:
            self.pipewire_queue.put((self.pipewire_probe_function or probe)())
        except Exception as exc:
            self.pipewire_queue.put(exc)

    def poll_pipewire(self):
        if self.closed:
            return
        try:
            result = self.pipewire_queue.get_nowait()
        except queue.Empty:
            pass
        else:
            self.pipewire_busy = False
            self.apply_pipewire_snapshot(result)
            self.next_pipewire_probe = time.monotonic() + 2
        if not self.pipewire_busy and time.monotonic() >= getattr(self, 'next_pipewire_probe', 0):
            self.pipewire_busy = True
            threading.Thread(target=self.read_pipewire, daemon=True).start()
        self.pipewire_timer = self.root.after(100, self.poll_pipewire)

    def build_hardware(self, notebook):
        frame = ttk.Frame(notebook, padding=12)
        notebook.add(frame, text='EVO 16 • ALSA somente leitura')
        self.connection_text = tk.StringVar(value='● Verificando EVO 16…')
        self.connection_label = ttk.Label(frame, textvariable=self.connection_text)
        self.connection_label.pack(anchor='w')
        ttk.Label(frame, text='Valores brutos ALSA; não representam ganhos físicos em dB.').pack(anchor='w')
        self.hardware_message = tk.StringVar()
        ttk.Label(frame, textvariable=self.hardware_message, wraplength=950).pack(anchor='w', pady=8)
        area = ttk.Frame(frame)
        area.pack(fill='both', expand=True)
        self.control_tree = ttk.Treeview(area, columns=('card', 'id', 'name', 'type', 'values', 'detail'), show='headings')
        for column, title, width in [('card', 'Placa', 45), ('id', 'numid', 50),
                ('name', 'Nome ALSA', 260), ('type', 'Tipo', 80),
                ('values', 'Valores reais', 330), ('detail', 'Detalhes', 200)]:
            self.control_tree.heading(column, text=title)
            self.control_tree.column(column, width=width, stretch=False)
        vertical = ttk.Scrollbar(area, orient='vertical', command=self.control_tree.yview)
        horizontal = ttk.Scrollbar(area, orient='horizontal', command=self.control_tree.xview)
        self.control_tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.control_tree.grid(row=0, column=0, sticky='nsew')
        vertical.grid(row=0, column=1, sticky='ns')
        horizontal.grid(row=1, column=0, sticky='ew')
        area.rowconfigure(0, weight=1)
        area.columnconfigure(0, weight=1)

    def read_hardware(self):
        from .hardware import probe
        try:
            self.hardware_queue.put((self.probe_function or probe)())
        except Exception as exc:
            self.hardware_queue.put(exc)

    def apply_snapshot(self, snapshot):
        self.control_tree.delete(*self.control_tree.get_children())
        if isinstance(snapshot, Exception):
            self.connection_text.set('● Estado da EVO 16 indisponível')
            self.connection_label.configure(foreground='#e4b34c')
            self.hardware_message.set(str(snapshot))
            return
        connected = bool(snapshot.devices)
        self.connection_text.set('● EVO 16 conectada' if connected else '● EVO 16 desconectada')
        self.connection_label.configure(foreground='#55ce88' if connected else '#ed7777')
        self.hardware_message.set('; '.join(snapshot.errors) or
            (f'{len(snapshot.controls)} controles • atualização automática a cada 2 s' if connected else 'USB 2708:000a não encontrado'))
        for row in snapshot.controls:
            self.control_tree.insert('', 'end', values=(row.card, row.numid, row.name,
                row.kind, ', '.join(map(str, row.values)), row.detail))

    def poll_hardware(self):
        if self.closed:
            return
        try:
            result = self.hardware_queue.get_nowait()
        except queue.Empty:
            pass
        else:
            self.hardware_busy = False
            self.apply_snapshot(result)
            self.next_probe = time.monotonic() + 2
        if not self.hardware_busy and time.monotonic() >= getattr(self, 'next_probe', 0):
            self.hardware_busy = True
            threading.Thread(target=self.read_hardware, daemon=True).start()
        self.hardware_timer = self.root.after(100, self.poll_hardware)

    def build_mixer(self):
        for child in self.mixer.winfo_children():
            child.destroy()
        self.meters = []
        self.variables = []
        for i, channel in enumerate(self.model.channels):
            column = ttk.Frame(self.mixer, padding=5)
            column.grid(row=0, column=i, sticky='nsew')
            self.mixer.columnconfigure(i, weight=1)
            name = tk.StringVar(value=channel.name)
            entry = ttk.Entry(column, textvariable=name, width=11)
            entry.pack(fill='x', pady=5)
            def rename(event=None, index=i, var=name):
                try:
                    self.model.set_channel(index, 'name', var.get())
                except ValueError as exc:
                    self.status.set(str(exc))
                    var.set(self.model.channels[index].name)
            entry.bind('<FocusOut>', rename)
            entry.bind('<Return>', rename)
            meter = ttk.Progressbar(column, maximum=1, length=90)
            meter.pack(fill='x', pady=8)
            self.meters.append(meter)
            gain = tk.DoubleVar(value=channel.gain)
            label = ttk.Label(column, text=f'{channel.gain:+.1f} dB')
            label.pack()
            def gain_changed(value, index=i, text=label):
                self.model.set_channel(index, 'gain', float(value))
                text.configure(text=f'{float(value):+.1f} dB')
            ttk.Scale(column, from_=12, to=-60, orient='vertical', variable=gain,
                      command=gain_changed, length=180).pack(pady=6)
            ttk.Label(column, text='L   Pan   R').pack()
            pan = tk.DoubleVar(value=channel.pan)
            ttk.Scale(column, from_=-1, to=1, variable=pan,
                      command=lambda v, index=i: self.model.set_channel(index, 'pan', float(v))).pack(fill='x', pady=8)
            self.variables.extend([name, gain, pan])
            for field, title in [('mute', 'Mute'), ('solo', 'Solo'), ('phase', 'Fase Ø')]:
                var = tk.BooleanVar(value=getattr(channel, field))
                ttk.Checkbutton(column, text=title, variable=var,
                    command=lambda index=i, f=field, v=var: self.model.set_channel(index, f, v.get())).pack(anchor='w', pady=3)
                self.variables.append(var)
        master_frame = ttk.Frame(self.mixer, padding=10)
        master_frame.grid(row=1, column=0, columnspan=8, sticky='ew', pady=12)
        ttk.Label(master_frame, text='Saída estéreo • Master').pack(side='left')
        self.master_var = tk.DoubleVar(value=self.model.master)
        self.master_text = tk.StringVar(value=f'{self.model.master:.1f} dB')
        ttk.Scale(master_frame, from_=-60, to=0, variable=self.master_var,
                  command=self.set_master).pack(side='left', fill='x', expand=True, padx=15)
        ttk.Label(master_frame, textvariable=self.master_text, width=10).pack(side='left')
        self.outputs = [ttk.Progressbar(master_frame, maximum=1, length=80) for _ in range(2)]
        for output in self.outputs:
            output.pack(side='left', padx=4)

    def set_master(self, value):
        self.model.master = float(value)
        self.master_text.set(f'{float(value):.1f} dB')

    def tick(self):
        now = time.monotonic()
        for meter, value in zip(self.meters, self.model.levels(now)):
            meter['value'] = value
        for meter, value in zip(self.outputs, self.model.output_levels(now)):
            meter['value'] = value
        self.timer = self.root.after(50, self.tick)

    def pause(self):
        self.model.running = not self.model.running
        self.pause_text.set('Pausar sinais' if self.model.running else 'Retomar sinais')

    def reset(self):
        self.model = Simulator()
        self.pause_text.set('Pausar sinais')
        self.build_mixer()
        self.status.set('Padrão restaurado')

    def save(self):
        path = filedialog.asksaveasfilename(defaultextension='.json', filetypes=[('Cena JSON', '*.json')])
        if path:
            try:
                self.model.save(path)
                self.status.set('Cena salva')
            except (OSError, ValueError) as exc:
                messagebox.showerror('Erro ao salvar', str(exc))

    def load(self):
        path = filedialog.askopenfilename(filetypes=[('Cena JSON', '*.json')])
        if path:
            try:
                self.model.load(path)
                self.build_mixer()
                self.status.set('Cena carregada')
            except (OSError, ValueError, TypeError, KeyError) as exc:
                messagebox.showerror('Cena inválida', str(exc))

    def close(self):
        if hasattr(self, 'soundcraft_panel') and self.soundcraft_panel.busy:
            return
        self.closed = True
        if hasattr(self, 'phantom_panel'):
            self.phantom_panel.close()
        if hasattr(self, 'outputs_panel'):
            self.outputs_panel.close()
        if self.pipewire_timer is not None:
            self.root.after_cancel(self.pipewire_timer)
        if self.hardware_timer is not None:
            self.root.after_cancel(self.hardware_timer)
        if self.timer is not None:
            self.root.after_cancel(self.timer)
        self.root.destroy()


def main(argv=None):
    parser = argparse.ArgumentParser(description='EVOLINUX — referência de protocolo offline e simulação local')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--simulate', action='store_true', help='abrir o mixer simulado local')
    modes.add_argument('--offline', action='store_true', help='abrir a referência de protocolo offline (padrão)')
    modes.add_argument('--read-controls', action='store_true', help='abrir consultas pontuais pela ponte ABI2 somente leitura')
    modes.add_argument('--soundcraft', action='store_true', help='abrir o modo real Soundcraft — DAW THRU')
    modes.add_argument('--real', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--phantom-capture', help='abrir uma leitura JSON histórica na aba Phantom')
    args = parser.parse_args(argv)
    if args.real:
        parser.error('A GUI desta etapa funciona offline. Abra uma captura histórica para consultar dados reais.')
    root = tk.Tk()
    app = Application(root, real=args.soundcraft, phantom_capture=args.phantom_capture,
                      bridge_readonly=args.read_controls, soundcraft=args.soundcraft)
    if args.phantom_capture is None and not (args.simulate or args.read_controls or args.soundcraft):
        app.phase2_panel.frame.master.select(app.phase2_panel.frame)
    root.mainloop()
