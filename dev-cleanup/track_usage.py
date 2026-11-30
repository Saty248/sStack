#!/usr/bin/env python3
"""Record container image use continuously; discard continuity after any gap."""
import argparse
import http.client
import json
from pathlib import Path
import queue
import re
import socket
import threading
import time
import uuid

from runtime import DEFAULT_CONFIG, Docker, SafetyError, config, lock, opted_in, write_json


class UnixConnection(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__('localhost')
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(15)
        self.sock.connect(self.path)


def fresh_history(c, now):
    return {'version': 1, 'daemon_id': c['docker_daemon_id'], 'generation': str(uuid.uuid4()),
            'since': now, 'heartbeat': now, 'images': {}, 'test_volumes': {}, 'volume_touched': {}}


def observe(h, images, containers, c, now, aliases=None):
    current = {x['Id'] for x in images}
    h['images'] = {k: v for k, v in h['images'].items() if k in current}
    aliases = {ref: ids & current for ref, ids in (aliases or {}).items() if ids & current}
    for image in images:
        iid = image['Id']
        h['images'].setdefault(iid, {'first_seen': now, 'last_use': now})
        for ref in [iid, *(image.get('RepoTags') or []), *(image.get('RepoDigests') or [])]:
            aliases.setdefault(ref, set()).add(iid)
    for container in containers:
        iid = container['Image']
        if iid in h['images']:
            # Referenced images are never removed, even for stopped containers.
            h['images'][iid]['last_use'] = now
        if opted_in(container, c):
            for mount in container['Mounts']:
                if mount['Type'] == 'volume':
                    h['test_volumes'][mount['Name']] = now
    return aliases


def record_event(h, event, aliases, now):
    if abs(now - event.get('time', 0)) > 30:
        raise SafetyError('Event stream lag or clock discontinuity')
    kind = event.get('Type')
    actor = event.get('Actor', {})
    if kind == 'container':
        ref = actor.get('Attributes', {}).get('image')
        ids = aliases.get(ref, set())
        if not ids:
            # Never guess a deleted container's image after a tag moved.
            raise SafetyError('Container image association is incomplete')
        for iid in ids:
            h['images'][iid]['last_use'] = now
    elif kind == 'image':
        iid = actor.get('ID')
        if isinstance(iid, str) and re.fullmatch(r'[0-9a-f]{64}', iid):
            iid = 'sha256:' + iid
        if iid in h['images']:
            h['images'][iid]['last_use'] = now
    elif kind == 'volume':
        name = actor.get('ID')
        if name:
            h['volume_touched'][name] = now


def collect(c):
    d = Docker(c)
    state = Path(c['state_dir'])
    with lock(state / 'tracker.lock'):
        now = time.time()
        h = fresh_history(c, now)
        write_json(state / 'usage.json', h)
        # Response headers confirm subscription before any inventory is taken.
        connection = UnixConnection(c['docker_socket'][7:])
        version = d.call('version', '--format', '{{.Server.APIVersion}}').strip()
        if not re.fullmatch(r'1\.[0-9]+', version):
            raise SafetyError('Docker API version cannot be verified')
        connection.request('GET', f'/v{version}/events', headers={'Accept': 'application/x-ndjson'})
        response = connection.getresponse()
        if response.status != 200:
            raise SafetyError('Docker event subscription failed')
        connection.sock.settimeout(None)
        events = queue.Queue(maxsize=10000)
        def receive():
            try:
                while True:
                    line = response.readline(1024 * 1024)
                    if not line:
                        break
                    events.put(json.loads(line))
            except (OSError, ValueError, http.client.HTTPException):
                pass
            finally:
                events.put(None)
        threading.Thread(target=receive, daemon=True).start()
        try:
            aliases = observe(h, d.images(), d.containers(), c, time.time())
            tick = time.time()
            previous = tick
            while True:
                now = time.time()
                if now < previous or now - previous > 30:
                    raise SafetyError('Tracker interrupted or clock changed')
                previous = now
                try:
                    event = events.get(timeout=1)
                except queue.Empty:
                    event = {}
                if event is None:
                    raise SafetyError('Docker event stream ended')
                if event:
                    if (event.get('Type') == 'container'
                            and event.get('Actor', {}).get('Attributes', {}).get('image') not in aliases):
                        aliases = observe(h, d.images(), d.containers(), c, time.time(), aliases)
                    record_event(h, event, aliases, time.time())
                    h['heartbeat'] = time.time()
                    write_json(state / 'usage.json', h)
                if now - tick >= 10:
                    d.verify()
                    # New tags and images may be introduced between snapshots.
                    aliases = observe(h, d.images(), d.containers(), c, time.time(), aliases)
                    volume_names = {x['Name'] for x in d.volumes()}
                    h['test_volumes'] = {k: v for k, v in h['test_volumes'].items() if k in volume_names}
                    h['volume_touched'] = {k: v for k, v in h['volume_touched'].items() if k in volume_names}
                    h['heartbeat'] = time.time()
                    write_json(state / 'usage.json', h)
                    tick = now
        finally:
            # Invalidating first prevents a later sweep trusting an old heartbeat.
            h['heartbeat'] = 0
            write_json(state / 'usage.json', h)
            connection.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args()
    try:
        collect(config(args.config))
    except (SafetyError, ValueError, KeyError, OSError, http.client.HTTPException) as e:
        print(f'Usage tracking stopped: {type(e).__name__}', flush=True)
        raise SystemExit(1)
