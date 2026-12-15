"""Fail-closed Linux resource sampling for a future Maven coordinator.

CPU thresholds use PSI's ten-second average of time with runnable tasks stalled.
This module does not launch or coordinate builds.
"""
import json
import math
from pathlib import Path


class ResourceError(Exception):
    """Configuration or a required measurement is unavailable or invalid."""


def parse_config(text, label='<configuration>'):
    try:
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError('configuration must be an object')
        cpu_checks = data.get('cpu_checks', True)
        if type(cpu_checks) is not bool:
            raise ValueError('cpu_checks must be true or false')
        memory_mode = data.get('memory_mode', 'fixed')
        if memory_mode not in ('fixed', 'dynamic'):
            raise ValueError('memory_mode must be fixed or dynamic')
        max_concurrent_builds = data.get('max_concurrent_builds', 1)
        if type(max_concurrent_builds) is not int or not 1 <= max_concurrent_builds <= 2:
            raise ValueError('max_concurrent_builds must be 1 or 2')
        required = {'min_available_bytes', 'healthy_seconds', 'max_wait_seconds'}
        if 'memory_mode' in data:
            required.add('memory_mode')
        if 'max_concurrent_builds' in data:
            required.add('max_concurrent_builds')
        if memory_mode == 'dynamic':
            required.add('dynamic_memory_capacity_bytes')
        if cpu_checks:
            required |= {'max_cpu_pressure_percent', 'min_cpu_idle_percent'}
        if 'cpu_checks' in data:
            required.add('cpu_checks')
        if set(data) != required:
            raise ValueError('expected exactly: ' + ', '.join(sorted(required)))
        for name, value in data.items():
            if name in ('cpu_checks', 'memory_mode', 'max_concurrent_builds'):
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(name + ' must be a finite number')
        if memory_mode == 'dynamic':
            capacity = data['dynamic_memory_capacity_bytes']
            if type(capacity) is not int or capacity <= 0:
                raise ValueError('dynamic_memory_capacity_bytes must be a positive integer')
        if data["min_available_bytes"] <= 0 or data["healthy_seconds"] <= 0 or data["max_wait_seconds"] <= 0:
            raise ValueError("memory and time thresholds must be positive")
        if cpu_checks:
            if not 0 <= data["max_cpu_pressure_percent"] <= 100:
                raise ValueError("CPU pressure threshold must be between 0 and 100")
            if not 0 <= data["min_cpu_idle_percent"] <= 100:
                raise ValueError("CPU idle threshold must be between 0 and 100")
        if data["healthy_seconds"] >= data["max_wait_seconds"]:
            raise ValueError("healthy_seconds must be less than max_wait_seconds")
        return data
    except (OSError, ValueError, TypeError, OverflowError) as exc:
        raise ResourceError(f"invalid configuration {label}: {exc}") from exc


def load_config(path):
    try:
        text = Path(path).read_text()
    except OSError as exc:
        raise ResourceError(f"invalid configuration {path}: {exc}") from exc
    return parse_config(text, path)


def _read(path):
    try:
        return Path(path).read_text()
    except OSError as exc:
        raise ResourceError(f"cannot read {path}: {exc}") from exc


def _pressure(path):
    try:
        lines = _read(path).splitlines()
        line = next(line for line in lines if line.startswith("some "))
        fields = dict(field.split("=", 1) for field in line.split()[1:])
        value = float(fields["avg10"])
        if not math.isfinite(value) or not 0 <= value <= 100:
            raise ValueError("pressure outside 0..100")
        return value
    except (StopIteration, KeyError, ValueError) as exc:
        raise ResourceError(f"invalid CPU pressure in {path}: {exc}") from exc


def sample(config, proc=Path('/proc'), cgroup=Path('/sys/fs/cgroup'), required_available_bytes=None):
    """Return (healthy, reason). Require a full cgroup v2 mount at its root.

    The caller must verify that its cgroup namespace exposes every applicable
    ancestor; this function cannot detect hidden host ancestors.
    """
    try:
        lines = _read(proc / 'meminfo').splitlines()
        def memory_value(name):
            values = [line.split() for line in lines if line.startswith(name + ':')]
            if len(values) != 1 or len(values[0]) != 3 or values[0][2] != 'kB':
                raise ValueError(f'invalid {name}')
            value = int(values[0][1]) * 1024
            if value < 0:
                raise ValueError(f'negative {name}')
            return value
        available = memory_value('MemAvailable')
        dynamic = config.get('memory_mode', 'fixed') == 'dynamic'
        if dynamic:
            capacity = config.get('dynamic_memory_capacity_bytes')
            if type(capacity) is not int or capacity <= 0:
                raise ValueError('invalid dynamic memory capacity')
            total = memory_value('MemTotal')
            if available > total:
                raise ValueError('MemAvailable exceeds MemTotal')
            used = total - available
            available = max(0, capacity - used)
        entries = _read(proc / 'self/cgroup').splitlines()
        paths = [line[3:] for line in entries if line.startswith('0::')]
        if len(paths) != 1 or not paths[0].startswith('/') or '..' in Path(paths[0]).parts:
            raise ValueError('expected one valid cgroup v2 path')
        current = cgroup / paths[0].lstrip('/')
        check_cpu = config.get('cpu_checks', True)
        pressures = [_pressure(proc / 'pressure/cpu')] if check_cpu else []
        while True:
            # The cgroup v2 root has no parent-enforced memory or CPU limit.
            if current != cgroup:
                used = int(_read(current / 'memory.current').strip())
                if used < 0:
                    raise ValueError('negative cgroup memory usage')
                for filename in ('memory.max', 'memory.high'):
                    limit = _read(current / filename).strip()
                    if limit != 'max':
                        limit = int(limit)
                        if limit < 0:
                            raise ValueError(f'negative cgroup {filename} limit')
                        available = min(available, max(0, limit - used))
                if check_cpu:
                    # PSI alone does not establish whether quota throttling is healthy.
                    quota = _read(current / 'cpu.max').split()
                    if len(quota) != 2 or int(quota[1]) <= 0 or (quota[0] != 'max' and int(quota[0]) <= 0):
                        raise ValueError('invalid cpu.max')
                    if quota[0] != 'max':
                        raise ResourceError(f'finite CPU quota at {current} is unsupported; refusing admission')
            if check_cpu:
                pressures.append(_pressure(current / 'cpu.pressure'))
            if current == cgroup:
                break
            current = current.parent
        threshold = config['min_available_bytes'] if required_available_bytes is None else required_available_bytes
        if available < threshold:
            kind = 'estimated dynamic memory headroom' if dynamic else 'available memory'
            return False, f'{kind} {available} bytes below {threshold}'
        if check_cpu:
            pressure = max(pressures)
            if pressure > config['max_cpu_pressure_percent']:
                return False, f'CPU pressure {pressure:.2f}% exceeds {config["max_cpu_pressure_percent"]}%'
        return True, 'resources healthy (dynamic memory estimate)' if dynamic else 'resources healthy'
    except (ValueError, StopIteration, KeyError, OverflowError) as exc:
        raise ResourceError(f'invalid or unsupported resource measurement: {exc}') from exc


