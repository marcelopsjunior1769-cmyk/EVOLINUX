#!/usr/bin/env python3
"""Cria oito WAV mono sincronizados para o ensaio Ardour/Soundcraft."""
import argparse
import math
from pathlib import Path
import struct
import wave

RATE = 48_000
LENGTH = 24
PEAK = 32767 * 10 ** (-30 / 20)
FADE = RATE // 50


def segment(samples, start, stop, frequency):
    frames = (stop - start) * RATE
    for frame in range(frames):
        envelope = min(1, frame / FADE, (frames - 1 - frame) / FADE)
        value = round(PEAK * envelope * math.sin(math.tau * frequency * frame / RATE))
        struct.pack_into('<h', samples, 2 * (start * RATE + frame), value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destino', type=Path, help='pasta nova para os WAVs')
    args = parser.parse_args()
    args.destino.mkdir()
    for jack in range(1, 9):
        frequency = 350 + 100 * jack
        samples = bytearray(LENGTH * RATE * 2)
        segment(samples, 2 * jack, 2 * jack + 1, frequency)
        segment(samples, 19, 22, frequency)
        path = args.destino / f'EVO16-SAIDA-{jack:02d}-AUX{jack - 1}.wav'
        with wave.open(str(path), 'wb') as wav:
            wav.setparams((1, 2, RATE, LENGTH * RATE, 'NONE', 'not compressed'))
            wav.writeframes(samples)


if __name__ == '__main__':
    main()
