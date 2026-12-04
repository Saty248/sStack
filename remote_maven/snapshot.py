"""Bounded source snapshots and reviewable source-change patches."""
import difflib
import hashlib
import os
from pathlib import Path
import stat
import subprocess
import tarfile
import tempfile

from .config import child, digest

MAX_FILES = 50000
MAX_BYTES = 256 * 1024 * 1024


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], stderr=subprocess.PIPE)


def private(name):
    parts = Path(name).parts
    return any(p in {'.git', '.ssh', '.t3', '.git-credentials', '.netrc', '.pypirc',
                     '.mavenrc', 'id_rsa', 'id_ed25519'} for p in parts) or any(
        (p == '.env' or p.startswith('.env.')) and p not in {'.env.example', '.env.template'} for p in parts)


def manifest(root, names):
    records = {}
    total = 0
    for name in sorted(set(names)):
        if private(name):
            continue
        path = child(root, name)
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(mode):
            target = os.readlink(path)
            if Path(target).is_absolute() or not path.resolve().is_relative_to(Path(root).resolve()):
                raise ValueError('snapshot symlink escapes source')
            records[name] = {'kind':'link', 'target':target}
        elif stat.S_ISREG(mode):
            if path.stat().st_size > MAX_BYTES:
                raise ValueError('snapshot file too large')
            data = path.read_bytes()
            total += len(data)
            if total > MAX_BYTES:
                raise ValueError('snapshot exceeds source limit')
            records[name] = {'kind':'file','mode':0o755 if mode & 0o111 else 0o644,
                             'sha256':hashlib.sha256(data).hexdigest(),'size':len(data)}
        else:
            raise ValueError('unsupported snapshot file')
        if len(records) > MAX_FILES:
            raise ValueError('too many source files')
    return {'files':records,'digest':digest(records)}


def source_names(root):
    if git(root, 'ls-files', '--unmerged', '-z'):
        raise ValueError('resolve index conflicts before snapshotting')
    if b'160000 ' in git(root, 'ls-files', '--stage', '-z'):
        raise ValueError('submodules require an explicit snapshot contract')
    return [os.fsdecode(v) for v in git(root, 'ls-files', '--cached', '--others', '--exclude-standard', '-z').split(b'\0') if v]


def capture(root, archive):
    names = source_names(root)
    before = manifest(root, names)
    with tarfile.open(archive, 'w:gz', dereference=False) as output:
        for name in before['files']:
            output.add(Path(root) / name, arcname=name, recursive=False)
    if manifest(root, source_names(root)) != before:
        raise ValueError('workspace changed while capturing snapshot; retry capture')
    return before


def extract(archive, target, expected):
    target = Path(target)
    target.mkdir(parents=True, mode=0o750)
    size = 0
    names = set()
    links = []
    with tarfile.open(archive, 'r:gz') as source:
        for item in source:
            path = child(target, item.name)
            if item.name in names or private(item.name):
                raise ValueError('duplicate or private snapshot path')
            names.add(item.name)
            if len(names) > MAX_FILES or item.size < 0:
                raise ValueError('invalid archive size')
            size += item.size
            if size > MAX_BYTES:
                raise ValueError('expanded snapshot exceeds source limit')
            path.parent.mkdir(parents=True, exist_ok=True)
            if item.issym():
                links.append((path, item.linkname))
            elif item.isfile():
                with source.extractfile(item) as inp, path.open('xb') as out:
                    while data := inp.read(65536):
                        out.write(data)
                    out.flush(); os.fsync(out.fileno())
                path.chmod(0o755 if item.mode & 0o111 else 0o644)
            elif not item.isdir():
                raise ValueError('unsupported archive entry')
        for path, link in links:
            if Path(link).is_absolute() or not (path.parent / link).resolve().is_relative_to(target.resolve()):
                raise ValueError('unsafe archive symlink')
            path.symlink_to(link)
    actual = manifest(target, expected['files'])
    if actual != expected or names != set(expected['files']):
        raise ValueError('snapshot manifest does not match uploaded bytes')
    for directory,_,_ in os.walk(target):
        fd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY)
        try: os.fsync(fd)
        finally: os.close(fd)


def ignored_outputs(root, names):
    if not names:
        return set()
    # Use Git's actual ignore rules from the immutable input, without adding
    # Git metadata to the build workspace or trusting build-generated rules.
    env={k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_CONFIG_GLOBAL=os.devnull,GIT_CONFIG_NOSYSTEM='1',GIT_TEMPLATE_DIR='')
    with tempfile.TemporaryDirectory(prefix='sstack-source-ignore-') as repository:
        subprocess.run(['git','init','--bare','--quiet',repository],env=env,check=True,
                       stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        result=subprocess.run(['git','--git-dir='+repository,'--work-tree='+str(Path(root).resolve()),
                               '-c','core.excludesFile='+os.devnull,'check-ignore','--no-index','--stdin','-z'],
                              input=b'\0'.join(os.fsencode(v) for v in names)+b'\0',
                              cwd=root,env=env,capture_output=True)
        if result.returncode not in (0,1):
            raise ValueError('cannot classify generated files against source ignore rules')
        return {os.fsdecode(v) for v in result.stdout.split(b'\0') if v}


def source_patch(before_root, after_root, expected):
    changed = []
    patches = []
    for name, old in expected['files'].items():
        before = Path(before_root) / name
        after = child(after_root, name)
        if old['kind'] != 'file':
            if not after.is_symlink() or os.readlink(after) != old['target']:
                changed.append(name)
            continue
        old_bytes = before.read_bytes()
        new_bytes = after.read_bytes() if after.is_file() and not after.is_symlink() else b''
        if new_bytes != old_bytes or not after.exists() or (after.stat().st_mode & 0o111 != 0) != (old['mode'] == 0o755):
            changed.append(name)
            try:
                patches.extend(difflib.unified_diff(old_bytes.decode().splitlines(True), new_bytes.decode().splitlines(True),
                                                  fromfile='a/'+name, tofile='b/'+name))
            except UnicodeDecodeError:
                patches.append('Binary source changed: '+name+'\n')
    known=set(expected['files'])
    added=[]
    for directory, subdirs, files in os.walk(after_root, followlinks=False):
        subdirs[:] = [v for v in subdirs if v not in {'target','node_modules','.git','.vaadin','.npm','.pnpm-store'}]
        for base in files:
            name=str((Path(directory)/base).relative_to(after_root))
            if name in known or private(name):
                continue
            added.append(name)
    ignored=ignored_outputs(before_root,added)
    for name in sorted(set(added)-ignored):
        path=child(after_root,name)
        if path.is_symlink() or not path.is_file():
            raise ValueError('unsupported generated source')
        changed.append(name)
        if path.stat().st_size>16*1024*1024:
            raise ValueError('generated source too large to review')
        try:
            patches.extend(difflib.unified_diff([],path.read_text().splitlines(True),fromfile='/dev/null',tofile='b/'+name))
        except UnicodeDecodeError:
            patches.append('New binary source: '+name+'\n')
    return changed, ''.join(patches)
