"""Recover real headroom from cold build cache without restarting the scheduler.

The admission rule remains authoritative. This optional fixed-host maintenance
step never launches builds, modifies limits, or credits cache as already free.
"""
import argparse
import errno
import fcntl
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time


MAX_REQUEST = 512 * 1024**2
MARGIN = 256 * 1024**2


def _number(path):
    text = path.read_text().strip()
    value = int(text)
    if value < 0:
        raise ValueError(f'negative counter at {path}')
    return value


def read_budget(target, proc=Path('/proc'), cgroup=Path('/sys/fs/cgroup')):
    target, cgroup = Path(target).resolve(strict=True), Path(cgroup).resolve(strict=True)
    target.relative_to(cgroup)
    if target == cgroup:
        raise ValueError('refusing the host root cgroup')
    lines = [line.split() for line in (proc/'meminfo').read_text().splitlines()
             if line.startswith('MemAvailable:')]
    if len(lines) != 1 or len(lines[0]) != 3 or lines[0][2] != 'kB':
        raise ValueError('invalid host MemAvailable')
    available = int(lines[0][1]) * 1024
    if available < 0:
        raise ValueError('negative host MemAvailable')
    headroom, path = available, target
    current = _number(target/'memory.current')
    while path != cgroup:
        used = _number(path/'memory.current')
        for filename in ('memory.high', 'memory.max'):
            value = (path/filename).read_text().strip()
            if value != 'max':
                limit = int(value)
                if limit < 0:
                    raise ValueError('negative memory limit')
                headroom = min(headroom, max(0, limit-used))
        path = path.parent
    stats = {}
    for line in (target/'memory.stat').read_text().splitlines():
        fields = line.split()
        if len(fields) != 2 or fields[0] in stats:
            raise ValueError('invalid memory.stat')
        stats[fields[0]] = int(fields[1])
        if stats[fields[0]] < 0:
            raise ValueError('negative memory.stat counter')
    needed = ('inactive_file', 'file_dirty', 'file_writeback')
    if any(key not in stats for key in needed):
        raise ValueError('required clean-cache counters unavailable')
    clean = max(0, stats['inactive_file']-stats['file_dirty']-stats['file_writeback'])
    return {'host_available_bytes': available, 'headroom_bytes': headroom,
            'current_bytes': current, 'clean_inactive_file_bytes': min(current, clean)}


def _idle_memory_wait(status, threshold):
    if (not isinstance(status, dict) or not isinstance(status.get('running'), list)
            or not isinstance(status.get('waiting'), list)):
        raise ValueError('invalid scheduler status')
    if status.get('blocked') or status['running'] or not status['waiting']:
        return False
    head = status['waiting'][0]
    if not isinstance(head, dict) or not isinstance(head.get('reason'), str):
        raise ValueError('invalid scheduler head')
    match = re.fullmatch(r'available memory (\d+) bytes below (\d+)', head.get('reason', ''))
    return bool(match and int(match[2]) == threshold and int(match[1]) < threshold)


def _write_reclaim(path, request):
    fd = os.open(path, os.O_WRONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        data = request.encode('ascii')
        if os.write(fd, data) != len(data):
            raise OSError('short memory.reclaim write')
    finally:
        os.close(fd)


def reclaim_once(config, target, status_reader, *, proc=Path('/proc'),
                 cgroup=Path('/sys/fs/cgroup'), apply=False, writer=_write_reclaim):
    skipped = {'state': 'skipped'}
    if config.get('memory_mode', 'fixed') != 'fixed':
        return {**skipped, 'reason': 'only fixed-host memory policy is supported'}
    threshold, healthy = config['min_available_bytes'], config['healthy_seconds']
    if (type(threshold) is not int or threshold <= 0 or type(healthy) not in (int, float)
            or not math.isfinite(healthy) or healthy <= 0):
        raise ValueError('invalid admission configuration')
    if not _idle_memory_wait(status_reader(), threshold):
        return {**skipped, 'reason': 'no idle memory-blocked scheduler head'}
    budget = read_budget(target, proc, cgroup)
    if budget['host_available_bytes'] < threshold:
        return {**skipped, 'reason': 'host RAM is genuinely below admission threshold'}
    if budget['headroom_bytes'] >= threshold:
        return {**skipped, 'reason': 'real cgroup headroom is already sufficient'}
    # Refresh the idle/head guard immediately before requesting reclamation.
    status = status_reader()
    observed = time.monotonic()
    if not _idle_memory_wait(status, threshold):
        return {**skipped, 'reason': 'scheduler head changed or a build started'}
    budget = read_budget(target, proc, cgroup)
    if budget['host_available_bytes'] < threshold or budget['headroom_bytes'] >= threshold:
        return {**skipped, 'reason': 'memory condition changed'}
    requested = min(MAX_REQUEST, threshold-budget['headroom_bytes']+MARGIN)
    requested = (requested+4095)//4096*4096
    if budget['clean_inactive_file_bytes'] < requested:
        return {**skipped, 'reason': 'insufficient clean inactive file cache'}
    plan = {'state': 'would_reclaim', 'requested_bytes': requested,
            'before_headroom_bytes': budget['headroom_bytes'],
            'clean_inactive_file_bytes': budget['clean_inactive_file_bytes'],
            'host_available_bytes': budget['host_available_bytes']}
    if not apply:
        return plan
    if time.monotonic()-observed >= min(1.0, healthy/2):
        return {**skipped, 'reason': 'idle observation became stale'}
    partial = False
    try:
        writer(Path(target)/'memory.reclaim', f'{requested} swappiness=0\n')
    except OSError as exc:
        if exc.errno != errno.EAGAIN:
            raise
        partial = True
    after = read_budget(target, proc, cgroup)
    return {**plan, 'state': 'partial_reclaim' if partial else 'reclaimed',
            'after_headroom_bytes': after['headroom_bytes'],
            'observed_charge_reduction_bytes': budget['current_bytes']-after['current_bytes']}


def _config(path):
    path = path.absolute()
    for parent in (path.parent, *path.parent.parents):
        info = parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError('untrusted configuration directory')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    with os.fdopen(fd) as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError('untrusted configuration file')
        text = stream.read(65537)
        if len(text) > 65536:
            raise ValueError('configuration too large')
    return json.loads(text)


def _scheduler_status():
    raw = subprocess.check_output(['/usr/local/bin/maven-schedule', 'status'],
                                  text=True, timeout=5)
    return json.loads(raw)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--cgroup', type=Path, required=True)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--lock', type=Path, default=Path('/run/sstack-cache-reclaim/guard.lock'))
    args = parser.parse_args(argv)
    if os.geteuid() != 0:
        parser.error('requires root')
    try:
        for namespace in ('cgroup', 'pid'):
            if not os.path.samefile('/proc/self/ns/'+namespace, '/proc/1/ns/'+namespace):
                raise ValueError('host namespace verification failed')
        config = _config(args.config)
        # The service creates this administrator-owned runtime directory.
        info = args.lock.parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError('untrusted maintenance lock directory')
        fd = os.open(args.lock, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
        with os.fdopen(fd, 'w'):
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return 0
            result = reclaim_once(config, args.cgroup, _scheduler_status, apply=args.apply)
        if not args.apply or result['state'] != 'skipped':
            print(json.dumps(result, sort_keys=True), flush=True)
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(f'cache maintenance refused: {exc}', file=sys.stderr, flush=True)
        return 1


if __name__ == '__main__':
    sys.exit(main())
