"""Measure a raw dump of 24-channel S24_3LE playback samples offline."""

import argparse
import json
import math
from pathlib import Path


CHANNELS = 24
SAMPLE_BYTES = 3
FRAME_BYTES = CHANNELS * SAMPLE_BYTES
FULL_SCALE = 1 << 23


def dbfs(value):
    return round(20 * math.log10(value / FULL_SCALE), 2) if value else None


def measure(stream):
    count = 0
    peaks = [0] * CHANNELS
    squares = [0] * CHANNELS
    while block := stream.read(FRAME_BYTES * 4096):
        if len(block) % FRAME_BYTES:
            raise ValueError('PCM deve conter quadros completos de 72 bytes')
        for offset in range(0, len(block), SAMPLE_BYTES):
            channel = (offset // SAMPLE_BYTES) % CHANNELS
            sample = int.from_bytes(block[offset:offset + SAMPLE_BYTES], 'little', signed=True)
            peaks[channel] = max(peaks[channel], abs(sample))
            squares[channel] += sample * sample
        count += len(block) // FRAME_BYTES
    if not count:
        raise ValueError('PCM vazio')
    return dict(frames=count, channels={
        f'AUX{channel}': dict(peak_dbfs=dbfs(peaks[channel]),
                              rms_dbfs=dbfs(math.sqrt(squares[channel] / count)))
        for channel in range(CHANNELS)
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pcm', type=Path, help='Payload PCM bruto, sem cabeçalhos')
    args = parser.parse_args()
    try:
        with args.pcm.open('rb') as stream:
            print(json.dumps(measure(stream), indent=2))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
