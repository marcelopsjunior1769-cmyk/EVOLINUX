"""Aba Saídas: simulação independente e diagnóstico lógico somente leitura."""
import math
import queue
import threading
import tkinter as tk
from tkinter import ttk
from .outputs import OutputController, read_current, plan_channels
from .channel_volumes import MAP


class OutputsPanel:
    def __init__(self, notebook, real=False):
        self.model = OutputController()
        self.real = real
        self.origin = 'CAPTURA OFFLINE • não é leitura atual'
        self.closed = False
        self.timer = None
        self.messages = queue.Queue()
        self.busy = False
        self.frame = ttk.Frame(notebook, padding=10)
        notebook.add(self.frame, text='Saídas')
        self.status = tk.StringVar(value='SIMULAÇÃO • escrita real bloqueada • mapeamentos físicos NÃO CONFIRMADOS')
        ttk.Label(self.frame, textvariable=self.status, wraplength=1000).pack(anchor='w')
        ttk.Label(self.frame, text='Faders = atenuação virtual. Nível independente por conector ainda sem validação física.').pack(anchor='w')
        links = ttk.Frame(self.frame)
        links.pack(fill='x', pady=5)
        self.links = []
        for pair in range(4):
            var = tk.BooleanVar(value=False)
            self.links.append(var)
            ttk.Checkbutton(links, text=f'Vincular {pair*2+1}–{pair*2+2}', variable=var,
                command=lambda p=pair: self.set_link(p)).pack(side='left', padx=12)
        controls = ttk.Frame(self.frame)
        controls.pack(fill='x')
        self.faders, self.labels, self.mutes = [], [], []
        self.connections = []
        for i in range(8):
            col = ttk.Frame(controls, padding=5)
            col.grid(row=0, column=i, sticky='nsew')
            controls.columnconfigure(i, weight=1)
            ttk.Label(col, text=f'Saída {i+1}').pack()
            ttk.Label(col, text='SIMULAÇÃO').pack()
            var = tk.DoubleVar(value=0)
            self.faders.append(var)
            ttk.Scale(col, from_=0, to=-60, orient='vertical', length=125, variable=var,
                command=lambda value, index=i: self.change(index, float(value))).pack()
            label = tk.StringVar()
            self.labels.append(label)
            ttk.Label(col, textvariable=label, justify='center').pack()
            mute = tk.BooleanVar(value=False)
            self.mutes.append(mute)
            ttk.Checkbutton(col, text='Mute', variable=mute,
                command=lambda index=i: self.change(index, mute=self.mutes[index].get())).pack()
            connection = tk.StringVar(value='Conexão: offline\nPW: não confirmado')
            self.connections.append(connection)
            ttk.Label(col, textvariable=connection, justify='center').pack()
        phones = ttk.LabelFrame(self.frame, text='Fones • seção separada', padding=5)
        phones.pack(fill='x', pady=5)
        ttk.Label(phones, text='Fone 1: roteamento NÃO CONFIRMADO     |     Fone 2: roteamento NÃO CONFIRMADO').pack(anchor='w')
        bar = ttk.Frame(self.frame)
        bar.pack(fill='x')
        ttk.Button(bar, text='Ler valores atuais (somente leitura)', command=self.refresh,
                   state='normal' if real else 'disabled').pack(side='left')
        ttk.Label(bar, text='Prévia lógica explícita:').pack(side='left', padx=5)
        self.logical = tk.StringVar(value=MAP[0])
        ttk.Combobox(bar, values=MAP, textvariable=self.logical, state='readonly', width=8).pack(side='left')
        ttk.Button(bar, text='Simular −3 dB', command=self.reduce).pack(side='left', padx=5)
        ttk.Button(bar, text='Restaurar prévia', command=self.restore).pack(side='left')
        self.write_button = ttk.Button(bar, text='Escrita bloqueada', state='disabled')
        self.write_button.pack(side='left', padx=5)
        self.reading = tk.StringVar(value='Sem leitura atual. A captura anterior aparece na aba “24 canais • captura offline”.')
        ttk.Label(self.frame, textvariable=self.reading, wraplength=1000).pack(anchor='w')
        self.tree = ttk.Treeview(self.frame, columns=('logical', 'channel', 'soft', 'after'), show='headings', height=5)
        for key, title in zip(self.tree['columns'], ('Canal lógico (sem destino físico)', 'channelVolumes / dB', 'softVolumes / dB', 'Prévia channelVolumes')):
            self.tree.heading(key, text=title)
        scroll = ttk.Scrollbar(self.frame, command=self.tree.yview)
        scroll.pack(side='right', fill='y')
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(fill='both', expand=True)
        self.render()
        if real:
            self.refresh()
        else:
            from pathlib import Path
            from .channel_volumes import parse_capture
            path = Path(__file__).resolve().parents[2] / 'docs' / 'pipewire-volumes-reais.txt'
            try:
                self.model.update(parse_capture(path.read_text(encoding='utf-8')))
            except (OSError, ValueError, UnicodeError) as exc:
                self.model.update(error=str(exc))
            self.draw()

    def set_link(self, pair):
        # Ativar um vínculo não modifica valores nem sincroniza canais.
        self.model.links[pair] = self.links[pair].get()

    def change(self, index, db=None, mute=None):
        self.model.simulate(index, db, mute)
        self.render()

    def render(self):
        for i in range(8):
            db = self.model.levels[i]
            self.faders[i].set(db)
            self.mutes[i].set(self.model.mutes[i])
            linear = 0 if self.model.mutes[i] else 10 ** (db / 20)
            self.labels[i].set(f'{"−∞" if linear == 0 else f"{db:.1f}"} dB\nLinear {linear:.6f}')

    def refresh(self):
        if self.busy or self.closed or not self.real:
            return
        self.busy = True
        self.model.update(error='Atualizando leitura; planos invalidados', state='reading')
        self.draw()
        def worker():
            from .pipewire import probe
            try:
                result = read_current(probe())
            except Exception as exc:
                result = exc
            self.messages.put(result)
        threading.Thread(target=worker, daemon=True).start()
        self.timer = self.frame.after(100, self.poll)

    def poll(self):
        self.timer = None
        if self.closed:
            return
        try:
            result = self.messages.get_nowait()
        except queue.Empty:
            self.timer = self.frame.after(100, self.poll)
            return
        self.busy = False
        if isinstance(result, Exception):
            self.model.update(error=result)
        else:
            self.origin = 'LEITURA REAL pontual'
            self.model.update(result)
        self.draw()

    def draw(self):
        self.tree.delete(*self.tree.get_children())
        c = self.model.capture
        connected = c is not None and self.origin == 'LEITURA REAL pontual'
        messages = {
            'disconnected': 'EVO 16 desconectada\nPW: acessível; EVO ausente',
            'inaccessible': 'Conexão EVO: indeterminada\nPipeWire inacessível',
            'observed': 'EVO observada no PipeWire\nValores: leitura indisponível',
            'reading': 'Consultando PipeWire…',
            'unread': 'Sem leitura atual',
        }
        message = ('EVO conectada ao PipeWire\nMapeamento físico NÃO CONFIRMADO' if connected
                   else ('CAPTURA OFFLINE\nConexão atual não consultada' if c is not None
                         else messages.get(self.model.state, 'Sem leitura atual')))
        for connection in self.connections:
            connection.set(message)
        self.status.set(('LEITURA REAL • PipeWire confirmado' if connected else message.replace('\n', ' • '))
                        + ' • faders virtuais • escrita bloqueada • mapeamentos físicos NÃO CONFIRMADOS')
        if c is None:
            self.reading.set('Leitura indisponível • ' + self.model.error)
            return
        p = dict(c.identity)
        self.reading.set(f'{self.origin} • nó {p["object.id"]} / sessão {p["object.serial"]} • '
                         'destinos físicos NÃO CONFIRMADOS • valores brutos dos vetores; dB não comprova amplitude audível')
        def display(v):
            return f'{v} / {"−∞" if v == 0 else f"{20 * math.log10(float(v)):.2f}"} dB'
        for i, name in enumerate(c.channel_map):
            after = self.model.plan.after.channel_volumes[i] if self.model.plan else None
            self.tree.insert('', 'end', values=(name, display(c.channel_volumes[i]),
                display(c.soft_volumes[i]), str(after) if after is not None else '—'))

    def reduce(self):
        if self.model.capture is None:
            return
        self.model.plan = plan_channels(self.model.capture, (MAP.index(self.logical.get()),))
        self.model.plan.comparison()
        self.draw()
        self.reading.set('SIMULAÇÃO −3 dB no canal lógico escolhido • outros 23 valores e zeros preservados • nenhuma escrita')

    def restore(self):
        if self.model.plan:
            # Estado posterior virtual, nunca restauração do hardware.
            self.model.capture = self.model.plan.restore(self.model.plan.after)
            self.model.plan = None
            self.draw()

    def close(self):
        self.closed = True
        if self.timer is not None:
            self.frame.after_cancel(self.timer)
            self.timer = None
