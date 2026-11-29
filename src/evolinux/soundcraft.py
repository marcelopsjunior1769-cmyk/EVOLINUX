"""Sessão reversível de roteamento de linha da EVO 16."""
from contextlib import contextmanager
from copy import deepcopy
import fcntl
import json
import math
import os
from pathlib import Path
import tempfile

from .backend import collect
from .individual_output_test import LINE, Route, known_source
from .probe_output_pair import graph_rate, inspect, set_levels

DAW = list(range(8))
CHANNELS = tuple(f'AUX{i}' for i in DAW)


def source(index, value):
    if value == index:
        return f'DAW THRU • {CHANNELS[index]}'
    if 0x32 <= value <= 0x39 and known_source(index, value):
        return f'CUE {"ABCD"[(value - 0x32) // 2]}'
    return {0x3f: 'MAIN MIX', 0x40: 'MAIN MIX', 0x41: 'ALT SPK',
            0x42: 'ALT SPK', 0x43: '43/44', 0x44: '43/44'}.get(value, 'Desconhecida')


class Session:
    def __init__(self, *, path=None, route=None, collector=collect, setter=set_levels):
        state = Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state')
        self.path = path or state / 'evolinux/soundcraft.json'
        self.route = route if route is not None else Route(noninteractive=True)
        self.collect = collector
        self.set_levels = setter

    @contextmanager
    def locked(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.with_suffix('.lock').open('a') as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError('Outra janela Soundcraft está em operação') from exc
            yield

    def load(self):
        try:
            return json.loads(self.path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            return None

    def sync_directory(self):
        fd = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def save(self, backup):
        fd, name = tempfile.mkstemp(dir=self.path.parent)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                json.dump(backup, stream, allow_nan=False)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, self.path)
            self.sync_directory()
        finally:
            Path(name).unlink(missing_ok=True)

    def read_routes(self, expected_identity=None):
        self.route.identity = expected_identity
        return list(self.route.read(LINE))

    def read_volumes(self, *, idle):
        capture = self.collect()
        if idle:
            graph_rate(capture)
        pw = inspect(capture, CHANNELS, require_idle=idle)
        props = pw['props']
        levels = props['channelVolumes']
        if (len(levels) != 24 or props.get('channelMap') != [f'AUX{i}' for i in range(24)]
                or any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in levels)):
            raise ValueError('Vetor de volumes PipeWire inválido')
        return pw

    def snapshot(self):
        with self.locked():
            backup = self.load()
            routes = self.read_routes()
            pw = None
            error = None
            try:
                pw = self.read_volumes(idle=False)
            except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
                error = str(exc)
            return routes, pw, backup, self.route.identity, error

    def begin(self, identity, routes):
        live = self.read_routes(identity)
        if live != routes:
            raise ValueError('Roteamento mudou. Consulte novamente antes de aplicar')
        pw = self.read_volumes(idle=True)
        if any(identity.get(k) != value for k, value in pw['usb'].items() if k in identity):
            raise ValueError('Identidades USB e PipeWire divergentes')
        backup = self.load()
        if backup is None:
            return dict(identity=identity, original=live, routes=live, pw_original=pw,
                        pw=pw, pending=None)
        if (backup['pending'] is not None or backup['identity'] != identity
                or backup['routes'] != live or backup['pw'] != pw):
            raise ValueError(f'Sessão divergente ou interrompida. Consulte o backup em {self.path}')
        return backup

    def write_route(self, backup, index, value):
        current = backup['routes']
        if self.read_routes(backup['identity']) != current:
            raise ValueError('Roteamento mudou antes da escrita USB')
        self.read_volumes(idle=True)
        updated = list(current)
        updated[index] = value
        backup['pending'] = dict(routes=updated)
        self.save(backup)
        self.route.write(index + 1, current[index], value)
        if self.read_routes(backup['identity']) != updated:
            raise ValueError('Leitura USB divergiu após a escrita')
        backup.update(routes=updated, pending=None)
        self.save(backup)

    def write_volume(self, backup, updated):
        if self.read_volumes(idle=True) != backup['pw']:
            raise ValueError('PipeWire mudou antes da escrita')
        backup['pending'] = dict(pw=updated)
        self.save(backup)
        self.set_levels(updated['node_id'], updated['props']['channelVolumes'])
        if self.read_volumes(idle=True) != updated:
            raise ValueError('Leitura PipeWire divergiu após a escrita')
        backup.update(pw=updated, pending=None)
        self.save(backup)

    def configure(self, identity, routes, jacks, *, original=False):
        with self.locked():
            backup = self.begin(identity, routes)
            target = list(routes)
            for jack in jacks:
                index = jack - 1
                value = backup['original'][index] if original else index
                if not known_source(index, routes[index]) or not known_source(index, value):
                    raise ValueError(f'Saída {jack} com rota fora do mapa validado')
                target[index] = value
            for index in DAW:
                if target[index] == index and target.count(index) > 1:
                    raise ValueError(f'DAW THRU duplicaria {CHANNELS[index]}')
            for index in DAW:
                if target[index] != routes[index]:
                    self.write_route(backup, index, target[index])

    def volume(self, identity, routes, displayed_pw, jack, level):
        if not 0 <= level <= 1:
            raise ValueError('Informe um volume linear entre 0 e 1')
        with self.locked():
            backup = self.begin(identity, routes)
            if backup['pw'] != displayed_pw:
                raise ValueError('Volumes mudaram. Consulte novamente antes de aplicar')
            if routes[jack - 1] != jack - 1 or routes.count(jack - 1) != 1:
                raise ValueError('A saída precisa de DAW THRU individual verificado')
            updated = deepcopy(backup['pw'])
            updated['props']['channelVolumes'][jack - 1] = level
            if updated != backup['pw']:
                self.write_volume(backup, updated)

    def restore(self):
        with self.locked():
            backup = self.load()
            if backup is None:
                return
            routes = self.read_routes(backup['identity'])
            pw = self.read_volumes(idle=True)
            pending = backup['pending'] or {}
            if (routes not in (backup['routes'], pending.get('routes'))
                    or pw not in (backup['pw'], pending.get('pw'))):
                raise ValueError(f'Estado externo divergiu. Backup preservado em {self.path}')
            backup.update(routes=routes, pw=pw, pending=None)
            self.save(backup)
            for index in reversed(DAW):
                if routes[index] != backup['original'][index]:
                    self.write_route(backup, index, backup['original'][index])
            if pw != backup['pw_original']:
                self.write_volume(backup, backup['pw_original'])
            if (self.read_routes(backup['identity']) != backup['original']
                    or self.read_volumes(idle=True) != backup['pw_original']):
                raise ValueError('Estado original não confirmado. Backup preservado')
            self.path.unlink()
            self.sync_directory()
