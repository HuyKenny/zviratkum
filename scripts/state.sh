#!/usr/bin/env bash
# Standard OpenPGP encryption with integrity checks. Legacy OpenSSL CBC state can
# still be read during migration, but cannot provide an authentication guarantee.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
exec python3 - "$@" <<'PY'
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

APP = Path.cwd()
ROOTS = ("data/state", "data/raw", "data/weekly")
MAX_BYTES = 400_000_000
MAX_MEMBERS = 10_000
NEW_ASSET = re.compile(r"state-\d{8}T\d{12}Z\.gpg")
KEY = os.environ.get("STATE_KEY", "")


def fail(message):
    raise SystemExit(message)


def command(args, passphrase=False):
    env = {k: v for k, v in os.environ.items() if k != "STATE_KEY"}
    if passphrase:
        env.pop("GH_TOKEN", None)
        env.pop("GITHUB_TOKEN", None)
    return subprocess.run(args, input=(KEY + "\n") if passphrase else None,
                          capture_output=True, text=True, env=env)


def release():
    # Transport/authentication failures must never reset a previously saved state.
    if command(["gh", "repo", "view", "--json", "nameWithOwner"]).returncode:
        fail("cannot access repository metadata; previous state was not replaced")
    result = command(["gh", "release", "view", "state", "--json", "assets"])
    if result.returncode:
        if result.stderr.strip().lower() == "release not found":
            return None
        fail("cannot read state release; previous state was not replaced")
    try:
        assets = json.loads(result.stdout)["assets"]
        if not isinstance(assets, list):
            raise ValueError()
        return assets
    except (ValueError, KeyError, TypeError):
        fail("invalid state release metadata")


def crypt(source, target, home, decrypt=False, legacy=False):
    if legacy:
        args = ["openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-iter", "200000",
                "-pass", "stdin", "-in", str(source), "-out", str(target)]
    else:
        args = ["gpg", "--no-options", "--homedir", str(home), "--batch", "--yes", "--no-tty", "--no-autostart",
                "--pinentry-mode", "loopback", "--passphrase-fd", "0", "--no-symkey-cache",
                "--output", str(target)]
        args += ["--decrypt", str(source)] if decrypt else [
            "--symmetric", "--cipher-algo", "AES256", "--force-mdc", "--s2k-mode", "3",
            "--s2k-digest-algo", "SHA256", "--s2k-count", "65011712", "--compress-algo", "none", str(source)]
    if command(args, passphrase=True).returncode:
        fail("state decryption/integrity check failed" if decrypt else "state encryption failed")
    if target.stat().st_size > MAX_BYTES:
        fail("state exceeds size limit")


def validate_archive(path, target=None):
    """Validate all paths, types and bounds before extracting into a private directory."""
    size, seen, members = 0, set(), []
    with tarfile.open(path, "r:gz") as archive:
        for member in archive:
            name = member.name.rstrip("/")
            p = PurePosixPath(name)
            if (not name or p.is_absolute() or "\\" in name
                    or any(x in ("", ".", "..") for x in name.split("/"))
                    or not any(name == root or name.startswith(root + "/") for root in ROOTS)
                    or (name in ROOTS and not member.isdir())
                    or name in seen or not (member.isfile() or member.isdir())):
                fail("unsafe state archive member refused")
            seen.add(name)
            size += member.size
            members.append(member)
            if size > MAX_BYTES or len(members) > MAX_MEMBERS:
                fail("state archive exceeds extraction limit")
        if not {"data/state", "data/raw"}.issubset(seen):
            fail("incomplete state archive")
        if target is not None:
            for member in members:
                dest = target / member.name
                if member.isdir():
                    dest.mkdir(parents=True, exist_ok=True)
                else:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with archive.extractfile(member) as source, dest.open("xb") as output:
                        shutil.copyfileobj(source, output)


def restore(staged, backup):
    moved, installed = [], []
    try:
        for root in ROOTS:
            source, dest = staged / root, APP / root
            if not source.exists():
                continue
            if dest.is_symlink():
                fail("state directory must not be a symlink")
            if dest.exists():
                old = backup / root
                old.parent.mkdir(parents=True, exist_ok=True)
                os.replace(dest, old)
                moved.append((old, dest))
            os.replace(source, dest)
            installed.append(dest)
    except BaseException:
        for dest in reversed(installed):
            shutil.rmtree(dest)
        for old, dest in reversed(moved):
            os.replace(old, dest)
        raise


