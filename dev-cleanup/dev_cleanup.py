#!/usr/bin/env python3
"""Conservative development cleanup. Dry-run unless explicitly enabled and requested."""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import time

from runtime import (DAY, DEFAULT_CONFIG, Docker, ELIGIBLE, KEEP, SafetyError,
                     config, lock, opted_in, read_json, write_json)
from worktrees import sweep, timestamp


def container_reason(x, c, now):
    labels = x.get('Labels') or {}
    if (labels.get(KEEP) == 'true' or x['Id'] in c['protected_containers']
            or x['Name'].lstrip('/') in c['protected_containers']):
        return 'Protected container'
    if not opted_in(x, c):
        return 'Persistent or unknown container; not opted into development cleanup'
    if x.get('RestartPolicy', {}).get('Name') not in ('', 'no'):
        return 'Container has a persistent restart policy'
    state = x['State']
    if (state['Status'] not in ('exited', 'dead') or state.get('Running')
            or state.get('Paused') or state.get('Restarting')):
        return 'Container is running, not stopped, or has never finished'
    finished = timestamp(state.get('FinishedAt'))
    if finished is None or finished <= 0 or now - finished <= DAY:
        return 'Container has not been stopped continuously for over 24h'
    return None


def volume_refs(containers):
    return {m['Name'] for x in containers for m in x['Mounts'] if m['Type'] == 'volume'}


def history_ok(h, c, now):
    return (h.get('version') == 1 and h.get('daemon_id') == c['docker_daemon_id']
            and 0 <= now - h.get('heartbeat', 0) <= 30
            and 0 <= now - h.get('since', now + 1))


def volume_reason(x, refs, known, detached, c, now):
    name = x['Name']
    labels = x.get('Labels') or {}
    if name in c['protected_volumes'] or labels.get(KEEP) == 'true':
        return 'Protected volume'
    if 'com.docker.volume.anonymous' not in labels:
        return 'Named or unverified volume; preserved'
    if name not in known:
        return 'Anonymous volume has no verified test provenance; review required'
    if name in refs:
        return 'Volume is referenced by a container'
    if now - detached.get(name, now) <= DAY:
        return 'Volume has not been observed unattached for over 24h'
    return None


def volume_history_reason(name, h, c, now):
    if not history_ok(h, c, now):
        return 'Volume activity history is missing, interrupted or stale'
    touched = max(h['since'], h.get('volume_touched', {}).get(name, h['since']))
    if now - touched <= DAY:
        return 'Volume activity is recent or its observation window is incomplete'
    return None


def image_reason(x, refs, h, c, now):
    iid = x['Id']
    names = {iid, *(x.get('RepoTags') or []), *(x.get('RepoDigests') or [])}
    if names.intersection(c['protected_images']) or (x.get('Labels') or {}).get(KEEP) == 'true':
        return 'Protected image'
    if iid in refs:
        return 'Image is referenced by a container during this sweep'
    if not history_ok(h, c, now):
        return 'Image usage history is missing, interrupted or stale'
    usage = h.get('images', {}).get(iid)
    if not usage:
        return 'Image has no usage observation history'
    start = max(h['since'], usage['first_seen'], usage['last_use'])
    if now - start <= 15 * DAY:
        return 'Image has not completed 15 days of tracked inactivity'
    return None


