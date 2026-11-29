"""Browse the Windows evidence and import a Linux bridge snapshot offline."""
import tkinter as tk
from tkinter import filedialog, ttk

from .evo16_protocol import MAIN_PANEL_CONFIRMED
from .phase2 import BUSES, destinations, load_map
from .phantom_capture import load_main_capture


class Phase2Panel:
    def __init__(self, notebook):
        self.frame = ttk.Frame(notebook, padding=10)
        notebook.add(self.frame, text='Protocolo EVO 16')
        ttk.Label(self.frame, text='Referência offline • USB 2708:000a • bcdDevice 0130').pack(anchor='w')
        tabs = ttk.Notebook(self.frame)
        tabs.pack(fill='both', expand=True, pady=6)

        mix = ttk.Frame(tabs)
        tabs.add(mix, text='Mixer')
        audit = load_map('evidence_audit')
        bus_tabs = ttk.Notebook(mix)
        bus_tabs.pack(fill='both', expand=True)
        self.mix_tables = {}
        for bus in BUSES:
            rows = []
            for cell in audit['mixer_cells']:
                name, side = cell['bus_slot'].rsplit(' ', 1)
                if name == bus:
                    status = ('Confirmado isoladamente' if cell['status'] == 'confirmed_isolated'
                              else 'Candidato • endereço observado em lote')
                    rows.append((cell['label'], side, cell['wIndex'], cell['wValue'], status))
            self.mix_tables[bus] = self.table(bus_tabs, bus, (
                ('Entrada', 140), ('L/R', 50), ('wIndex', 80), ('wValue', 80), ('Evidência', 300)), rows)

        outputs = list(destinations())
        self.output_table = self.table(tabs, 'Saídas', (
            ('Destino lógico', 220), ('wValue L/R', 150), ('Identificação', 290)),
            (row[1:] for row in outputs),
            'Mapeamento físico e ordem das portas ALSA, PipeWire e Ardour pendentes. '
            'ADAT tem oito canais por porta na referência de 44,1/48 kHz.')
        names = {key: name for key, name, _, _ in outputs}
        routes = []
        for row in audit['routes']:
            confirmed = row['status'] == 'confirmed_logical'
            payload = row['observed_payload'] if confirmed else row['expected_payload']
            pcm = row['usb_playback_channels']
            channels = ' / '.join(map(str, pcm)) if pcm else '—'
            routes.append((names[row['page'], row['row']], row['source'], ' / '.join(payload),
                           channels, 'Confirmada logicamente' if confirmed else 'Candidata • bytes previstos'))
        self.route_table = self.table(tabs, 'Rotas', (
            ('Destino', 155), ('Fonte', 100), ('Bytes L/R', 95), ('USB DAW L/R', 105), ('Evidência', 220)),
            routes, 'Combinações históricas • canais USB DAW THRU numerados a partir de 1.')

        controls = ttk.Frame(tabs, padding=8)
        tabs.add(controls, text='Controles')
        controls_tabs = ttk.Notebook(controls)
        controls_tabs.pack(fill='both', expand=True)
        self.table(controls_tabs, 'Evidência', (('Controle', 185), ('Classificação e alcance', 480)), (
            ('Fader', 'Confirmado • PC1 nos cinco mixes, Mic 1–8 e Digi 1–2 no Main'),
            ('Pan', 'Confirmado • centro e extremos de PC1. Quantização pendente'),
            ('Mute', 'Confirmado • PC1'),
            ('Solo', 'Candidato • lote de PC1. Controle independente pendente'),
            ('Nível Dim / ALT trim', 'Confirmados • valores do aplicativo Windows'),
            ('Chaves Dim / Cut', 'Candidatas • payload 00. Ativação e efeito pendentes'),
            ('Main (Speaker)', MAIN_PANEL_CONFIRMED),
            ('Phantom 3 e 4', 'Leitura correlacionada com o painel em 09/11 • ambos em 0 em 21/11'),
            ('Phantom 1–2 e 5–8', 'Leitura repetível em 21/11 • somente estado 0 observado'),
            ('Vínculo 1–8', 'Leitura repetível em 21/11 • somente estado 0 observado'),
            ('Instrument 1–2', 'Leitura repetível em 21/11 • somente flags 0 observadas'),
            ('Níveis analógicos e fones', 'Não validados • associação com conectores e nível independente'),
            ('Mono / seleção ALT', 'Não validados • função do seletor em aberto'),
            ('Leituras periódicas', 'Endereços observados • semântica de CUR/MEM não validada'),
            ('Persistência', 'Não validada'),
        ), 'Validação Linux ABI2 de 21/11/2026 • 19 consultas repetíveis em duas passagens. '
           'Calibração elétrica de Main e nível por conector pendentes. Escrita USB bloqueada.')
        bridge = ttk.Frame(controls_tabs, padding=8)
        controls_tabs.add(bridge, text='Captura Linux')
        ttk.Button(bridge, text='Abrir captura ABI2 ou ensaio Main', command=self.open_capture).pack(anchor='w')
        self.capture_text = tk.StringVar(value='Nenhuma captura ou ensaio Main carregado.')
        ttk.Label(bridge, textvariable=self.capture_text, wraplength=650, justify='left').pack(anchor='w', pady=8)

    @staticmethod
    def table(notebook, title, columns, rows, detail=None):
        frame = ttk.Frame(notebook, padding=5)
        notebook.add(frame, text=title)
        if detail:
            ttk.Label(frame, text=detail, wraplength=700).pack(anchor='w', pady=(0, 5))
        headings = tuple(label for label, _ in columns)
        tree = ttk.Treeview(frame, columns=headings, show='headings')
        for label, width in columns:
            tree.heading(label, text=label)
            tree.column(label, width=width)
        scroll = ttk.Scrollbar(frame, orient='vertical', command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        tree.pack(fill='both', expand=True)
        for row in rows:
            tree.insert('', 'end', values=row)
        return tree

    def open_capture(self):
        path = filedialog.askopenfilename(filetypes=[('Captura JSON', '*.json')])
        if path:
            self.load_path(path)

    def load_path(self, path):
        try:
            self.capture_text.set(load_main_capture(path))
        except (OSError, ValueError) as exc:
            self.capture_text.set(f'Captura indisponível • {exc}')
