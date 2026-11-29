"""Historical EVO 16 protocol evidence. All addresses and values are offline."""
from importlib.resources import files
import json

BUSES = ('Main', 'Cue A', 'Cue B', 'Cue C', 'Cue D')


def load_map(name):
    return json.loads(files('evolinux').joinpath('data', 'phase2', name + '.json').read_text('utf-8'))


def destinations():
    """Join logical output names to USB routing addresses, never to PCM ports."""
    outputs = {row['id']: row for row in load_map('output_map')['destinations']}
    optical_pages = {'DIGITAL OUTPUTS 1-8': 1, 'DIGITAL OUTPUTS 9-16': 2}
    matrix = load_map('routing_matrix')['routes']
    for route in matrix:
        page, row = route['page'], route['row']
        if page == 'ANALOGUE OUTPUTS':
            if row < 4:
                left = 2 * row + 1
                output = outputs[f'analog-{left}-{left + 1}']
                label = 'Analógica ' + '/'.join(map(str, output['channels']))
                status = 'Confirmada na UI'
            else:
                line = row - 3
                output = outputs[f'headphone-{line}']
                label = f'Fone • linha {line}'
                status = 'Ordem dos conectores candidata' if output.get('ordinal_assignment') else 'Ordem pendente'
        else:
            port = optical_pages[page]
            output = outputs[f'adat-{port}']
            pair = output['pairs'][row]
            if pair['wValue'] != route['wValue']:
                raise ValueError('Endereços ADAT divergentes nos mapas')
            first = 2 * row + 1
            label = f'ADAT {port} • {first}/{first + 1}'
            status = 'Confirmada na UI'
        yield (page, row), label, ' / '.join(route['wValue']), status