def docker_sweep(d, c, state, apply, emit):
    now = time.time()
    containers = d.containers()
    volumes = d.volumes()
    hpath = Path(c['state_dir']) / 'usage.json'
    h = read_json(hpath, {})
    known = state.setdefault('test_volumes', {})
    for name in c['approved_anonymous_test_volumes']:
        known[name] = now
    if history_ok(h, c, now):
        known.update(h.get('test_volumes', {}))
    for x in containers:
        if opted_in(x, c):
            for m in x['Mounts']:
                if m['Type'] == 'volume':
                    known[m['Name']] = now
    for x in containers:
        cid = x['Id']
        reason = container_reason(x, c, now)
        try:
            if not reason and apply:
                d.verify()
                fresh = d.inspect('container', [cid])[0]
                reason = container_reason(fresh, c, time.time())
                if not reason:
                    # No force and no -v: volume retention is evaluated separately.
                    d.call('container', 'rm', cid)
            emit('container', cid, 'skip' if reason else ('deleted' if apply else 'would_delete'),
                 reason or 'Eligible test container stopped for over 24h')
        except SafetyError as e:
            emit('container', cid, 'skip', str(e))
    # Re-inventory after removing containers. Never pretend a dry-run removed them.
    refs = volume_refs(d.containers())
    detached = state.setdefault('detached_since', {})
    current = {x['Name'] for x in volumes}
    state['test_volumes'] = known = {k: v for k, v in known.items() if k in current}
    state['detached_since'] = detached = {k: v for k, v in detached.items() if k in current}
    for x in volumes:
        name = x['Name']
        if name in refs:
            detached.pop(name, None)
        else:
            detached.setdefault(name, now)
            if history_ok(h, c, now):
                detached[name] = max(detached[name], h.get('volume_touched', {}).get(name, 0))
        reason = (volume_reason(x, refs, known, detached, c, time.time())
                  or volume_history_reason(name, h, c, time.time()))
        try:
            if not reason and apply:
                d.verify()
                fresh = d.inspect('volume', [name])[0]
                live_h = read_json(hpath, {})
                reason = (volume_reason(fresh, volume_refs(d.containers()), known,
                                        detached, c, time.time())
                          or volume_history_reason(name, live_h, c, time.time()))
                if not reason:
                    d.call('volume', 'rm', name)
                    detached.pop(name, None)
                    known.pop(name, None)
            emit('volume', name, 'skip' if reason else ('deleted' if apply else 'would_delete'),
                 reason or 'Verified anonymous test volume observed unattached for over 24h')
        except SafetyError as e:
            emit('volume', name, 'skip', str(e))
    # Removing a container does not make its image inactive for the preceding 15d.
    initial_images = {x['Image'] for x in containers}
    refs = {x['Image'] for x in d.containers()} | initial_images
    for x in d.images():
        iid = x['Id']
        reason = image_reason(x, refs, h, c, time.time())
        try:
            if not reason and apply:
                d.verify()
                reason = image_reason(d.inspect('image', [iid])[0],
                                      {x['Image'] for x in d.containers()} | initial_images,
                                      read_json(hpath, {}), c, time.time())
                if not reason:
                    d.call('image', 'rm', iid)
            emit('image', iid, 'skip' if reason else ('deleted' if apply else 'would_delete'),
                 reason or 'Unreferenced image with over 15 days of tracked inactivity')
        except SafetyError as e:
            emit('image', iid, 'skip', str(e))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=DEFAULT_CONFIG)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--t3-snapshot', type=Path)
    args = parser.parse_args()
    c = config(args.config)
    if args.apply and not c['apply_enabled']:
        raise SafetyError('Deletion is disabled pending the first dry-run review')
    state_dir = Path(c['state_dir'])
    with lock(state_dir / 'cleanup.lock'):
        state = read_json(state_dir / 'cleanup-state.json', {'version': 1})
        if state.get('version') != 1:
            raise SafetyError('Unsupported cleanup state version')
        started = time.time()
        report = {'version': 1, 'started_at': started, 'mode': 'apply' if args.apply else 'dry-run',
                  'hostname': c['hostname'], 'decisions': [], 'errors': []}
        def emit(kind, resource, action, reason):
            report['decisions'].append({'kind': kind, 'resource': resource,
                                        'action': action, 'reason': reason})
        before = shutil.disk_usage(state_dir).free
        try:
            docker_sweep(Docker(c), c, state, args.apply, emit)
        except (SafetyError, KeyError, TypeError, ValueError, OSError) as e:
            report['errors'].append(str(e) if isinstance(e, SafetyError) else type(e).__name__)
        sweep(c, args.t3_snapshot, args.apply, emit)
        report['finished_at'] = time.time()
        report['free_space_delta_bytes'] = shutil.disk_usage(state_dir).free - before
        report['space_note'] = ('Filesystem change includes concurrent activity; it is not an '
                                'exact measurement of recovered cleanup space.')
        counts = Counter(f'{r["kind"]}:{r["action"]}' for r in report['decisions'])
        report['counts'] = dict(counts)
        write_json(state_dir / 'cleanup-state.json', state)
        name = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime(started)) + f'-{time.time_ns()}.json'
        target = state_dir / 'reports' / name
        write_json(target, report)
        write_json(state_dir / 'latest-report.json', report)
        print(json.dumps({'mode': report['mode'], 'counts': dict(counts),
                          'errors': report['errors'], 'report': str(target)}, ensure_ascii=True))
        return 1 if report['errors'] else 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (SafetyError, ValueError, KeyError, TypeError, OSError) as e:
        print(json.dumps({'error': str(e) if isinstance(e, SafetyError) else type(e).__name__}))
        raise SystemExit(1)
