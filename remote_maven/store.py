"""Transactional FIFO jobs. Transport retries never duplicate execution."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sqlite3
import time
import uuid

from .config import digest, identifier

TERMINAL = {'passed', 'failed', 'source_changes_required', 'cancelled',
            'superseded', 'queue_timed_out', 'runtime_timed_out', 'interrupted'}


class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        path=self.root/'jobs.sqlite3'
        fd=os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        os.fchmod(fd,0o600); os.close(fd)
        for suffix in ('-wal','-shm','-journal'):
            sidecar=path.with_name(path.name+suffix)
            if sidecar.exists():
                fd=os.open(sidecar,os.O_RDWR|os.O_NOFOLLOW)
                os.fchmod(fd,0o600); os.close(fd)
        with self.transaction() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS jobs (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE,
                    owner TEXT NOT NULL, request_id TEXT NOT NULL, request_hash TEXT NOT NULL,
                    task TEXT, check_key TEXT NOT NULL, repository TEXT NOT NULL,
                    state TEXT NOT NULL, created REAL NOT NULL, deadline REAL NOT NULL,
                    started REAL, updated REAL NOT NULL, cancelled INTEGER NOT NULL DEFAULT 0,
                    spec TEXT NOT NULL, result TEXT,
                    UNIQUE(owner, request_id));
                CREATE TABLE IF NOT EXISTS events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT, job TEXT NOT NULL,
                    state TEXT NOT NULL, created REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS notifications (
                    job TEXT PRIMARY KEY, attempts INTEGER NOT NULL DEFAULT 0,
                    due REAL NOT NULL, delivered INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS callbacks (
                    owner TEXT NOT NULL, name TEXT NOT NULL, url TEXT NOT NULL,
                    PRIMARY KEY(owner,name));
            ''')

    @contextmanager
    def transaction(self,write=True):
        db = sqlite3.connect(self.root / 'jobs.sqlite3', timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('PRAGMA synchronous=FULL')
        db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def _event(self, db, job, state, now):
        db.execute('INSERT INTO events(job,state,created) VALUES(?,?,?)', (job, state, now))
        if state in TERMINAL or state == 'cleanup_blocked':
            db.execute('INSERT INTO notifications(job,due) VALUES(?,?) ON CONFLICT(job) DO UPDATE SET due=excluded.due,delivered=0,attempts=0', (job, now))

    def submit(self, owner, request, queue_seconds=21600):
        identifier(request['request_id'])
        now = time.time()
        hashed = digest(request)
        with self.transaction() as db:
            old = db.execute('SELECT * FROM jobs WHERE owner=? AND request_id=?',
                             (owner, request['request_id'])).fetchone()
            if old:
                if old['request_hash'] != hashed:
                    raise ValueError('request ID already used for different input')
                return old['id'], False
            accepting=db.execute("SELECT value FROM settings WHERE key='accepting'").fetchone()
            if accepting and accepting['value']=='0' and owner!='0':
                raise ValueError('new submissions are paused for maintenance; accepted jobs are preserved')
            if db.execute("SELECT count(*) FROM jobs WHERE state IN ('queued','preparing','running','cleaning')").fetchone()[0]>=1000:
                raise ValueError('queue capacity reached; no job was accepted')
            if request.get('task'):
                rows = db.execute('''SELECT id,spec FROM jobs WHERE owner=? AND repository=?
                    AND task=? AND check_key=? AND state='queued' ''',
                    (owner, request['repository'], request['task'], request['check_key'])).fetchall()
                for row in rows:
                    if json.loads(row['spec']).get('snapshot') == request.get('snapshot'):
                        continue  # A repeated check of identical source is a distinct invocation.
                    db.execute("UPDATE jobs SET state='superseded',updated=? WHERE id=?", (now, row['id']))
                    self._event(db, row['id'], 'superseded', now)
            job = uuid.uuid4().hex
            db.execute('''INSERT INTO jobs(id,owner,request_id,request_hash,task,check_key,
                repository,state,created,deadline,updated,spec) VALUES(?,?,?,?,?,?,?,'queued',?,?,?,?)''',
                (job, owner, request['request_id'], hashed, request.get('task'), request['check_key'],
                 request['repository'], now, now + queue_seconds, now, json.dumps(request)))
            self._event(db, job, 'queued', now)
        return job, True

    def get(self, owner, job):
        with self.transaction(write=False) as db:
            row = db.execute('SELECT * FROM jobs WHERE id=? AND owner=?', (job, owner)).fetchone()
            if not row:
                raise ValueError('job not found for this owner')
            value = dict(row)
            value['spec'] = json.loads(value['spec'])
            value['result'] = json.loads(value['result']) if value['result'] else None
            value['position'] = db.execute("SELECT count(*) FROM jobs WHERE state='queued' AND seq<=?",
                                           (row['seq'],)).fetchone()[0] if row['state'] == 'queued' else None
            return value

    def claim(self, max_concurrent_jobs=1):
        if type(max_concurrent_jobs) is not int or not 1 <= max_concurrent_jobs <= 2:
            raise ValueError('max_concurrent_jobs must be 1 or 2')
        now = time.time()
        with self.transaction() as db:
            for row in db.execute("SELECT id FROM jobs WHERE state='queued' AND deadline<=?", (now,)).fetchall():
                db.execute("UPDATE jobs SET state='queue_timed_out',updated=? WHERE id=?", (now, row['id']))
                self._event(db, row['id'], 'queue_timed_out', now)
            active = db.execute("SELECT count(*) FROM jobs WHERE state IN ('preparing','running','cleaning','cleanup_blocked')").fetchone()[0]
            if active >= max_concurrent_jobs:
                return None
            row = db.execute("SELECT * FROM jobs WHERE state='queued' ORDER BY seq LIMIT 1").fetchone()
            if row is None:
                return None
            db.execute("UPDATE jobs SET state='preparing',updated=? WHERE id=?", (now, row['id']))
            self._event(db, row['id'], 'preparing', now)
            return dict(row)

    def state(self, job, state, result=None):
        now = time.time()
        with self.transaction() as db:
            db.execute('UPDATE jobs SET state=?,updated=?,result=COALESCE(?,result),'
                       'started=CASE WHEN ?=\'running\' THEN COALESCE(started,?) ELSE started END WHERE id=?',
                       (state, now, json.dumps(result) if result is not None else None, state, now, job))
            self._event(db, job, state, now)

    def cancel(self, owner, job):
        with self.transaction() as db:
            row=db.execute('SELECT state FROM jobs WHERE owner=? AND id=?',(owner,job)).fetchone()
            if not row:
                raise ValueError('job not found for this owner')
            if row['state'] in TERMINAL:
                return
            db.execute('UPDATE jobs SET cancelled=1 WHERE owner=? AND id=?', (owner, job))
            if row['state'] == 'queued':
                db.execute("UPDATE jobs SET state='cancelled',updated=? WHERE id=? AND state='queued'",
                           (time.time(), job))
                self._event(db, job, 'cancelled', time.time())

    def expire(self):
        now=time.time()
        with self.transaction() as db:
            for row in db.execute("SELECT id FROM jobs WHERE state='queued' AND deadline<=?",(now,)).fetchall():
                db.execute("UPDATE jobs SET state='queue_timed_out',updated=? WHERE id=?",(now,row['id']))
                self._event(db,row['id'],'queue_timed_out',now)

    def recover(self):
        with self.transaction(write=False) as db:
            return [dict(row) for row in db.execute("SELECT * FROM jobs WHERE state IN ('preparing','running','cleaning','cleanup_blocked')")]

    def list(self, owner):
        with self.transaction(write=False) as db:
            return [dict(row) for row in db.execute('SELECT id,state,created,updated,started,deadline FROM jobs WHERE owner=? ORDER BY seq DESC LIMIT 100', (owner,))]
