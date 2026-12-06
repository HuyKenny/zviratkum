#!/usr/bin/env python3
"""Fail if a secret value or a secret-looking string is in the repository files or in dist/.

The repository is PUBLIC. In CI the secret VALUES come from the environment (GitHub secrets); locally from
~/ai/credentials/. Values are never printed — only the file and the secret's NAME.

    python3 scripts/verify_no_secrets.py           # repo tracked files + dist/
    python3 scripts/verify_no_secrets.py --repo    # only files git would commit
"""
import base64
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote, quote_plus

APP = Path(__file__).resolve().parent.parent
DIST = Path(os.environ.get("ZV_DIST") or APP / "dist")
SECRET_NAMES = ["CJ_API_KEY", "CLOUDFLARE_API_TOKEN", "CF_API_TOKEN_ZVIRATKUM", "STATE_KEY", "CF_API_KEY", "CF_GLOBAL_API_KEY",
                "GH_TOKEN", "GITHUB_TOKEN"]
# public by design: CJ_PID / CID (in every affiliate link / not usable without the key), IndexNow key (served as a file)
PATTERNS = [
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "private key"),
    (r"\bAKIA[0-9A-Z]{16}\b", "AWS key"),
    (r"\bgh[pousr]_[A-Za-z0-9]{30,}\b", "GitHub token"),
    (r"\bxox[abpr]-[A-Za-z0-9-]{10,}", "Slack token"),
    (r"(?i)\b(api[_-]?key|apikey|secret|password|passwd|token)\b\s*[:=]\s*['\"][A-Za-z0-9_\-/+=]{16,}['\"]", "hard-coded credential"),
    (r"(?i)[?&](apiKey|api-key|token|access_token|hash)=[A-Za-z0-9_\-]{16,}", "credential in URL"),
]


def secret_values():
    vals = {}
    for n in SECRET_NAMES:
        v = os.environ.get(n, "")
        if len(v) >= 10:
            vals[n] = v
    try:                                   # shop feed URLs carry tokens: neither a whole URL nor its token may leak
        for k, u in json.loads(os.environ.get("FEEDS_JSON") or "{}").items():
            vals[f"FEEDS_JSON:{k}"] = u
            for i, tok in enumerate(re.findall(r"[A-Za-z0-9_\-]{20,}", u)):
                vals[f"FEEDS_JSON:{k}:token{i}"] = tok
    except ValueError:
        sys.exit("FEEDS_JSON is not valid JSON")
    cred = Path(os.environ.get("ZV_CRED_DIR", "/home/kenny/ai/credentials"))
    if not os.environ.get("GITHUB_ACTIONS") and cred.exists():
        for f in cred.glob(".*"):
            if f.is_file() and f.suffix in (".env", ".json", ".secret"):
                try:
                    text = f.read_text()
                except (UnicodeDecodeError, PermissionError):
                    continue
                for line in text.splitlines():
                    m = re.match(r"^([A-Z0-9_]+)=(.+)$", line.strip())
                    if m and m.group(1) not in ("SITE_URL", "CJ_PID", "CJ_CID", "INDEXNOW_KEY", "CF_ACCOUNT_ID", "CF_ZONE_ID", "CF_WORKERS_SUBDOMAIN",
                                                "WP_URL", "WP_USER", "FTP_HOST", "FTP_PORT", "FTP_USER", "CF_EMAIL", "EHUB_PUBLISHER_ID", "CJ_WEBSITE_ID",
                                                "DOGNET_EMAIL", "DOGNET_CHANNEL_CODE", "GA4_ID") and len(m.group(2).strip("\"' ")) >= 12:
                        vals[f"{f.name}:{m.group(1)}"] = m.group(2).strip("\"' ")
                if f.suffix == ".json":
                    try:
                        for k, v in json.loads(text).items():
                            if isinstance(v, str) and len(v) > 20:
                                vals[f"{f.name}:{k}"] = v
                    except Exception:
                        pass
    feeds = os.environ.get("FEEDS_JSON")
    if feeds:
        try:
            for k, v in json.loads(feeds).items():
                vals[f"FEEDS_JSON:{k}"] = v
        except ValueError:
            pass
    return vals


def files(repo_only):
    result = subprocess.run(["git", "ls-files", "-coz", "--exclude-standard"], cwd=APP, capture_output=True, text=True)
    if result.returncode:
        sys.exit("cannot enumerate repository files for secret scanning")
    out = [name for name in result.stdout.split("\0") if name]
    fs = [APP / f for f in out]
    if not repo_only and DIST.exists():
        fs += [p for p in DIST.rglob("*") if p.is_file() or p.is_symlink()]
    return list(dict.fromkeys(fs))


def encoded_values(vals):
    """The same credential may be URL-escaped or base64-encoded by a build tool."""
    result = {}
    for name, value in vals.items():
        if not isinstance(value, str) or len(value) < 10:
            continue
        result[name] = {value.encode(), quote(value, safe="").encode(), quote_plus(value, safe="").encode(),
                        base64.b64encode(value.encode())}
    return result


def main():
    repo_only = "--repo" in sys.argv
    vals = encoded_values(secret_values())
    bad = []
    for f in files(repo_only):
        rel = f.relative_to(APP) if f.is_relative_to(APP) else Path("dist") / f.relative_to(DIST)
        is_public = f.is_relative_to(DIST)
        if f.is_symlink():
            bad.append(f"{rel}: symlink is not a scannable public asset")
            continue
        if is_public:
            public_name = f.relative_to(DIST).as_posix()
            if (f.name.startswith(".env") or f.name == ".dev.vars" or f.name == "state.enc"
                    or f.suffix in (".pem", ".key", ".p12", ".sqlite", ".sqlite3", ".db", ".sql", ".gpg")
                    or public_name.startswith(("data/raw/", "data/state/", ".git/"))):
                bad.append(f"{rel}: private file type/path in public output")
        try:
            data = f.read_bytes()
        except (IsADirectoryError, FileNotFoundError):
            continue
        for name, forms in vals.items():
            if any(value in data for value in forms):
                bad.append(f"{rel}: contains the value of {name}")
        text = data.decode("utf-8", errors="replace")
        for rx, what in PATTERNS:
            for m in re.finditer(rx, text):
                bad.append(f"{rel}: looks like a {what}")
                break
    if bad:
        print("SECRET CHECK FAILED:\n  " + "\n  ".join(sorted(set(bad))[:50]))
        sys.exit(1)
    print(f"secret check ok ({len(vals)} secret values, {'repo' if repo_only else 'repo + dist'})")


if __name__ == "__main__":
    main()
