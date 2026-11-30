"""In-memory admission bookkeeping. Process containment is the caller's duty."""
from collections import deque
from dataclasses import dataclass
from threading import RLock
import time
import uuid


@dataclass
class Request:
    id: str
    owner: str
    project: str
    created: float
    deadline: float
    override: bool = False
    reason: str = 'queued'
    healthy_since: float | None = None
    started: float | None = None


class AdmissionQueue:
    """Serialize FIFO transitions; callers must prove cleanup before release."""
    def __init__(self, max_wait, healthy_seconds, clock=time.monotonic):
        if max_wait <= 0 or healthy_seconds <= 0:
            raise ValueError('wait and healthy interval must be positive')
        self.max_wait = max_wait
        self.healthy_seconds = healthy_seconds
        self.clock = clock
        self.lock = RLock()
        self.waiting = deque()
        self.running = {}
        self.ordinary = None
        self.blocked = None

    def submit(self, owner, project, override=False):
        with self.lock:
            now = self.clock()
            request = Request(uuid.uuid4().hex, owner, project, now, now + self.max_wait, override)
            if override:
                request.started = now
                request.reason = 'emergency override'
                self.running[request.id] = request
            else:
                self.waiting.append(request)
            return request.id

    def cancel(self, request_id):
        with self.lock:
            for request in self.waiting:
                if request.id == request_id:
                    self.waiting.remove(request)
                    return True
            return False

    def advance(self, measurement):
        """Expire requests and evaluate the head. measurement returns (bool, reason).

        A measurement failure resets the healthy interval and keeps the queue closed.
        The returned id has been reserved; it remains reserved until release.
        """
        with self.lock:
            now = self.clock()
            expired = [r.id for r in self.waiting if now >= r.deadline]
            self.waiting = deque(r for r in self.waiting if now < r.deadline)
            if not self.waiting:
                return None, expired
            head = self.waiting[0]
            if self.blocked or self.ordinary is not None:
                head.healthy_since = None
                head.reason = self.blocked or 'another build is running'
                return None, expired
            try:
                healthy, reason = measurement()
                if type(healthy) is not bool or not isinstance(reason, str):
                    raise ValueError('invalid resource measurement')
            except Exception as exc:
                healthy, reason = False, 'resource measurement unavailable: ' + str(exc)
            now = self.clock()
            if now >= head.deadline:
                self.waiting.popleft()
                expired.append(head.id)
                return None, expired
            head.reason = reason
            if not healthy:
                head.healthy_since = None
                return None, expired
            if head.healthy_since is None:
                head.healthy_since = now
            if now - head.healthy_since < self.healthy_seconds:
                head.reason = 'waiting for sustained healthy resources'
                return None, expired
            self.waiting.popleft()
            head.started = now
            head.reason = 'running'
            self.ordinary = head.id
            self.running[head.id] = head
            return head.id, expired

    def release(self, request_id, cleanup_verified):
        with self.lock:
            if request_id not in self.running:
                raise KeyError(request_id)
            if not cleanup_verified:
                self.blocked = 'cleanup uncertain; administrator investigation required'
                return
            del self.running[request_id]
            if self.ordinary == request_id:
                self.ordinary = None

    def status(self):
        with self.lock:
            now = self.clock()
            def view(r):
                return {'id': r.id, 'owner': r.owner, 'project': r.project,
                        'command': 'Maven', 'override': r.override,
                        'reason': r.reason, 'elapsed_seconds': max(0, now - r.created),
                        'remaining_seconds': max(0, r.deadline - now) if r.started is None else None}
            return {'blocked': self.blocked,
                    'running': [view(r) for r in self.running.values()],
                    'waiting': [view(r) for r in self.waiting]}
