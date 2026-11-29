"""Preparação offline: arquivos e registros locais, sem transporte de áudio."""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import wave

CHANNELS = tuple(f'AUX{i}' for i in range(24))
SAFETY = ('Monitores desconectados', 'Amplificadores desconectados',
          'Fones desconectados', 'Matriz atual documentada sem alteração')
RETURN_SAFETY = ('Phantom desligado na entrada de retorno',
                 'Monitoração direta e retorno por software desativados')
CONTEXT = ('operador', 'equipamento', 'identidade', 'perfil', 'taxa', 'matriz',
           'medicao', 'isolamento', 'repeticao')


def write_tone(path):
    """WAV PCM24, 24 canais, AUX0 candidato; pico <= −60 dBFS; não reproduz."""
    path = Path(path)
    metadata_path = path.with_suffix(path.suffix + '.json')
    if metadata_path.exists():
        raise FileExistsError(f'Metadados já existem: {metadata_path}')
    rate, frames, ramp = 48000, 48000, 480
    data = bytearray()
    for n in range(frames):
        envelope = min(1.0, n / ramp, (frames - 1 - n) / ramp)
        value = round(int((2**23 - 1) * 0.001) * envelope * math.sin(2 * math.pi * 1000 * n / rate))
        data.extend(value.to_bytes(3, 'little', signed=True))
        data.extend(bytes(23 * 3))
    # Não sobrescrever artefatos anteriores.
    with path.open('xb') as stream:
        with wave.open(stream, 'wb') as wav:
            wav.setnchannels(24)
            wav.setsampwidth(3)
            wav.setframerate(rate)
            wav.writeframes(data)
    metadata = {'schema': 1, 'purpose': 'PREPARAÇÃO; NÃO REPRODUZIDO',
                'candidate': 'AUX0', 'physical_target': 'Analógica 1 NÃO CONFIRMADA',
                'channel_order': CHANNELS, 'peak_dbfs': -60, 'frequency_hz': 1000,
                'duration_seconds': 1, 'ramp_ms': 10, 'sample_rate': rate,
                'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                'warning': 'WAV não vincula AUX ao sink. Proibido downmix, normalização ou reprodução nesta etapa.'}
    with metadata_path.open('x', encoding='utf-8') as stream:
        stream.write(json.dumps(metadata, ensure_ascii=False, indent=2) + '\n')
    return metadata


@dataclass(frozen=True)
class Observation:
    timestamp: str
    output: int
    candidate: str
    source: str
    result: str
    context: dict
    checks: tuple
    line_return: bool
    confirmed: bool = False


class Identification:
    """Registros não são importados por OutputController; execução sempre bloqueada."""
    def __init__(self):
        self.records = []

    def record(self, output, candidate, source, result, context, checks, line_return=False):
        if type(output) is not int or not 1 <= output <= 8 or candidate not in CHANNELS:
            raise ValueError('Saída ou candidato inválido')
        if source not in ('simulado', 'observação manual') or result not in ('presente', 'ausente', 'inconclusivo'):
            raise ValueError('Origem ou resultado inválido')
        required = SAFETY + (RETURN_SAFETY if line_return else ())
        if not all(c in checks for c in required):
            raise ValueError('Confirmações de segurança incompletas')
        if not all(isinstance(context.get(k), str) and context[k].strip() for k in CONTEXT):
            raise ValueError('Preencha contexto, medição, isolamento e repetição')
        row = Observation(datetime.now(timezone.utc).isoformat(), output, candidate,
                          source, result, dict(context), tuple(checks), bool(line_return))
        self.records.append(row)
        return row

    def confirm(self, index):
        from dataclasses import replace
        row = self.records[index]
        if row.result != 'presente':
            raise ValueError('Ausência ou resultado inconclusivo não confirma associação')
        # Confirmação documental, limitada ao contexto; nunca libera controle real.
        self.records[index] = replace(row, confirmed=True)
        return self.records[index]

    def export(self, path):
        Path(path).write_text(json.dumps({'schema': 1, 'real_control_enabled': False,
            'records': [asdict(r) for r in self.records]}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    def execute(self, *args, **kwargs):
        raise PermissionError('Etapa 9: reprodução e escrita indisponíveis, inclusive com autorização')


class IdentificationPanel:
    def __init__(self, notebook):
        import tkinter as tk
        from tkinter import ttk
        self.model = Identification()
        self.frame = ttk.Frame(notebook, padding=10)
        notebook.add(self.frame, text='Identificar saídas • offline')
        ttk.Label(self.frame, text='IDENTIFICAÇÃO OFFLINE • AUX0 é candidato, não saída 1. '
                  'Não há reprodução nem escrita. Registros não liberam controle real.', wraplength=990).pack(anchor='w')
        tabs = ttk.Notebook(self.frame)
        tabs.pack(fill='both', expand=True)
        setup = ttk.Frame(tabs, padding=8)
        evidence = ttk.Frame(tabs, padding=8)
        tabs.add(setup, text='1 • Preparação e segurança')
        tabs.add(evidence, text='2 • Evidências e confirmação')
        capture_tab = ttk.Frame(tabs, padding=8)
        tabs.add(capture_tab, text='3 • Captura PipeWire e prévia AUX0')
        ttk.Label(capture_tab, text='Arquivo histórico somente. Importar não detecta conexão ao vivo, '
                  'não confirma conectores e não libera reprodução.', wraplength=950).pack(anchor='w')
        ttk.Button(capture_tab, text='Importar captura JSON do PipeWire',
                   command=self.import_capture).pack(anchor='w', pady=6)
        from tkinter.scrolledtext import ScrolledText
        self.capture_text = ScrolledText(capture_tab, wrap='word', height=24)
        self.capture_text.pack(fill='both', expand=True)
        self.capture_text.insert('1.0', 'Nenhuma captura importada. Conexão ao vivo não consultada nesta aba.')
        self.capture_text.configure(state='disabled')
        self.capture = None
        from .diagnostics_gui import DiagnosticsPanel
        self.diagnostics_panel = DiagnosticsPanel(tabs)
        ttk.Label(setup, text='Main Mix: mix principal. Cue A–D: quatro mixes com trims próprios.\n'
                  'DAW THRU: passagem direta, desvia controles de volume; nunca selecionado pelo assistente.\n'
                  'Matriz atual: desconhecida. ALSA/PipeWire não comprovam a seleção interna.\n'
                  'Procedimento e equipamentos: docs/stage9.md', wraplength=960).pack(anchor='w', pady=8)
        self.line_return = tk.BooleanVar(value=False)
        ttk.Checkbutton(setup, text='Procedimento com retorno a uma entrada de linha', variable=self.line_return).pack(anchor='w')
        self.checks = {}
        for label in SAFETY + RETURN_SAFETY:
            var = tk.BooleanVar(value=False)
            self.checks[label] = var
            ttk.Checkbutton(setup, text=label, variable=var).pack(anchor='w', pady=3)
        ttk.Label(setup, text='Para ensaio simulado, as marcações são hipotéticas. Antes de teste futuro, '
                  'conferir fisicamente tudo novamente. Se Phantom ou monitoramento não puderem ser '
                  'verificados sem alteração, interromper. Nenhum ajuste será feito aqui.', wraplength=950).pack(anchor='w', pady=8)
        ttk.Button(setup, text='Salvar WAV local −60 dBFS (não reproduzir)', command=self.save_tone).pack(anchor='w')
        self.real_button = ttk.Button(setup, text='Reprodução / controle real indisponíveis', state='disabled')
        self.real_button.pack(anchor='w', pady=8)
        bar = ttk.Frame(evidence)
        bar.pack(fill='x')
        self.output = tk.StringVar(value='1')
        self.candidate = tk.StringVar(value='AUX0')
        self.source = tk.StringVar(value='simulado')
        self.result = tk.StringVar(value='inconclusivo')
        for label, var, values in [('Saída', self.output, tuple(str(i) for i in range(1, 9))),
                ('Candidato', self.candidate, CHANNELS), ('Origem', self.source, ('simulado', 'observação manual')),
                ('Resultado', self.result, ('presente', 'ausente', 'inconclusivo'))]:
            ttk.Label(bar, text=label).pack(side='left', padx=3)
            ttk.Combobox(bar, textvariable=var, values=values, state='readonly', width=18).pack(side='left')
        self.context = {}
        for i, key in enumerate(CONTEXT):
            row = ttk.Frame(evidence)
            row.pack(fill='x', pady=1)
            ttk.Label(row, text=key.capitalize(), width=14).pack(side='left')
            var = tk.StringVar()
            self.context[key] = var
            ttk.Entry(row, textvariable=var).pack(side='left', fill='x', expand=True)
        ttk.Label(evidence, text='Isolamento: registrar AUX0→jacks 2–8; AUX1–23→jack 1; fones/ópticas '
                  'não medidos = desconhecidos. Incluir ruído basal, limite do instrumento e repetição. '
                  'Observação manual exige evidência externa; não executar testes nesta etapa.', wraplength=970).pack(anchor='w')
        actions = ttk.Frame(evidence)
        actions.pack(fill='x', pady=4)
        for label, command in [('Registrar resultado local', self.record), ('Confirmar registro selecionado', self.confirm),
                               ('Exportar registros JSON', self.export)]:
            ttk.Button(actions, text=label, command=command).pack(side='left', padx=3)
        self.tree = ttk.Treeview(evidence, columns=('output', 'candidate', 'source', 'result', 'confirmed'), show='headings', height=4)
        for key, label in zip(self.tree['columns'], ('Saída', 'Candidato', 'Origem', 'Resultado', 'Confirmação documental')):
            self.tree.heading(key, text=label)
            self.tree.column(key, width=155)
        self.tree.pack(fill='both', expand=True)
        self.status = tk.StringVar(value='Nenhum teste físico executado • nenhuma associação confirmada')
        ttk.Label(self.frame, textvariable=self.status, wraplength=980).pack(
            before=tabs, side='bottom', anchor='w', pady=4)

    def import_capture(self):
        from tkinter import filedialog
        from .identification_capture import load_capture
        path = filedialog.askopenfilename(title='Importar captura histórica do PipeWire',
            filetypes=[('Captura JSON', '*.json')])
        if not path:
            return
        self.capture = None
        try:
            capture = load_capture(path)
            report = capture.report()
            try:
                preview = capture.preview()
            except (OSError, ValueError, wave.Error) as exc:
                preview = f'PRÉVIA BLOQUEADA: {exc}\nNenhuma reprodução ou escrita disponível.'
            self.capture = capture
            text = report + '\n\n' + preview
            self.status.set('Captura HISTÓRICA importada; conexão ao vivo não verificada. Reprodução bloqueada.')
        except (OSError, ValueError) as exc:
            text = f'Importação recusada: {exc}\nNenhuma captura ativa. Conexão ao vivo não verificada.'
            self.status.set('Falha na importação; dados anteriores removidos desta prévia.')
        self.capture_text.configure(state='normal')
        self.capture_text.delete('1.0', 'end')
        self.capture_text.insert('1.0', text)
        self.capture_text.configure(state='disabled')

    def record(self):
        try:
            self.model.record(int(self.output.get()), self.candidate.get(), self.source.get(), self.result.get(),
                {k: v.get() for k, v in self.context.items()},
                tuple(k for k, v in self.checks.items() if v.get()), self.line_return.get())
            self.refresh()
            self.status.set('Registro local salvo em memória; exporte para persistir. Controle real bloqueado.')
        except ValueError as exc:
            self.status.set(str(exc))

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(self.model.records):
            self.tree.insert('', 'end', iid=str(i), values=(r.output, r.candidate, r.source, r.result,
                ('SIMULADA' if r.source == 'simulado' else 'Manual • só neste contexto') if r.confirmed else 'Não confirmada'))

    def confirm(self):
        selected = self.tree.selection()
        if not selected:
            self.status.set('Selecione um registro; confirmar não habilita controle real.')
            return
        from tkinter import messagebox
        if not messagebox.askyesno('Confirmação documental', 'Confirma a associação somente no contexto registrado? '
                                   'Dados simulados continuam SIMULADOS. Controle real permanece bloqueado.'):
            return
        try:
            self.model.confirm(int(selected[0]))
            self.refresh()
            self.status.set('Confirmação documental registrada • controle real permanece bloqueado')
        except ValueError as exc:
            self.status.set(str(exc))

    def save_tone(self):
        from tkinter import filedialog
        path = filedialog.asksaveasfilename(defaultextension='.wav', initialfile='aux0-candidato-m60.wav')
        if path:
            try:
                write_tone(path)
                self.status.set(f'WAV e metadados salvos: {path} • NÃO reproduzido')
            except OSError as exc:
                self.status.set(f'Não foi possível salvar: {exc}')

    def export(self):
        from tkinter import filedialog
        path = filedialog.asksaveasfilename(defaultextension='.json', initialfile='identificacao-saidas.json')
        if path:
            try:
                self.model.export(path)
                self.status.set(f'Registros exportados: {path} • nenhum controle real habilitado')
            except OSError as exc:
                self.status.set(str(exc))
