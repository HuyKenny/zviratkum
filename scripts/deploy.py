#!/usr/bin/env python3
"""Deploy dist/ as Workers static assets - no Worker script, no binding, so no request is ever billed.

    python3 scripts/deploy.py staging       # Worker "zviratkum-staging" on workers.dev (noindex build)
    python3 scripts/deploy.py production    # Worker "zviratkum" on zviratkum.cz/* + www.zviratkum.cz/*
    python3 scripts/deploy.py rollback      # list the last versions of the production Worker (then: versions deploy <id>@100%)

Workers Free allows 20 000 files per version (checked 6. 12. 2026); we stop at max_build_files from config/limits.json.
Two phases: `versions upload` (nothing served yet), then `versions deploy` - a failed upload leaves the live version untouched.
Needs CLOUDFLARE_API_TOKEN (scoped: Workers Scripts Edit + Workers Routes Edit on zviratkum.cz) + CLOUDFLARE_ACCOUNT_ID.
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "scripts"))
from zv import settings  # noqa: E402

DIST = APP / "dist"
WRANGLER = "wrangler@4.151.3"
ZONE = "zviratkum.cz"
FORBIDDEN = ("main", "d1_databases", "kv_namespaces", "r2_buckets", "durable_objects", "queues", "services", "ai", "browser",
             "vectorize", "hyperdrive", "analytics_engine_datasets", "triggers", "cron", "workflows", "images")


def wrangler(cfg, cmd, capture=False):
    """Cost guard: refuse anything but plain static assets (code, storage or crons are billed / count against Free limits)."""
    bad = [k for k in FORBIDDEN if k in cfg]
    if bad:
        sys.exit(f"refusing to deploy: billed features in config: {bad}")
    if set(cfg.get("assets", {})) - {"directory", "html_handling", "not_found_handling"}:
        sys.exit("refusing to deploy: unexpected assets options (run_worker_first etc.)")
    path = APP / f".wrangler-{cfg['name']}.json"
    path.write_text(json.dumps(cfg, indent=1))
    try:
        return subprocess.run(["npx", "--yes", WRANGLER, *cmd, "--config", str(path)], cwd=APP, capture_output=capture, text=capture)
    finally:
        path.unlink(missing_ok=True)


def cfg_for(env):
    name = "zviratkum" if env == "production" else "zviratkum-staging"
    cfg = {"name": name, "compatibility_date": "2026-10-01", "preview_urls": False, "observability": {"enabled": False},
           "assets": {"directory": str(DIST), "html_handling": "auto-trailing-slash", "not_found_handling": "404-page"}}
    if env == "production":
        cfg["workers_dev"] = False
        cfg["routes"] = [{"pattern": f"{ZONE}/*", "zone_name": ZONE}, {"pattern": f"www.{ZONE}/*", "zone_name": ZONE}]
    else:
        cfg["workers_dev"] = True
    return cfg


def main():
    env = sys.argv[1] if len(sys.argv) > 1 else "staging"
    if env == "rollback":
        wrangler(cfg_for("production"), ("versions", "list"))
        print("roll back with: npx wrangler versions deploy <version-id>@100% --name zviratkum")
        return
    if env not in ("staging", "production"):
        sys.exit("usage: deploy.py staging|production|rollback")
    limits = settings.limits()
    files = [p for p in DIST.rglob("*") if p.is_file()]
    if not files:
        sys.exit("dist/ is empty - nothing deployed, the live version stays")
    if len(files) > limits["max_build_files"]:
        sys.exit(f"{len(files)} files > max_build_files {limits['max_build_files']} - nothing deployed")
    robots = (DIST / "robots.txt").read_text()
    if env == "production" and "Disallow: /\n" in robots:
        sys.exit("production deploy of a noindex (staging/local) build refused - build with ZV_ENV=production")
    if env == "staging" and "Disallow: /\n" not in robots:
        sys.exit("staging deploy of an indexable build refused - build with ZV_ENV=staging")
    print(f"dist: {len(files)} files")
    cfg = cfg_for(env)
    r = wrangler(cfg, ("versions", "upload", "--message", "zviratkum build"), capture=True)
    out = (r.stdout or "") + (r.stderr or "")
    m = re.search(r"Worker Version ID:\s*([0-9a-f-]{36})", out)
    if not m:
        if re.search(r"does not (yet )?exist|10007", out):        # first deploy creates the Worker (+ routes) directly
            if wrangler(cfg, ("deploy",)).returncode:
                sys.exit("first deploy failed")
            print("first deploy done")
            return
        print(out[-1500:])
        sys.exit("version upload failed - the live version stays")
    version = m.group(1)
    for attempt in range(4):        # a fresh version can be "not found" for a few seconds
        if not wrangler(cfg, ("versions", "deploy", f"{version}@100%", "--yes", "--message", "zviratkum build")).returncode:
            break
        time.sleep(15 * (attempt + 1))
    else:
        sys.exit("activating the version failed - the previous version stays live")
    if env == "production" and wrangler(cfg, ("triggers", "deploy")).returncode:
        sys.exit("routes update failed")
    print(f"{env}: version {version} live")


if __name__ == "__main__":
    main()