def main():
    mode = sys.argv[1] if len(sys.argv) == 2 else ""
    if mode not in ("pull", "push"):
        fail("usage: scripts/state.sh pull|push")
    if not KEY or "\n" in KEY or "\r" in KEY:
        fail("STATE_KEY missing or invalid")
    for tool in ("gh", "gpg", "openssl"):
        if not shutil.which(tool):
            fail(f"required state tool missing: {tool}")
    if (APP / "data").is_symlink():
        fail("data directory must not be a symlink")
    (APP / "data").mkdir(exist_ok=True)
    assets = release()
    with tempfile.TemporaryDirectory(prefix=".state-work-", dir=APP / "data") as tmp, \
            tempfile.TemporaryDirectory(prefix="zv-gpg-") as home_tmp:
        work = Path(tmp)
        # GnuPG's Unix socket path must stay short even in a deeply nested checkout.
        home = Path(home_tmp)
        archive = work / "state.tar.gz"
        if mode == "pull":
            if assets is None:
                print("no previous state release (first run)")
                return
            candidates = sorted(a["name"] for a in assets if NEW_ASSET.fullmatch(a.get("name", "")))
            name = candidates[-1] if candidates else "state.enc"
            asset = next((a for a in assets if a.get("name") == name), None)
            if not asset or not isinstance(asset.get("size"), int) or asset["size"] > MAX_BYTES:
                fail("state release has no valid bounded archive")
            if command(["gh", "release", "download", "state", "--pattern", name, "--dir", str(work)]).returncode:
                fail("state download failed; previous state was not replaced")
            encrypted = work / name
            if not encrypted.is_file() or encrypted.stat().st_size != asset["size"]:
                fail("state download size mismatch")
            legacy = name == "state.enc"
            crypt(encrypted, archive, home, decrypt=True, legacy=legacy)
            staged = work / "restore"
            staged.mkdir()
            validate_archive(archive, staged)
            restore(staged, work / "backup")
            print("legacy state restored (CBC has no authentication); next save migrates to GnuPG"
                  if legacy else "authenticated state restored")
            return

        for root in ("data/state", "data/raw"):
            if not (APP / root).is_dir():
                fail("state directories missing; nothing uploaded")
        with tarfile.open(archive, "w:gz") as output:
            for root in ROOTS:
                source = APP / root
                if not source.exists():
                    continue
                if source.is_symlink() or any(p.is_symlink() for p in source.rglob("*")):
                    fail("state symlink refused")
                output.add(source, arcname=root)
        validate_archive(archive)
        name = "state-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".gpg"
        encrypted = work / name
        crypt(archive, encrypted, home)
        checked = work / "checked.tar.gz"
        crypt(encrypted, checked, home, decrypt=True)
        validate_archive(checked)
        if assets is None:
            if command(["gh", "release", "create", "state", "--title", "build state (encrypted)",
                        "--notes", "Encrypted catalogue state between builds. Not a software release.", "--latest=false"]).returncode:
                fail("cannot create state release")
        # Unique upload and confirmation precede pruning; never clobber the last valid archive.
        if command(["gh", "release", "upload", "state", str(encrypted)]).returncode:
            fail("state upload failed; previous archive remains")
        latest = release() or []
        if not any(a.get("name") == name and a.get("size") == encrypted.stat().st_size for a in latest):
            fail("uploaded state not confirmed; previous archive remains")
        snapshots = sorted(a["name"] for a in latest if NEW_ASSET.fullmatch(a.get("name", "")))
        old = snapshots[:-2]
        if len(snapshots) >= 2 and any(a.get("name") == "state.enc" for a in latest):
            old.append("state.enc")
        for item in old:
            if command(["gh", "release", "delete-asset", "state", item, "--yes"]).returncode:
                fail("state saved, but old archive cleanup failed")
        print(f"authenticated state saved ({encrypted.stat().st_size} bytes); at most two snapshots retained")


try:
    main()
except (OSError, ValueError, tarfile.TarError, KeyError, TypeError):
    fail("state operation failed; no unverified archive was restored")
PY
