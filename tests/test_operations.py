"""Operational regression tests. All remote commands are mocked; encryption runs locally."""
import base64
import contextlib
import gzip
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
import deploy
import fetch
import verify_no_secrets as scanner
from zv import settings


def load_state_script(root):
    source = (APP / "scripts/state.sh").read_text().split("<<'PY'\n", 1)[1].rsplit("\nPY", 1)[0]
    source = source.rsplit("\ntry:\n    main()", 1)[0]
    module = {"__name__": "state_test"}
    exec(compile(source, "state.sh", "exec"), module)
    module["APP"] = root
    module["KEY"] = "fixture-" + "only-for-local-tests"
    return module


class StateOperations(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.remote = self.root / "remote"
        self.remote.mkdir()
        for directory in ("data/state", "data/raw"):
            (self.root / directory).mkdir(parents=True)
        self.saved = self.root / "data/state/state.json.gz"
        self.saved.write_bytes(gzip.compress(b'{"version":1}'))
        (self.root / "data/raw/shop.json.gz").write_bytes(gzip.compress(b'{"offers":[]}'))
        self.module = load_state_script(self.root)
        self.exists = False
        self.read_error = self.upload_error = False
        self.real_command = self.module["command"]
        self.module["command"] = self.command

    def tearDown(self):
        self.tmp.cleanup()

    def command(self, args, passphrase=False):
        if args[0] != "gh":
            return self.real_command(args, passphrase)
        code, stdout, stderr = 0, "", ""
        if args[1:3] == ["repo", "view"]:
            stdout = '{"nameWithOwner":"fixture/repo"}'
        elif args[1:3] == ["release", "view"]:
            if self.read_error:
                code, stderr = 1, "HTTP 503"
            elif not self.exists:
                code, stderr = 1, "release not found"
            else:
                stdout = json.dumps({"assets": [{"name": p.name, "size": p.stat().st_size} for p in self.remote.iterdir()]})
        elif args[1:3] == ["release", "create"]:
            self.exists = True
        elif args[1:3] == ["release", "upload"]:
            if self.upload_error:
                code, stderr = 1, "HTTP 503"
            else:
                source = Path(args[4])
                shutil.copyfile(source, self.remote / source.name)
        elif args[1:3] == ["release", "download"]:
            name, dest = args[args.index("--pattern") + 1], Path(args[args.index("--dir") + 1])
            shutil.copyfile(self.remote / name, dest / name)
        elif args[1:3] == ["release", "delete-asset"]:
            (self.remote / args[4]).unlink()
        else:
            raise AssertionError("unexpected external command")
        return subprocess.CompletedProcess(args, code, stdout, stderr)

    def run_state(self, mode):
        with patch.object(sys, "argv", ["state.sh", mode]), contextlib.redirect_stdout(io.StringIO()):
            self.module["main"]()

    def test_roundtrip_and_two_snapshot_retention(self):
        original = self.saved.read_bytes()
        self.run_state("push")
        self.saved.write_bytes(b"locally changed")
        self.run_state("pull")
        self.assertEqual(self.saved.read_bytes(), original)
        self.run_state("push")
        self.run_state("push")
        self.assertEqual(len(list(self.remote.glob("*.gpg"))), 2)

    def test_failed_upload_preserves_previous_asset(self):
        self.run_state("push")
        before = {p.name: p.read_bytes() for p in self.remote.iterdir()}
        self.upload_error = True
        with self.assertRaises(SystemExit):
            self.run_state("push")
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.remote.iterdir()})

    def test_corrupt_encrypted_state_never_replaces_local_state(self):
        self.run_state("push")
        encrypted = next(self.remote.glob("*.gpg"))
        body = bytearray(encrypted.read_bytes())
        body[-1] ^= 1
        encrypted.write_bytes(body)
        self.saved.write_bytes(b"keep this state")
        with self.assertRaises(SystemExit):
            self.run_state("pull")
        self.assertEqual(self.saved.read_bytes(), b"keep this state")

    def test_network_failure_is_not_first_run(self):
        self.exists, self.read_error = True, True
        before = self.saved.read_bytes()
        with self.assertRaises(SystemExit):
            self.run_state("pull")
        self.assertEqual(self.saved.read_bytes(), before)

    def test_missing_gpg_fails_before_remote_operation(self):
        real_which = shutil.which
        with patch.object(shutil, "which", side_effect=lambda name: None if name == "gpg" else real_which(name)):
            with self.assertRaisesRegex(SystemExit, "required state tool missing"):
                self.run_state("push")
        self.assertFalse(self.exists)

    def archive(self, name=None, symlink=False):
        target = self.root / "fixture.tar.gz"
        with tarfile.open(target, "w:gz") as archive:
            for directory in ("data/state", "data/raw"):
                item = tarfile.TarInfo(directory)
                item.type = tarfile.DIRTYPE
                archive.addfile(item)
            if name:
                item = tarfile.TarInfo(name)
                if symlink:
                    item.type, item.linkname = tarfile.SYMTYPE, "../../outside"
                    archive.addfile(item)
                else:
                    item.size = 3
                    archive.addfile(item, io.BytesIO(b"bad"))
        return target

    def test_archive_rejects_traversal_and_links(self):
        for name, symlink in (("data/state/../../escape", False), ("scripts/deploy.py", False), ("data/raw/link", True)):
            with self.subTest(name=name), self.assertRaises(SystemExit):
                self.module["validate_archive"](self.archive(name, symlink))

    def test_legacy_cbc_restore_is_still_supported(self):
        archive = self.root / "legacy.tar.gz"
        with tarfile.open(archive, "w:gz") as output:
            output.add(self.root / "data/state", arcname="data/state")
            output.add(self.root / "data/raw", arcname="data/raw")
        original = self.saved.read_bytes()
        result = self.real_command(["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000",
                                    "-salt", "-pass", "stdin", "-in", str(archive),
                                    "-out", str(self.remote / "state.enc")], passphrase=True)
        self.assertEqual(result.returncode, 0)
        self.exists = True
        self.saved.write_bytes(b"change")
        self.run_state("pull")
        self.assertEqual(self.saved.read_bytes(), original)


