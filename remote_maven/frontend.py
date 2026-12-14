"""Transfer bounded Vaadin-generated frontend files from a successful build."""
import os
from pathlib import Path
import stat
import tarfile
import tempfile

from .config import child
from .snapshot import ignored_outputs, manifest, source_names

PREFIX = 'user-app/src/main/frontend/generated/'
ARTIFACT = 'vaadin-generated.tar.gz'
MAX_FILES = 20000
MAX_BYTES = 128 * 1024 * 1024


def collect(workspace, destination):
    workspace = Path(workspace)
    root = child(workspace, PREFIX)
    if not root.is_dir() or root.is_symlink():
        return False
    if any(parent.is_symlink() for parent in root.parents if parent != workspace and parent.is_relative_to(workspace)):
        raise ValueError('generated frontend path contains a symlink')
    if not any((root / ('routes' + ext)).is_file() for ext in ('.tsx', '.ts', '.jsx', '.js')):
        return False
    paths, total = [], 0
    for directory, dirs, files in os.walk(root, followlinks=False):
        if any((Path(directory) / name).is_symlink() for name in dirs):
            raise ValueError('generated frontend contains a symlink')
        for name in files:
            path = Path(directory) / name
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode):
                raise ValueError('generated frontend contains a non-regular file')
            total += info.st_size
            paths.append(path)
            if len(paths) > MAX_FILES or total > MAX_BYTES:
                raise ValueError('generated frontend exceeds artifact limits')
    with tarfile.open(destination, 'w:gz') as archive:
        for path in sorted(paths):
            archive.add(path, arcname=str(path.relative_to(workspace)), recursive=False)
    Path(destination).chmod(0o600)
    return True


def restore(root, archive, expected_snapshot):
    root = Path(root)
    if manifest(root, source_names(root)) != expected_snapshot:
        raise ValueError('source changed before generated frontend restoration')
    with tempfile.TemporaryDirectory(prefix='sstack-vaadin-') as temporary:
        staging = Path(temporary)
        names, total = set(), 0
        with tarfile.open(archive, 'r:gz') as source:
            for item in source:
                if not item.isfile() or not item.name.startswith(PREFIX) or item.name in names:
                    raise ValueError('unsafe generated frontend artifact')
                target = child(staging, item.name)
                total += item.size
                names.add(item.name)
                if item.size < 0 or total > MAX_BYTES or len(names) > MAX_FILES:
                    raise ValueError('generated frontend exceeds artifact limits')
                target.parent.mkdir(parents=True, exist_ok=True)
                with source.extractfile(item) as inp, target.open('xb') as out:
                    while data := inp.read(65536):
                        out.write(data)
        if not any(PREFIX + 'routes' + ext in names for ext in ('.tsx', '.ts', '.jsx', '.js')):
            raise ValueError('generated frontend artifact has no routes')
        if ignored_outputs(root, names) != names or names.intersection(source_names(root)):
            raise ValueError('generated frontend would overwrite source files')
        for name in names:
            target = child(root, name)
            if any(parent.is_symlink() for parent in target.parents if parent != root and parent.is_relative_to(root)):
                raise ValueError('generated frontend destination contains a symlink')
            if target.is_symlink() or (target.exists() and (not target.is_file() or target.read_bytes() != (staging / name).read_bytes())):
                raise ValueError('generated frontend conflicts with existing local files: ' + name)
        if manifest(root, source_names(root)) != expected_snapshot:
            raise ValueError('source changed during generated frontend restoration')
        for name in sorted(names):
            target = child(root, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                with target.open('xb') as out:
                    out.write((staging / name).read_bytes())
