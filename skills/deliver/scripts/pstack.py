#!/usr/bin/env python3
"""Check or refresh the unmodified, commit-pinned pstack bundle."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import tarfile
import tempfile
import urllib.request

VENDOR = Path(__file__).resolve().parents[1] / "vendor"
REPOSITORY = "https://github.com/cursor/plugins"
REQUIRED = (
    "LICENSE", "plugin.json", "skills/swarm/SKILL.md", "skills/arena/SKILL.md",
    "skills/interrogate/SKILL.md", "skills/poteto-mode/SKILL.md",
)


def hashes(root):
    files = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError("Unexpected symlink: " + str(path))
        if path.is_file():
            files[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    for name in REQUIRED:
        if name not in files:
            raise ValueError("Incomplete pstack bundle: missing " + name)
    return files


def check(vendor=VENDOR):
    manifest = json.loads((vendor / "pstack-source.json").read_text())
    if manifest.get("repository") != REPOSITORY or not re.fullmatch(r"[a-f0-9]{40}", manifest.get("ref", "")):
        raise ValueError("pstack source must identify its repository and full commit SHA")
    actual = hashes(vendor / "pstack")
    if actual != manifest.get("files"):
        raise ValueError("pstack files differ from the pinned manifest; inspect local changes before refreshing")
    return manifest


def refresh(ref, archive=None, vendor=VENDOR):
    if not re.fullmatch(r"[a-f0-9]{40}", ref):
        raise ValueError("Use a full upstream commit SHA, not a moving branch or tag")
    if (vendor / "pstack").exists() or (vendor / "pstack-source.json").exists():
        check(vendor)
    vendor.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".pstack-import-", dir=vendor) as directory:
        stage = Path(directory)
        if archive is None:
            archive = stage / "plugins.tar.gz"
            with urllib.request.urlopen("https://codeload.github.com/cursor/plugins/tar.gz/" + ref,
                                        timeout=30) as response, archive.open("wb") as outgoing:
                shutil.copyfileobj(response, outgoing)
        source = stage / "pstack"
        source.mkdir()
        prefix = "plugins-" + ref + "/pstack/"
        with tarfile.open(archive) as bundle:
            for member in bundle:
                if not member.name.startswith(prefix):
                    continue
                relative = PurePosixPath(member.name[len(prefix):])
                if relative.is_absolute() or ".." in relative.parts or "\\" in str(relative):
                    raise ValueError("Unsafe archive path: " + member.name)
                if member.isdir():
                    continue
                if not member.isfile():
                    raise ValueError("Unsupported archive entry: " + member.name)
                target = source.joinpath(*relative.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                with bundle.extractfile(member) as incoming, target.open("xb") as outgoing:
                    shutil.copyfileobj(incoming, outgoing)
                target.chmod(0o755 if member.mode & 0o111 else 0o644)
        manifest = {
            "repository": REPOSITORY, "subdirectory": "pstack", "ref": ref,
            "license": "MIT", "changes": "none; host integration lives outside this tree",
            "files": hashes(source),
        }
        staged_manifest = stage / "pstack-source.json"
        staged_manifest.write_text(json.dumps(manifest, indent=2) + "\n")
        destination = vendor / "pstack"
        backup = stage / "previous-pstack"
        existed = destination.exists()
        if existed:
            destination.rename(backup)
        try:
            source.rename(destination)
            staged_manifest.replace(vendor / "pstack-source.json")
        except OSError:
            if destination.exists():
                shutil.rmtree(destination)
            if existed:
                backup.rename(destination)
            raise
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--check", action="store_true")
    operation.add_argument("--ref", help="Full upstream commit SHA to import")
    parser.add_argument("--archive", type=Path, help="Optional GitHub source archive for that commit")
    args = parser.parse_args()
    if args.archive and not args.ref:
        parser.error("--archive requires --ref")
    try:
        manifest = check() if args.check else refresh(args.ref, args.archive)
    except (OSError, ValueError, tarfile.TarError) as error:
        parser.exit(1, str(error) + "\n")
    print("pstack " + manifest["ref"] + ": " + str(len(manifest["files"])) + " files verified")


if __name__ == "__main__":
    main()
