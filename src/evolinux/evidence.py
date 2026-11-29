"""Interpretação offline das coletas; nenhum comando de hardware ou áudio."""
from .evo16_protocol import read_candidate


def inspect_capture(capture):
    if capture.get('schema') != 1 or capture.get('usb_id') != '2708:000a':
        raise ValueError('Esperada coleta EVO16 schema 1')
    devices = capture.get('devices', [])
    matched = [d for d in devices if d.get('attributes', {}).get('idVendor') == '2708'
               and d.get('attributes', {}).get('idProduct') == '000a']
    cards = {c for d in matched for c in d.get('cards', [])}
    pw = capture.get('pipewire', {})
    pw_devices = {d['id'] for d in pw.get('devices', [])
                  if d.get('info', {}).get('props', {}).get('alsa.components') == 'USB2708:000a'
                  and d.get('info', {}).get('props', {}).get('api.alsa.card') in cards}
    outputs = []
    for node in pw.get('nodes', []):
        info = node.get('info', {})
        props = info.get('props', {})
        if (props.get('device.id') not in pw_devices
                or props.get('alsa.components') != 'USB2708:000a'
                or props.get('api.alsa.pcm.card') not in cards
                or props.get('media.class') != 'Audio/Sink'
                or props.get('api.alsa.pcm.stream') != 'playback'):
            continue
        ports = [dict(channel=p.get('channel'), name=p.get('name'), id=p.get('id'))
                 for p in pw.get('ports', []) if p.get('node') == node['id']
                 and p.get('direction') == 'in' and p.get('role') == 'reprodução']
        outputs.append(dict(node_name=props.get('node.name'), captured_id=node['id'],
                            channels=props.get('audio.channels'), playback_ports=ports,
                            observed_props=info.get('params', {}).get('Props', []),
                            physical_jacks_verified=False))
    controls = capture.get('alsa', {}).get('controls', [])
    matrix = [c for c in controls if c.get('card') in cards
              and c.get('name') == 'Analogue 5 Volume']
    return dict(schema=1, historical=True, simultaneous=False,
                collection_started=capture.get('collection_started'),
                identity=matched, playback_nodes=outputs,
                alsa_matrix_controls=[dict(index=c.get('index'), interface=c.get('interface'),
                                           values=c.get('values'), minimum=c.get('minimum'),
                                           maximum=c.get('maximum')) for c in matrix],
                errors=dict(collection=capture.get('errors', []),
                            alsa=capture.get('alsa', {}).get('errors', []),
                            pipewire=pw.get('errors', [])),
                phantom_state='unknown', main_hardware_volume='unknown',
                analogue_output_mapping='unknown', hardware_writes_enabled=False,
                interpretation='Portas AUX e volumes de software não comprovam rota ou nível físico.')


def read_proposal():
    """Lista finita para revisão futura; não pesquisa seletores nem executa I/O."""
    reads = [read_candidate('main_volume')]
    for number in range(1, 9):
        reads.extend(read_candidate(control, number) for control in ('phantom', 'link'))
        if number <= 2:
            reads.append(read_candidate('instrument', number))
    return dict(schema=1, executable=False, hardware_writes_enabled=False,
                locally_verified=False, requires_specific_confirmation=True,
                identity_required=['2708:000a', 'sysfs path', 'busnum', 'devnum',
                                   'bConfigurationValue', 'AudioControl UAC2 interface 0',
                                   'bcdDevice (não equivale a firmware confirmado)'],
                reads=reads, simultaneous=False,
                unknown_on=['timeout', 'stall', 'disconnect', 'access_denied', 'short_reply',
                            'identity_changed', 'unsupported_payload'],
                blockers=['Transporte Linux delimitado ainda não validado na EVO16 local',
                          'Phantom pareado exige leitura de ambos e efeito ainda não confirmado',
                          'Confirmação específica e preparação local pendentes'])
