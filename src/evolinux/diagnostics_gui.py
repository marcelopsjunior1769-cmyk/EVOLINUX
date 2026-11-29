"""Apresentação de evidências importadas; nenhuma ação de áudio ou hardware."""
import json
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, ttk
from tkinter.scrolledtext import ScrolledText

from .mixer_diagnostics import load_mixer_diagnostic
from .route_capture import load_route_capture


EXAMPLES = Path(__file__).resolve().parents[2] / 'docs/stage10-evidence'


def _set_text(widget, text):
    widget.configure(state='normal')
    widget.delete('1.0', 'end')
    widget.insert('1.0', text)
    widget.configure(state='disabled')


def _table(parent, columns, headings, widths):
    frame = ttk.Frame(parent)
    frame.grid(row=0, column=0, sticky='nsew', pady=4)
    tree = ttk.Treeview(frame, columns=columns, show='headings', height=9)
    for column, heading, width in zip(columns, headings, widths):
        tree.heading(column, text=heading)
        tree.column(column, width=width, minwidth=55, stretch=False)
    vertical = ttk.Scrollbar(frame, orient='vertical', command=tree.yview)
    horizontal = ttk.Scrollbar(frame, orient='horizontal', command=tree.xview)
    tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    tree.grid(row=0, column=0, sticky='nsew')
    vertical.grid(row=0, column=1, sticky='ns')
    horizontal.grid(row=1, column=0, sticky='ew')
    frame.columnconfigure(0, weight=1)
    frame.rowconfigure(0, weight=1)
    return tree


def _data_area(parent):
    frame = ttk.Frame(parent)
    frame.pack(fill='both', expand=True)
    frame.columnconfigure(0, weight=1)
    # Mesmo em uma janela pequena, tabela e explicação permanecem acessíveis.
    frame.rowconfigure(0, weight=3, uniform='sections')
    frame.rowconfigure(1, weight=2, uniform='sections')
    return frame


