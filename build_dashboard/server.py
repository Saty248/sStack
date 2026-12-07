"""Small, authenticated observer. Never import the build worker or its Store."""
import argparse
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import sqlite3
import statistics
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


ACTIVE = ('preparing', 'running', 'cleaning', 'cleanup_blocked')
BASE_FIELDS = 'seq,id,owner,state,created,started,updated,deadline'
FIELDS = """seq,id,owner,state,created,started,updated,deadline,
    json_extract(spec,'$.argv') AS argv,
    json_extract(spec,'$.snapshot.digest') AS snapshot,
    json_extract(result,'$.finished_at') AS finished,
    json_extract(result,'$.returncode') AS returncode,
    json_extract(result,'$.cleanup_verified') AS cleanup_verified,
    json_extract(result,'$.test_counts') AS test_counts,
    json_extract(result,'$.resources.build_peak_bytes') AS peak_bytes"""
GOALS = {'clean', 'validate', 'compile', 'test-compile', 'test', 'package',
         'verify', 'install', 'deploy', 'spotless:check', 'spotless:apply',
         'jacoco:report', 'jacoco:report-aggregate'}


def command(argv):
    """Show selected Maven arguments, never environment or arbitrary -D secrets."""
    if not isinstance(argv, list) or not all(isinstance(x, str) for x in argv):
        argv = []
    result = {'goals': [], 'threads': '1', 'modules': 'all reactor modules',
              'profiles': '', 'tests': ''}
    paired = {'-T': 'threads', '--threads': 'threads', '-pl': 'modules',
              '--projects': 'modules', '-P': 'profiles', '--activate-profiles': 'profiles'}
    i = 1
    while i < len(argv):
        token = argv[i]
        if token in paired and i + 1 < len(argv):
            result[paired[token]] = argv[i + 1][:240]
            i += 2
            continue
        if token in GOALS:
            result['goals'].append(token)
        elif token.startswith('-T') and len(token) > 2:
            result['threads'] = token[2:][:16]
        elif token.startswith('-P') and len(token) > 2:
            result['profiles'] = token[2:][:120]
        elif token.startswith(('-Dtest=', '-Dit.test=')):
            result['tests'] = token.split('=', 1)[1][:240]
        i += 1
    result['label'] = ' '.join(result['goals']) or 'Maven check'
    return result


def group_key(value):
    return json.dumps(value, sort_keys=True)


def summarize(rows):
    durations = [r['duration_seconds'] for r in rows]
    return {'count': len(rows), 'mean_seconds': statistics.mean(durations),
            'median_seconds': statistics.median(durations),
            'min_seconds': min(durations), 'max_seconds': max(durations)} if rows else None


def present(row, now):
    value = dict(row)
    value.pop('seq', None)
    argv = value.pop('argv')
    value['command'] = command(json.loads(argv) if argv else [])
    counts = value.get('test_counts')
    value['test_counts'] = json.loads(counts) if counts else None
    start, finish = value['started'], value['finished']
    end = finish if finish is not None else now if value['state'] in (*ACTIVE, 'queued') else value['updated']
    value['total_elapsed_seconds'] = max(0, end - value['created'])
    value['duration_seconds'] = max(0, finish - start) if start is not None and finish is not None else None
    value['elapsed_seconds'] = max(0, end - start) if start is not None and value['state'] in ACTIVE else value['duration_seconds']
    value['waiting_seconds'] = max(0, (start if start is not None else end) - value['created'])
    value['heartbeat_age_seconds'] = max(0, now - value['updated']) if value['state'] in ACTIVE else None
    return value


