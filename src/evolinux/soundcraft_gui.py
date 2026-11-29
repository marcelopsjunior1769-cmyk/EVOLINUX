"""Controles reais de linha da Soundcraft na GUI Tkinter."""
from queue import Empty, Queue
import subprocess
from threading import Thread
import tkinter as tk
from tkinter import messagebox, ttk

from .soundcraft import CHANNELS, Session, source


class SoundcraftPanel:
    def __init__(self, notebook):
        self.frame = ttk.Frame(notebook, padding=10)
        notebook.add(self.frame, text='Soundcraft — DAW THRU')
        self.session = Session()
        self.result = Queue()
        self.busy = False
        self.current = None
        self.status = tk.StringVar(value='Consulte a EVO 16 antes de configurar as saídas.')
        self.level = tk.StringVar()
        self.table = ttk.Treeview(self.frame, columns=('out', 'route', 'volume'),
                                  show='headings', height=8, selectmode='browse')
        for col, name, width in (('out', 'Saída / canal', 135), ('route', 'Rota USB atual', 225),
                                 ('volume', 'Volume PipeWire (linear)', 175)):
            self.table.heading(col, text=name)
            self.table.column(col, width=width, anchor='center')
        self.table.pack(fill='x')
        self.table.bind('<<TreeviewSelect>>', self.select)
        controls = ttk.Frame(self.frame)
        controls.pack(fill='x', pady=(8, 3))
        ttk.Button(controls, text='Consultar', command=lambda: self.run()).pack(side='left')
        self.actions = []
        for label, command in (
            ('DAW THRU na saída', lambda: self.configure(False)),
            ('Rota original da saída', lambda: self.configure(False, original=True)),
            ('DAW THRU nas oito', lambda: self.configure(True)),
            ('Restaurar sessão', self.restore),
        ):
            self.button(controls, label, command)
        volume = ttk.Frame(self.frame)
        volume.pack(fill='x', pady=4)
        ttk.Label(volume, text='Volume da saída selecionada (0–1)').pack(side='left')
        ttk.Entry(volume, textvariable=self.level, width=8).pack(side='left', padx=6)
        self.button(volume, 'Aplicar volume', self.volume)
        ttk.Label(self.frame, textvariable=self.status, wraplength=740,
                  justify='left').pack(fill='x', pady=4)

    def button(self, parent, text, command):
        button = ttk.Button(parent, text=text, command=command)
        button.pack(side='left', padx=(4, 0))
        button.state(['disabled'])
        self.actions.append(button)

    def selected(self):
        selection = self.table.selection()
        return int(selection[0]) if selection else None

    def select(self, event=None):
        jack = self.selected()
        if self.current and self.current[1] and jack:
            self.level.set(f"{self.current[1]['props']['channelVolumes'][jack - 1]:.6f}")

    def confirm(self, text):
        return messagebox.askyesno(
            'Autorizar alteração real',
            text + '\n\nFeche a monitoração da Soundcraft e desconecte a reprodução da EVO 16.',
            parent=self.frame, default='no')

    def configure(self, all_outputs, *, original=False):
        jack = self.selected()
        if not self.current or not (all_outputs or jack):
            self.status.set('Selecione uma saída na tabela.')
            return
        routes, _, _, identity, _ = self.current
        targets = tuple(range(1, 9)) if all_outputs else (jack,)
        text = (f'Restaurar a rota original da saída {jack}?' if original else
                f'Aplicar DAW THRU às saídas {", ".join(map(str, targets))}?')
        if self.confirm(text):
            self.run(lambda: self.session.configure(identity, routes, targets, original=original))

    def volume(self):
        jack = self.selected()
        if not jack or not self.current or not self.current[1]:
            self.status.set('Selecione uma saída com volume PipeWire disponível.')
            return
        try:
            level = round(float(self.level.get().replace(',', '.')), 6)
            if not 0 <= level <= 1:
                raise ValueError
        except ValueError:
            self.status.set('Informe um volume linear entre 0 e 1.')
            return
        routes, pw, _, identity, _ = self.current
        if self.confirm(f'Aplicar volume {level:g} ao canal {CHANNELS[jack - 1]}?'):
            self.run(lambda: self.session.volume(identity, routes, pw, jack, level))

    def restore(self):
        if self.confirm('Restaurar as rotas USB e os volumes PipeWire originais da sessão?'):
            self.run(self.session.restore)

    def run(self, operation=None):
        if self.busy:
            return
        self.busy = True
        self.status.set('Consultando a EVO 16 e o PipeWire…')
        for button in self.actions:
            button.state(['disabled'])

        def worker():
            try:
                if operation is not None:
                    operation()
                self.result.put((self.session.snapshot(), None))
            except subprocess.CalledProcessError as exc:
                self.result.put((None, (exc.stderr or str(exc)).strip()))
            except (OSError, ValueError, RuntimeError, KeyError, TypeError,
                    subprocess.SubprocessError) as exc:
                self.result.put((None, str(exc)))

        Thread(target=worker, daemon=True).start()
        self.frame.after(75, self.poll)

    def poll(self):
        try:
            self.current, error = self.result.get_nowait()
        except Empty:
            self.frame.after(75, self.poll)
            return
        self.busy = False
        jack = self.selected()
        self.table.delete(*self.table.get_children())
        if error:
            self.status.set(f'{error}\nBackup da sessão: {self.session.path}')
            return
        routes, pw, backup, _, pw_error = self.current
        for index, value in enumerate(routes):
            level = f"{pw['props']['channelVolumes'][index]:.6f}" if pw else '—'
            self.table.insert('', 'end', iid=str(index + 1),
                              values=(f'{index + 1} / {CHANNELS[index]}',
                                      f'{source(index, value)} (0x{value:02x})', level))
        if jack:
            self.table.selection_set(str(jack))
            self.select()
        ready = pw and (backup is None or backup['pending'] is None)
        for button in (self.actions[0], self.actions[2], self.actions[4]):
            if ready:
                button.state(['!disabled'])
        if backup is not None:
            self.actions[3].state(['!disabled'])
            if ready:
                self.actions[1].state(['!disabled'])
        status = 'Roteamento confirmado por duas leituras USB.'
        if backup is not None:
            status += f' Backup: {self.session.path}'
        if backup and backup['pending'] is not None:
            status += '\nEscrita interrompida. Use Restaurar sessão.'
        if pw_error:
            status += f'\nPipeWire: {pw_error}'
        self.status.set(status)
