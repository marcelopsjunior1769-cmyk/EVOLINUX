"""Inventário documental da etapa 8; sem acesso ao hardware ou executor."""
from dataclasses import dataclass


@dataclass(frozen=True)
class MappingRow:
    target: str
    logical: str
    status: str
    evidence: str


def mapping_rows():
    logical = tuple(MappingRow(f'AUX{i}', f'Posição {i} (base zero)',
        'Destino físico desconhecido',
        'Captura anterior: audio.position e channelMap; USB/ALSA: fluxo de 24 canais')
        for i in range(24))
    analog = tuple(MappingRow(f'Analógica {i}', 'AUX desconhecido',
        'Correspondência não confirmada',
        'Audient: oito saídas de linha; nomes ALSA repetidos não identificam o jack')
        for i in range(1, 9))
    phones = tuple(MappingRow(f'Fone {i}', 'AUX / mix atual desconhecido',
        'Caminho atual não confirmado',
        'Audient: Main Mix ou Cue Mix selecionável; nível independente')
        for i in (1, 2))
    digital = tuple(MappingRow(f'Óptica {i}', 'AUX desconhecido',
        'Correspondência não confirmada',
        'Audient: duas saídas ópticas; validade de clock ALSA não indica destino de reprodução')
        for i in (1, 2))
    return logical + analog + phones + digital


class MappingPanel:
    def __init__(self, notebook):
        from tkinter import ttk
        self.frame = ttk.Frame(notebook, padding=10)
        notebook.add(self.frame, text='Mapeamento físico')
        ttk.Label(self.frame, text='ETAPA 8 • inventário documental offline • nenhum teste físico executado',
                  wraplength=950).pack(anchor='w')
        ttk.Label(self.frame, text='Nenhum AUX classificado como analógico, digital ou monitor sem evidência. '
                  'Consulte docs/stage8.md para fontes, limites e procedimento pendente de autorização.',
                  wraplength=950).pack(anchor='w', pady=8)
        container = ttk.Frame(self.frame)
        container.pack(fill='both', expand=True)
        self.tree = ttk.Treeview(container, columns=('target', 'logical', 'status', 'evidence'), show='headings')
        for key, title, width in zip(self.tree['columns'],
                ('Canal / destino investigado', 'Correspondência lógica', 'Estado', 'Evidência / limite'),
                (180, 230, 240, 600)):
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, stretch=False)
        vertical = ttk.Scrollbar(container, orient='vertical', command=self.tree.yview)
        horizontal = ttk.Scrollbar(container, orient='horizontal', command=self.tree.xview)
        self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.tree.grid(row=0, column=0, sticky='nsew')
        vertical.grid(row=0, column=1, sticky='ns')
        horizontal.grid(row=1, column=0, sticky='ew')
        container.rowconfigure(0, weight=1)
        container.columnconfigure(0, weight=1)
        for row in mapping_rows():
            self.tree.insert('', 'end', values=(row.target, row.logical, row.status, row.evidence))