class Observer:
    def __init__(self, config):
        self.config = config
        self.root = Path(config['root'])
        self.database = self.root / 'jobs.sqlite3'
        self.lock = threading.Lock()
        self.cached = None
        self.cached_at = 0
        self.metadata = {}

    def snapshot(self):
        with self.lock:
            if self.cached is not None and time.monotonic() - self.cached_at < 5:
                return self.cached
            now = time.time()
            # mode=ro + query_only, short transactions and busy timeout. No schema,
            # PRAGMA journal_mode, ownership, service or queue mutations.
            db = sqlite3.connect(self.database.as_uri() + '?mode=ro', uri=True, timeout=.1)
            db.row_factory = sqlite3.Row
            try:
                db.execute('PRAGMA query_only=ON')
                db.execute('BEGIN')
                counts = dict(db.execute('SELECT state,count(*) FROM jobs GROUP BY state'))
                current = db.execute(f"SELECT {BASE_FIELDS} FROM jobs WHERE state IN ('queued','preparing','running','cleaning','cleanup_blocked') ORDER BY seq LIMIT 1000").fetchall()
                recent = db.execute(f"SELECT {BASE_FIELDS} FROM jobs WHERE state NOT IN ('queued','preparing','running','cleaning','cleanup_blocked') ORDER BY seq DESC LIMIT 50").fetchall()
                history = db.execute(f"SELECT {BASE_FIELDS} FROM jobs WHERE state='passed' AND started IS NOT NULL AND result IS NOT NULL ORDER BY seq DESC LIMIT 100").fetchall()
                seen = {row['id']: row for row in [*current, *recent, *history]}
                for job, row in seen.items():
                    previous = self.metadata.get(job)
                    # Source manifests can be megabytes. Extract them only for
                    # new jobs or state changes, not on each browser refresh.
                    if previous is None or previous['state'] != row['state']:
                        self.metadata[job] = dict(db.execute(f'SELECT {FIELDS} FROM jobs WHERE id=?', (job,)).fetchone())
                self.metadata = {job: self.metadata[job] for job in seen}
                def expand(rows):
                    return [{**self.metadata[row['id']], **dict(row)} for row in rows]
                current, recent, history = expand(current), expand(recent), expand(history)
            finally:
                db.close()
            current = [present(r, now) for r in current]
            recent = [present(r, now) for r in recent]
            history = [present(r, now) for r in history]
            history = [r for r in history if r['duration_seconds'] is not None
                       and r['returncode'] == 0 and r['cleanup_verified']]
            groups = {}
            for row in history:
                groups.setdefault(group_key(row['command']), []).append(row)
            averages = [{'command': items[0]['command'], **summarize(items)} for items in groups.values()]
            for row in current:
                row['historical'] = summarize(groups.get(group_key(row['command']), []))
            queued = [r for r in current if r['state'] == 'queued']
            for position, row in enumerate(queued, 1):
                row['position'] = position
            resources = {}
            group = self.config.get('cgroup_path')
            if group:
                for name in ('memory.current', 'memory.max', 'memory.swap.current', 'memory.swap.max'):
                    try:
                        value = (Path(group) / name).read_text().strip()
                        resources[name] = int(value) if value != 'max' else None
                    except (OSError, ValueError):
                        resources[name] = None
            self.cached = {'observed_at': now, 'counts': counts,
                           'active': [r for r in current if r['state'] != 'queued'],
                           'queued': queued, 'recent': recent,
                           'averages': sorted(averages, key=lambda r: -r['mean_seconds']),
                           'overall': summarize(history), 'resources': resources,
                           'runtime_limit_seconds': self.config.get('runtime_seconds', 5400)}
            self.cached_at = time.monotonic()
            return self.cached

    def progress(self, job):
        if not re.fullmatch('[a-f0-9]{32}', job):
            raise ValueError('invalid job ID')
        path = self.root / 'jobs' / job / 'maven.log'
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(fd, 'rb') as stream:
                stat = os.fstat(stream.fileno())
                stream.seek(max(0, stat.st_size - 65536))
                data = stream.read(65536).decode('utf-8', errors='replace')
        except FileNotFoundError:
            return {'lines': [], 'updated': None, 'bytes': 0}
        clean = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', data)
        # Only exact test milestones, not arbitrary logs, exception payloads,
        # stack traces, user data, callback URLs or command/environment dumps.
        pattern = r'\[INFO\] (?:Running [\w.$]+|Tests run: \d+, Failures: \d+, Errors: \d+, Skipped: \d+(?:, Time elapsed: [\d.]+ s -- in [\w.$]+)?|BUILD (?:SUCCESS|FAILURE))'
        lines = [line for line in clean.splitlines() if re.fullmatch(pattern, line)]
        return {'lines': lines[-20:], 'updated': stat.st_mtime, 'bytes': stat.st_size}


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 8

    def __init__(self, config):
        if config.get('host', '127.0.0.1') != '127.0.0.1':
            raise ValueError('dashboard must bind to IPv4 loopback')
        if not re.fullmatch('[a-f0-9]{64}', config.get('auth_sha256', '')):
            raise ValueError('authentication is required')
        self.observer = Observer(config)
        self.observer.snapshot()
        self.auth_hash = config['auth_sha256']
        self.slots = threading.BoundedSemaphore(8)
        self.page = Path(__file__).with_name('index.html').read_bytes()
        super().__init__(('127.0.0.1', config.get('port', 9186)), Handler)

    def get_request(self):
        sock, address = super().get_request()
        sock.settimeout(5)
        return sock, address

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()


class Handler(BaseHTTPRequestHandler):
    server_version = 'sStack-observer'

    def log_message(self, *args):
        pass

    def send(self, status, value, content_type='application/json'):
        data = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if status == 401:
            self.send_header('WWW-Authenticate', 'Basic realm="sStack builds", charset="UTF-8"')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == '/healthz':
            return self.send(200, {'ok': True})
        try:
            kind, encoded = self.headers.get('Authorization', '').split(' ', 1)
            raw = base64.b64decode(encoded, validate=True)
            valid = kind.lower() == 'basic' and hmac.compare_digest(hashlib.sha256(raw).hexdigest(), self.server.auth_hash)
        except (ValueError, TypeError):
            valid = False
        if not valid:
            return self.send(401, {'error': 'Sign in to view builds.'})
        try:
            if path == '/':
                return self.send(200, self.server.page, 'text/html; charset=utf-8')
            if path == '/api/status':
                data = self.server.observer.snapshot()
                return self.send(200, {**data, 'server_time': time.time()})
            match = re.fullmatch('/api/jobs/([a-f0-9]{32})/progress', path)
            if match:
                return self.send(200, self.server.observer.progress(match[1]))
            return self.send(404, {'error': 'Not found'})
        except (sqlite3.Error, OSError, ValueError, TypeError):
            return self.send(503, {'error': 'Build status temporarily unavailable; retry shortly.'})

    def do_POST(self):
        self.send(405, {'error': 'Read-only dashboard'})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    args = parser.parse_args()
    config = json.loads(args.config.read_text())
    server = Server(config)
    print(f'sStack dashboard listening on 127.0.0.1:{server.server_port}', flush=True)
    server.serve_forever()


if __name__ == '__main__':
    main()