class DeployGuards(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.limits = dict(settings.limits())
        (self.root / "index.html").write_text("ok")

    def tearDown(self):
        self.tmp.cleanup()

    def test_per_file_size_is_enforced_before_upload(self):
        with (self.root / "oversized.bin").open("wb") as target:
            target.truncate(25 * 1024 * 1024 + 1)
        with self.assertRaisesRegex(SystemExit, "25 MiB"):
            deploy.checked_assets(self.root, self.limits)

    def test_total_size_and_symlinks_are_refused(self):
        with self.assertRaisesRegex(SystemExit, "max_build_bytes"):
            deploy.checked_assets(self.root, dict(self.limits, max_build_bytes=1))
        (self.root / "linked.html").symlink_to(self.root / "index.html")
        with self.assertRaisesRegex(SystemExit, "symlink"):
            deploy.checked_assets(self.root, self.limits)


class SecretScanCoverage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.dist = self.root / "dist"
        self.dist.mkdir()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / ".gitignore").write_text("dist/\n")

    def tearDown(self):
        self.tmp.cleanup()

    def check_fails(self, value=None):
        capture = io.StringIO()
        with patch.object(scanner, "APP", self.root), patch.object(scanner, "DIST", self.dist), \
             patch.object(sys, "argv", ["scan"]), \
             patch.dict(os.environ, {"GITHUB_ACTIONS": "true", "CJ_API_KEY": value or ""}, clear=True), \
             contextlib.redirect_stdout(capture), self.assertRaises(SystemExit):
            scanner.main()
        if value:
            self.assertNotIn(value, capture.getvalue())

    def test_filename_with_spaces_is_scanned(self):
        value = "fixture-" + "known-only-for-local-tests"
        (self.root / "file with spaces.txt").write_text(value)
        self.check_fails(value)

    def test_svg_and_encoded_credentials_are_scanned(self):
        value = "fixture/value+" + "only-for-local-tests"
        (self.dist / "art.svg").write_bytes(base64.b64encode(value.encode()))
        self.check_fails(value)

    def test_click_prefix_does_not_hide_unrecognised_credentials(self):
        (self.dist / "page.html").write_text("click link\n-----BEGIN " + "PRIVATE KEY-----")
        self.check_fails()

    def test_even_empty_private_files_cannot_be_published(self):
        (self.dist / ".env").touch()
        self.check_fails()


class FetchGuards(unittest.TestCase):
    def test_wrong_pid_is_refused_before_network(self):
        with patch.dict(os.environ, {"GITHUB_ACTIONS": "true", "CJ_API_KEY": "fixture-local-only",
                                     "CJ_CID": "1", "CJ_PID": "123"}), self.assertRaisesRegex(SystemExit, "CJ_PID differs"):
            fetch.main(["superzoo"])

    def test_retained_shop_data_counts_towards_offer_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw, state = root / "raw", root / "state"
            raw.mkdir()
            state.mkdir()
            for sid, count in (("a", 1), ("b", 4)):
                (raw / f"{sid}.json.gz").write_bytes(gzip.compress(json.dumps({"offers": [{}] * count}).encode()))
            before = (raw / "a.json.gz").read_bytes()
            shops = [{"id": sid, "advertiser": str(i + 1)} for i, sid in enumerate(("a", "b"))]
            limits = dict(settings.limits(), max_offers=5, max_gtin_queries=0)
            with patch.object(fetch, "RAW", raw), patch.object(fetch, "STATE", state), \
                 patch.object(settings, "shops", side_effect=lambda only=None: shops[:1] if only else shops), \
                 patch.object(settings, "limits", return_value=limits), \
                 patch.object(settings, "keywords", return_value={"keywords": []}), \
                 patch.object(fetch, "fetch_shop", return_value=([{}, {}, {}], {})), \
                 patch.object(fetch, "gtin_pass", return_value={}), \
                 patch.dict(os.environ, {"GITHUB_ACTIONS": "true", "CJ_API_KEY": "fixture-local-only",
                                         "CJ_CID": "1", "CJ_PID": settings.EXPECTED_PID}):
                self.assertEqual(fetch.main(["a"]), 3)
            self.assertEqual((raw / "a.json.gz").read_bytes(), before)
            report = json.loads((state / "fetch-report.json").read_text())
            self.assertEqual(report["shops"]["a"]["status"], "kept_previous:max_offers")


if __name__ == "__main__":
    unittest.main()
