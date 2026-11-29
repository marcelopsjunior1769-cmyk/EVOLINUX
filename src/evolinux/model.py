"""Estado de demonstração. Valores não representam controles ALSA reais."""
from dataclasses import dataclass, asdict
import json
import math
from pathlib import Path


@dataclass
class Channel:
    name: str
    gain: float = 0.0
    pan: float = 0.0
    mute: bool = False
    solo: bool = False
    phase: bool = False


class Simulator:
    def __init__(self):
        self.channels = [Channel(f'Entrada {i + 1}') for i in range(8)]
        self.master = -12.0
        self.running = True

    def set_channel(self, index, field, value):
        channel = self.channels[index]
        if field in ('gain', 'pan'):
            low, high = (-60, 12) if field == 'gain' else (-1, 1)
            if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
                raise ValueError(f'{field}: faixa {low} a {high}')
        elif field in ('mute', 'solo', 'phase'):
            if type(value) is not bool:
                raise ValueError(f'{field}: esperado booleano')
        elif field == 'name':
            if not isinstance(value, str) or not value.strip() or len(value) > 32:
                raise ValueError('Nome deve ter de 1 a 32 caracteres')
        else:
            raise ValueError('Controle desconhecido')
        setattr(channel, field, value)

    def levels(self, time):
        solo = any(c.solo for c in self.channels)
        result = []
        for i, c in enumerate(self.channels):
            audible = self.running and not c.mute and (not solo or c.solo)
            db = -25 + 9 * math.sin(time * 2 + i * 0.8) + c.gain
            result.append(min(1.0, 10 ** (db / 20)) if audible else 0.0)
        return result

    def output_levels(self, time):
        left = right = 0.0
        for c, level in zip(self.channels, self.levels(time)):
            left += level * math.sqrt((1 - c.pan) / 2)
            right += level * math.sqrt((1 + c.pan) / 2)
        scale = 10 ** (self.master / 20)
        return min(1, left * scale), min(1, right * scale)

    def save(self, path):
        data = {'format': 'evolinux-simulation', 'version': 1,
                'master': self.master, 'channels': [asdict(c) for c in self.channels]}
        target = Path(path)
        temporary = target.with_name(target.name + '.tmp')
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        temporary.replace(target)

    def load(self, path):
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        if not isinstance(data, dict) or data.get('format') != 'evolinux-simulation' or data.get('version') != 1:
            raise ValueError('Formato de cena incompatível')
        rows = data.get('channels')
        if not isinstance(rows, list) or len(rows) != 8:
            raise ValueError('Cena deve conter oito entradas simuladas')
        candidate = Simulator()
        for i, row in enumerate(rows):
            if not isinstance(row, dict) or set(row) != set(asdict(Channel(''))):
                raise ValueError('Controles de canal inválidos')
            for key, value in row.items():
                candidate.set_channel(i, key, value)
        master = data.get('master')
        if type(master) not in (int, float) or not math.isfinite(master) or not -60 <= master <= 0:
            raise ValueError('Master fora da faixa -60 a 0 dB')
        self.channels, self.master = candidate.channels, master