class DiagnosticsPanel:
    def __init__(self, notebook):
        self.mixer = None
        self.route = None
        self.mixer_error = ''
        self.route_error = ''
        self.frame = ttk.Frame(notebook, padding=8)
        notebook.add(self.frame, text='4 • Mixer e teste registrado')
        ttk.Label(self.frame, text='HISTÓRICO • Conexão atual não consultada • Reprodução e escrita bloqueadas',
                  wraplength=940).pack(anchor='w')
        bar = ttk.Frame(self.frame)
        bar.pack(fill='x', pady=5)
        for label, callback in [('Importar ALSA/USB…', self.import_mixer),
                                ('Importar rota gravada…', self.import_route),
                                ('Abrir exemplos enviados', self.load_examples),
                                ('Exportar diagnóstico…', self.export)]:
            ttk.Button(bar, text=label, command=callback).pack(side='left', padx=(0, 5))
        self.summary = tk.StringVar()
        ttk.Label(self.frame, textvariable=self.summary, wraplength=940).pack(anchor='w', pady=(0, 4))
        self.tabs = ttk.Notebook(self.frame)
        self.tabs.pack(fill='both', expand=True)
        mixer_frame = ttk.Frame(self.tabs, padding=5)
        route_frame = ttk.Frame(self.tabs, padding=5)
        pending_frame = ttk.Frame(self.tabs, padding=5)
        self.tabs.add(mixer_frame, text='Controles internos')
        self.tabs.add(route_frame, text='Ligações do teste')
        self.tabs.add(pending_frame, text='O que falta')
        ttk.Label(mixer_frame, text='Unidades 60/61 são mixers internos. Índices ALSA não identificam conectores.',
                  wraplength=920).pack(anchor='w')
        mixer_data = _data_area(mixer_frame)
        self.mixer_tree = _table(mixer_data, ('unit', 'index', 'numid', 'values', 'scale', 'meaning'),
            ('Unidade USB', 'Índice ALSA', 'numid histórico', 'Valores ALSA', 'Escala do driver', 'Interpretação'),
            (90, 90, 110, 160, 150, 330))
        self.mixer_text = ScrolledText(mixer_data, wrap='word', height=7)
        self.mixer_text.grid(row=1, column=0, sticky='nsew')
        ttk.Label(route_frame, text='Ligações observadas no grafo; não são medições de sinal nas saídas da EVO.',
                  wraplength=920).pack(anchor='w')
        route_data = _data_area(route_frame)
        self.route_tree = _table(route_data, ('channel', 'destination', 'state'),
            ('Canal lógico', 'Destino registrado', 'Estado no trecho'), (100, 590, 200))
        self.route_text = ScrolledText(route_data, wrap='word', height=7)
        self.route_text.grid(row=1, column=0, sticky='nsew')
        self.pending_text = ScrolledText(pending_frame, wrap='word', height=18)
        self.pending_text.pack(fill='both', expand=True)
        self.render()

    def load_mixer(self, directory):
        self.mixer, self.mixer_error = None, ''
        try:
            self.mixer = load_mixer_diagnostic(directory)
        except (OSError, ValueError) as exc:
            self.mixer_error = f'Importação ALSA/USB recusada: {exc}'
        self.render()

    def load_route(self, path):
        self.route, self.route_error = None, ''
        try:
            # Apenas arquivo irmão conhecido; caminhos contidos no log nunca são abertos.
            log = Path(path).with_name('reproducao.txt')
            self.route = load_route_capture(path, log if log.is_file() else None)
        except (OSError, ValueError) as exc:
            self.route_error = f'Importação da rota recusada: {exc}'
        self.render()

    def import_mixer(self):
        directory = filedialog.askdirectory(title='Pasta com evo-alsa-controles.txt, evo-usbmixer.txt e evo-usb-descritores.txt')
        if directory:
            self.load_mixer(directory)
            self.tabs.select(0)

    def import_route(self):
        path = filedialog.askopenfilename(title='Registro histórico pw-dump -m (conexoes.txt)',
                                         filetypes=[('Registro de eventos', '*.txt *.json'), ('Todos', '*')])
        if path:
            self.load_route(path)
            self.tabs.select(1)

    def load_examples(self):
        self.load_mixer(EXAMPLES)
        self.load_route(EXAMPLES / 'conexoes.txt')
        self.tabs.select(2)

    def render(self):
        self.mixer_tree.delete(*self.mixer_tree.get_children())
        self.route_tree.delete(*self.route_tree.get_children())
        if self.mixer:
            for row in self.mixer.rows:
                self.mixer_tree.insert('', 'end', values=(row.unit, row.index, row.numid,
                    ', '.join(map(str, row.values)), f'{row.minimum_db:g} a {row.maximum_db:g} dB', row.interpretation))
        if self.route:
            for row in self.route.rows:
                destination = '; '.join(link['destination'] for link in row['links']) or 'Sem ligação registrada'
                state = 'Ativa e correspondente' if row['matching_active'] else 'Não confirmada'
                self.route_tree.insert('', 'end', values=(row['channel'], destination, state))
        _set_text(self.mixer_text, self.mixer.report() if self.mixer else self.mixer_error or
                  'Importe a pasta contendo as três capturas ALSA/USB, ou abra os exemplos históricos enviados.')
        _set_text(self.route_text, self.route.report() if self.route else self.route_error or
                  'Importe conexoes.txt. Se reproducao.txt estiver na mesma pasta, seus campos serão comparados.')
        mixer_state = 'Mixer interno: captura importada' if self.mixer else 'Mixer interno: sem captura válida'
        route_state = ('24 ligações verificadas no registro' if self.route.confirmed else 'registro sem confirmação integral') if self.route else 'sem registro de rota válido'
        self.summary.set(('ALSA/USB: importado' if self.mixer else 'ALSA/USB: sem captura') +
                         ' • Rota: ' + route_state + ' • Físico: NÃO CONFIRMADO')
        pending = ['O QUE JÁ TEMOS', mixer_state + '.', 'Rota lógica: ' + route_state + '.',
                   'Estes estados são históricos e não indicam que a EVO esteja conectada agora.',
                   '', 'O QUE FALTA PARA CONTROLAR AS SAÍDAS',
                   '1. Validar quais fontes e destinos os controles internos representam e se atuam no firmware.',
                   '2. Obter medição observável em cada saída física, com contexto, isolamento e repetição.',
                   '3. Implementar e validar um executor real em uma etapa própria.',
                   '', 'O aplicativo atual importa evidências e prepara uma prévia. Os faders continuam simulados.',
                   'Importações não preenchem o checklist, não confirmam registros manuais e não liberam reprodução ou escrita.']
        if self.mixer:
            pending += ['', f'Na captura ALSA, {sum(r.at_minimum for r in self.mixer.rows)}/48 controles estão no mínimo da escala do driver (−127 dB).',
                        'É uma pista para investigação; não comprova a causa do silêncio nem a rota interna atual.']
        if self.route and self.route.concurrent_links:
            pending += ['', f'O trecho contém {len(self.route.concurrent_links)} outras ligações chegando à EVO; revisar fontes concorrentes antes de outro ensaio.']
        _set_text(self.pending_text, '\n'.join(pending))

    def document(self):
        return {'schema': 1, 'historical': True, 'live_connection_checked': False,
                'physical_mapping_confirmed': False, 'real_control_enabled': False,
                'mixer': self.mixer.to_dict() if self.mixer else None,
                'route': self.route.to_dict() if self.route else None,
                'errors': [e for e in (self.mixer_error, self.route_error) if e]}

    def export(self):
        path = filedialog.asksaveasfilename(defaultextension='.json', initialfile='evolinux-diagnostico-historico.json')
        if not path:
            return
        try:
            Path(path).write_text(json.dumps(self.document(), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            self.summary.set('Diagnóstico histórico exportado. Reprodução, escrita e mapeamentos físicos continuam bloqueados.')
        except OSError as exc:
            self.summary.set(f'Falha ao exportar: {exc}')