def _cpus(text):
    result = set()
    try:
        for item in text.strip().split(','):
            parts = item.split('-')
            if len(parts) == 1:
                first = last = int(parts[0])
            elif len(parts) == 2:
                first, last = map(int, parts)
            else:
                raise ValueError('invalid CPU range')
            if first < 0 or last < first or last > 1048575:
                raise ValueError('invalid CPU range')
            result.update(range(first, last + 1))
        if not result:
            raise ValueError('empty CPU set')
        return result
    except ValueError as exc:
        raise ResourceError(f'invalid effective CPU set: {exc}') from exc


class ResourceMonitor:
    """Sample memory, pressure and CPU idle on host and allowed CPUs."""
    def __init__(self, config, proc=Path('/proc'), cgroup=Path('/sys/fs/cgroup')):
        self.config, self.proc, self.cgroup = config, proc, cgroup
        self.previous = None

    def _cpu_snapshot(self):
        entries = [line[3:] for line in _read(self.proc / 'self/cgroup').splitlines()
                   if line.startswith('0::')]
        if len(entries) != 1 or not entries[0].startswith('/') or '..' in Path(entries[0]).parts:
            raise ResourceError('invalid cgroup path for CPU measurement')
        allowed = _cpus(_read(self.cgroup / entries[0].lstrip('/') / 'cpuset.cpus.effective'))
        counters = {}
        try:
            for line in _read(self.proc / 'stat').splitlines():
                fields = line.split()
                if not fields or not (fields[0] == 'cpu' or
                                      (fields[0].startswith('cpu') and fields[0][3:].isdigit())):
                    continue
                values = [int(value) for value in fields[1:9]]
                if len(values) < 4 or any(value < 0 for value in values):
                    raise ValueError('invalid CPU counters')
                counters[fields[0]] = (sum(values), values[3])
            if 'cpu' not in counters or any('cpu' + str(cpu) not in counters for cpu in allowed):
                raise ValueError('host or allowed CPU counters unavailable')
            selected = [counters['cpu' + str(cpu)] for cpu in allowed]
            return frozenset(allowed), counters['cpu'], (sum(v[0] for v in selected), sum(v[1] for v in selected))
        except ValueError as exc:
            raise ResourceError(f'invalid CPU measurement: {exc}') from exc

    def __call__(self, active_builds=1):
        if type(active_builds) is not int or not 1 <= active_builds <= 2:
            raise ValueError('active_builds must be 1 or 2')
        # Current headroom already subtracts all active work from host and
        # cgroup limits; preserve the configured reserve for each admission.
        required = self.config['min_available_bytes']
        if self.config.get('cpu_checks', True) is False:
            return sample(self.config, self.proc, self.cgroup, required)
        try:
            snapshot = self._cpu_snapshot()
            previous, self.previous = self.previous, snapshot
            healthy, reason = sample(self.config, self.proc, self.cgroup, required)
            if previous is None or previous[0] != snapshot[0]:
                return False, 'waiting for CPU idle baseline'
            idle_values = []
            for old, new in zip(previous[1:], snapshot[1:]):
                total, idle = new[0] - old[0], new[1] - old[1]
                if total <= 0 or idle < 0 or idle > total:
                    raise ResourceError('CPU counters unavailable or changed; waiting for a new baseline')
                idle_values.append(100 * idle / total)
            idle = min(idle_values)
            if not healthy:
                return False, reason
            if idle < self.config['min_cpu_idle_percent']:
                return False, f'CPU idle {idle:.2f}% below {self.config["min_cpu_idle_percent"]}%'
            return True, reason
        except ResourceError:
            self.previous = None
            raise

    def for_active_builds(self, active_builds):
        return lambda: self(active_builds)
