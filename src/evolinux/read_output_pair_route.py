"""Query the two candidate CUR values for the EVO 16 analogue outputs 3/4."""

import json
import os

from . import hardware
from .evo16_readonly import identity, transfer

from .phase2 import load_map


def windows_sources():
    route, = (row for row in load_map('routing_matrix')['routes']
              if row['page'] == 'ANALOGUE OUTPUTS'
              and row['wValue'] == ['0x0602', '0x0603'])
    return {tuple(evidence['payload_hex']): (name, evidence['frames'])
            for name, evidence in route['sources'].items() if evidence is not None}


def main():
    reads = []
    result = dict(route_candidate=None, reads=reads)
    try:
        sources = windows_sources()
        devices = hardware.detect_devices()
        if len(devices) != 1:
            raise ValueError('É necessária exatamente uma EVO 16')
        path = devices[0].path
        observed = identity(path)
        result['identity'] = observed
        fd = os.open('/dev/evo16-readonly', os.O_RDONLY | os.O_CLOEXEC)
        try:
            for _ in range(2):
                for output, value in ((3, 0x0602), (4, 0x0603)):
                    if identity(path) != observed:
                        raise ValueError('Identidade USB mudou durante a leitura')
                    try:
                        payload, actual = transfer(
                            fd, dict(index=0x3300, value=value, length=1), observed)
                    except OSError as exc:
                        raise ValueError(f'Saída {output}, GET_CUR 0x{value:04x}: {exc}') from exc
                    reads.append(dict(output=output, payload=payload.hex(), length=actual))
                    if actual != 1 or len(payload) != 1:
                        raise ValueError(f'Comprimento inesperado na saída {output}')
            if identity(path) != observed:
                raise ValueError('Identidade USB mudou durante a leitura')
        finally:
            os.close(fd)
        first = tuple(row['payload'] for row in reads[:2])
        second = tuple(row['payload'] for row in reads[2:])
        if first != second:
            raise ValueError('As duas leituras do par divergiram')
        if first not in sources:
            raise ValueError('Par de valores sem correspondência na captura Windows')
        result['route_candidate'], result['windows_frames'] = sources[first]
    except (OSError, ValueError) as exc:
        result['error'] = str(exc)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int('error' in result)


if __name__ == '__main__':
    raise SystemExit(main())
