"""Aplica o plano pós-ensaio ao nó PCM Pro Audio após confirmação."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

from .probe_output_pair import collect, inspect, set_levels


def read_state(target, collector):
    capture = collector()
    pipewire = capture['pipewire']
    if pipewire['errors']:
        raise ValueError(' / '.join(pipewire['errors']))
    current = inspect(capture)
    if (current['usb'] != target['usb']
            or current['serial'] != target['serial']
            or current['ports'] != target['portas']):
        raise ValueError('Identidade ou portas diferentes do plano')
    node_id = current['node_id']
    node, = [node for node in pipewire['nodes'] if node['id'] == node_id]
    if node['info']['props']['node.name'] != target['nome']:
        raise ValueError('Nome do nó diferente do plano')
    inputs = {port['id'] for port in pipewire['ports']
              if port['node'] == node_id and port['direction'] == 'in'}
    if (node['info']['state'] not in ('idle', 'suspended')
            or any(link['target_id'] in inputs and link['state'] != 'init'
                   for link in pipewire['links'])):
        raise ValueError('O destino precisa estar ocioso e sem links de reprodução negociados')
    return current


def restore_plan(path, *, collector=collect, setter=set_levels, ask=input):
    plan = json.loads(path.read_text())
    original = plan['props_originais']
    levels = original['channelVolumes']
    if (plan['status'] != 'aguardando_autorizacao'
            or plan['escrita_usb_permitida'] is not False
            or plan['reproducao_permitida'] is not False
            or len(levels) != 24
            or plan['payload_pipewire'] != {'channelVolumes': levels}):
        raise ValueError('Plano incompatível com a restauração')
    for evidence in plan['evidencias']:
        source = Path(evidence['arquivo'])
        if hashlib.sha256(source.read_bytes()).hexdigest() != evidence['sha256']:
            raise ValueError(f'Evidência alterada: {source}')

    current = read_state(plan['alvo'], collector)
    if current['props'] == original:
        print('O nó já está com o vetor original.')
        return 0
    if current['props'] != plan['props_pos_ensaio']:
        raise ValueError('Props ao vivo diverge da captura pós-ensaio')
    print(f"Nó PipeWire {current['node_id']}, serial {current['serial']}")
    for channel, (before, after) in enumerate(zip(current['props']['channelVolumes'], levels)):
        if before != after:
            print(f'AUX{channel}  {before:g} → {after:g}')
    if ask('Feche a monitoração na Soundcraft. Digite RESTAURAR para confirmar: ').strip() != 'RESTAURAR':
        print('Restauração cancelada.')
        return 1

    if read_state(plan['alvo'], collector) != current:
        raise ValueError('O estado mudou durante a confirmação')
    expected = dict(current, props=original)
    setter(current['node_id'], levels)
    for pause in (0, 1):
        time.sleep(pause)
        try:
            actual = read_state(plan['alvo'], collector)
        except (OSError, ValueError, KeyError) as exc:
            raise ValueError(f'O ajuste foi enviado, mas a releitura falhou: {exc}') from exc
        if actual != expected:
            raise ValueError('O ajuste foi enviado, mas a releitura diverge do estado original')
    print('Vetor original restaurado e confirmado no PipeWire.')
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plano', type=Path)
    args = parser.parse_args()
    try:
        return restore_plan(args.plano)
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError, EOFError) as exc:
        parser.exit(1, f'Restauração interrompida. {exc}\n')


if __name__ == '__main__':
    raise SystemExit(main())
