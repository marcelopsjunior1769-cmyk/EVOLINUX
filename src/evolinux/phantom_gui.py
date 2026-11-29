"""Phantom status from explicit read-only queries or historical JSON imports."""
import queue
import threading
import tkinter as tk
from tkinter import filedialog, ttk

from .phantom_capture import display_time, load_capture, parse_capture


class PhantomPanel:
    def __init__(self, notebook, *, real=False, probe=None):
        self.real = real
        self.probe = probe
        self.closed = False
        self.busy = False
        self.generation = 0
        self.timer = None
        self.queue = queue.Queue()
        self.capture = None
        self.frame = ttk.Frame(notebook, padding=12)
        notebook.add(self.frame, text='Phantom / Main • leitura')
        self.origin = tk.StringVar(value='Nenhuma leitura • estado do Phantom desconhecido')
        self.identity = tk.StringVar(value='Importe um JSON gerado por read-controls.')
        ttk.Label(self.frame, textvariable=self.origin, wraplength=940).pack(anchor='w')
        ttk.Label(self.frame, textvariable=self.identity, wraplength=940).pack(anchor='w', pady=(3, 8))
        self.main_level = tk.StringVar()
        ttk.Label(self.frame, textvariable=self.main_level, wraplength=940).pack(anchor='w', pady=(0, 8))
        bar = ttk.Frame(self.frame)
        bar.pack(fill='x')
        self.import_button = ttk.Button(bar, text='Importar leitura JSON', command=self.open_capture)
        self.import_button.pack(side='left', padx=(0, 8))
        self.refresh_button = ttk.Button(bar, text='Consultar agora • somente leitura', command=self.refresh,
                                        state='normal' if real else 'disabled')
        self.refresh_button.pack(side='left')
        ttk.Label(self.frame, text='Consulta pontual, sem monitoramento contínuo. '
                  'Uma captura importada não comprova conexão atual.', wraplength=940).pack(anchor='w', pady=6)
        ttk.Label(self.frame, text='Validação de 21/11/2026: leituras repetíveis de Phantom, Vínculo e Instrument. '
                  'A comparação com o painel abrange Phantom 3 e 4. As demais leituras só têm observações em zero.',
                  wraplength=940).pack(anchor='w', pady=(0, 6))
        area = ttk.Frame(self.frame)
        area.pack(fill='both', expand=True)
        self.tree = ttk.Treeview(area, columns=('input', 'phantom', 'link', 'instrument', 'raw'),
                                 show='headings', height=8)
        for key, label, width in [('input', 'Entrada analógica', 115), ('phantom', 'Phantom 48 V', 145),
                                  ('link', 'Vínculo • leitura', 180),
                                  ('instrument', 'Instrument • leitura', 175),
                                  ('raw', 'Bytes do Phantom', 155)]:
            self.tree.heading(key, text=label)
            self.tree.column(key, width=width, minwidth=90, stretch=True)
        vertical = ttk.Scrollbar(area, command=self.tree.yview)
        horizontal = ttk.Scrollbar(area, orient='horizontal', command=self.tree.xview)
        self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.tree.grid(row=0, column=0, sticky='nsew')
        vertical.grid(row=0, column=1, sticky='ns')
        horizontal.grid(row=1, column=0, sticky='ew')
        area.rowconfigure(0, weight=1)
        area.columnconfigure(0, weight=1)
        self.details = tk.Text(self.frame, height=5, wrap='word', state='disabled')
        self.details.pack(fill='x', pady=6)
        self.tree.bind('<<TreeviewSelect>>', self.show_details)
        self.write_button = ttk.Button(self.frame, text='Ligar/desligar pelo aplicativo • bloqueado', state='disabled')
        self.write_button.pack(anchor='w')
        self.clear('Sem leitura. Os números identificam entradas analógicas; não são canais AUX de saída.')

    def text(self, message):
        self.details.configure(state='normal')
        self.details.delete('1.0', 'end')
        self.details.insert('1.0', message)
        self.details.configure(state='disabled')

    def clear(self, message):
        self.capture = None
        self.main_level.set('Main (Speaker) • Indisponível')
        self.tree.delete(*self.tree.get_children())
        for number in range(1, 9):
            self.tree.insert('', 'end', iid=str(number), values=(number, 'Desconhecido', 'Desconhecido',
                             'Desconhecido' if number <= 2 else 'Não se aplica', '—'))
        self.text(message)

    def open_capture(self):
        path = filedialog.askopenfilename(filetypes=[('Leitura EVO16', '*.json')])
        if path:
            self.load_path(path)

    def load_path(self, path):
        if self.closed:
            return
        self.generation += 1  # A previous query must never replace this imported file.
        self.clear('Abrindo captura…')
        self.origin.set('HISTÓRICO • importando arquivo; conexão atual não consultada')
        self.identity.set(str(path))
        try:
            capture = load_capture(path)
            self.apply_capture(capture, historical_path=str(path))
        except (OSError, ValueError, TypeError, UnicodeError) as exc:
            self.origin.set('HISTÓRICO • arquivo inválido; estados desconhecidos')
            self.text(str(exc))

    def apply_capture(self, capture, historical_path=None):
        self.capture = capture
        when = display_time(capture.finished)
        if historical_path is not None:
            self.origin.set(f'HISTÓRICO • coleta encerrada em {when} • conexão atual não consultada')
        else:
            self.origin.set(f'CONSULTA DIRETA • encerrada em {when} • estado daquele instante; sem monitoramento contínuo')
        self.identity.set(capture.identity)
        main = capture.main
        self.main_level.set('Main (Speaker) • ' + (
            f'Indisponível • {main.error}' if main.error else main.label))
        for number in range(1, 9):
            phantom, link = capture.get('phantom', number), capture.get('link', number)
            instrument = capture.get('instrument', number).label if number <= 2 else 'Não se aplica'
            self.tree.item(str(number), values=(number, phantom.label, link.label, instrument, phantom.raw or '—'))
        problems = [f'Entrada {r.input}, {r.control}: {r.error}' for r in capture.readings if r.error]
        self.text(('Arquivo: ' + historical_path + '\n' if historical_path else '') +
                  ('\n'.join(problems) if problems else
                   'Bytes, comprimentos e endereços conferidos. Selecione uma entrada para detalhes.\n'
                   'Os valores exibidos foram decodificados da captura. Escrita USB bloqueada.'))

    def show_details(self, event=None):
        selection = self.tree.selection()
        if not selection or self.capture is None:
            return
        number = int(selection[0])
        self.text('\n'.join(f'{row.control}: {row.label} • bytes {row.raw or "ausentes"}' +
                            (f' • {row.error}' if row.error else '')
                            for row in self.capture.readings if row.input == number))

    def refresh(self):
        if self.closed or self.busy or not self.real:
            return
        self.generation += 1
        generation = self.generation
        self.busy = True
        self.refresh_button.configure(state='disabled')
        self.clear('Lendo pela ponte existente. A consulta pode levar até cerca de 19 segundos.')
        self.origin.set('CONSULTANDO • aguardando respostas; valores anteriores removidos')
        self.identity.set('Somente leitura • nenhum módulo é carregado automaticamente')
        def worker():
            try:
                from .evo16_readonly import read_controls
                result = parse_capture((self.probe or read_controls)())
            except Exception as exc:
                result = exc
            self.queue.put((generation, result))
        threading.Thread(target=worker, daemon=True).start()
        self.timer = self.frame.after(100, self.poll)

    def poll(self):
        self.timer = None
        if self.closed:
            return
        try:
            generation, result = self.queue.get_nowait()
        except queue.Empty:
            self.timer = self.frame.after(100, self.poll)
            return
        self.busy = False
        self.refresh_button.configure(state='normal' if self.real else 'disabled')
        if generation != self.generation:
            return
        if isinstance(result, Exception):
            self.clear(str(result))
            self.origin.set('Consulta indisponível • estado desconhecido')
            self.identity.set('Nenhuma conexão confirmada por esta consulta')
        else:
            self.apply_capture(result)
        if isinstance(result, Exception) or result.errors:
            self.text(self.details.get('1.0', 'end').strip() + '\n\n'
                      'A ponte requer módulo e acesso já disponíveis. Importe o JSON da coleta feita '
                      'no terminal se a GUI não tiver acesso. Não é necessário executar a GUI como root.')

    def close(self):
        self.closed = True
        self.generation += 1
        if self.timer is not None:
            self.frame.after_cancel(self.timer)
            self.timer = None
