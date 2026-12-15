"""Admission and containment lifecycle, independent of the socket server.

Callers authenticate clients, serialize access, and arrange periodic ticks. This
module is not a complete service and is not suitable for deployment by itself.
"""
import threading

from .launcher import launch
from .containment import validate_host_view
from .queue import AdmissionQueue


class Coordinator:
    def __init__(self, groups, measurement, max_wait, healthy_seconds, *, clock, launcher=launch, view_validator=validate_host_view, cpu_checks=True, memory_mode="fixed", dynamic_memory_capacity_bytes=None, max_concurrent_builds=1):
        self.groups = groups
        self.measurement = measurement
        self.cpu_checks = cpu_checks
        self.memory_mode = memory_mode
        self.dynamic_memory_capacity_bytes = dynamic_memory_capacity_bytes
        self.queue = AdmissionQueue(max_wait, healthy_seconds, clock, max_concurrent_builds)
        self.launcher = launcher
        self.pending = {}
        self.processes = {}
        self.results = {}
        self.abandoned = set()
        self.lock = threading.RLock()
        # Reconciliation must finish before any request can enter the queue.
        view_validator()
        self.groups.reconcile()

    def submit(self, owner, project, uid, argv, env, *, nice, umask, stdin=None, stdout=None, stderr=None,
               override=False):
        with self.lock:
            exclusive = 'verify' in argv
            request_id = self.queue.submit(owner, project, override=override, exclusive=exclusive)
            self.pending[request_id] = (uid, project, argv, env, nice, umask, stdin, stdout, stderr)
            if override:
                self._launch(request_id)
            return request_id

    def _launch(self, request_id):
        try:
            uid, project, argv, env, nice, umask, stdin, stdout, stderr = self.pending.pop(request_id)
            self.processes[request_id] = self.launcher(
                self.groups, request_id, uid, project, argv, env,
                nice=nice, umask=umask, stdin=stdin, stdout=stdout, stderr=stderr)
        except Exception:
            # A launch failure can leave an untracked process or cgroup.
            self._record(request_id, {'state': 'failed', 'reason': 'launch or cleanup failed'})
            self.queue.release(request_id, False)

    def cancel(self, request_id):
        with self.lock:
            if not self.queue.cancel(request_id):
                return False
            self.pending.pop(request_id, None)
            self._record(request_id, {'state': 'cancelled'})
            return True

    def terminate(self, request_id, signum):
        """Signal current cgroup members and hold admission until cleanup."""
        with self.lock:
            if request_id not in self.processes:
                return False
            try:
                self.groups.signal_all(request_id, signum)
            except Exception:
                self.queue.release(request_id, False)
                raise
            return True

    def force_stop(self, request_id):
        """Kill a tracked cgroup without releasing its admission."""
        with self.lock:
            if request_id not in self.processes:
                return False
            try:
                self.groups.kill(request_id)
            except Exception:
                self.queue.release(request_id, False)
                raise
            return True

    def tick(self):
        """Reap verified-empty builds, expire requests, then fill available slots."""
        with self.lock:
            for request_id, process in list(self.processes.items()):
                if process.poll() is None:
                    continue
                try:
                    if self.groups.populated(request_id):
                        continue
                    self.groups.remove_empty(request_id)
                except Exception:
                    self.queue.release(request_id, False)
                    continue
                self.queue.release(request_id, True)
                self._record(request_id, {'state': 'finished', 'returncode': process.returncode})
                del self.processes[request_id]
            active_builds = len(self.queue.ordinary) + 1
            measurement = (self.measurement.for_active_builds(active_builds)
                           if hasattr(self.measurement, 'for_active_builds') else self.measurement)
            admitted, expired = self.queue.advance(measurement)
            for request_id in expired:
                self.pending.pop(request_id, None)
                self._record(request_id, {'state': 'timed_out'})
            if admitted is not None:
                self._launch(admitted)
            return admitted, expired

    def _record(self, request_id, result):
        if request_id in self.abandoned:
            self.abandoned.remove(request_id)
        else:
            self.results[request_id] = result

    def abandon(self, request_id):
        """Discard a disconnected client's result without releasing admission."""
        with self.lock:
            self.results.pop(request_id, None)
            if request_id in self.pending or request_id in self.processes:
                self.abandoned.add(request_id)

    def take_result(self, request_id):
        """Consume a finished request result; callers must verify ownership."""
        with self.lock:
            return self.results.pop(request_id, None)

    def status(self):
        with self.lock:
            status = self.queue.status()
            status['max_concurrent_builds'] = self.queue.max_concurrent_builds
            status['cpu_checks'] = self.cpu_checks
            status['memory_mode'] = self.memory_mode
            if self.memory_mode == 'dynamic':
                status['dynamic_memory_capacity_bytes'] = self.dynamic_memory_capacity_bytes
            return status
