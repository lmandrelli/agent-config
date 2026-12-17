#!/usr/bin/env python3
"""Daily self-update: pull this repo, refresh pstack, re-run the installer.

Run by launchd (macOS), a systemd user timer (Linux) or a scheduled task (Windows).
Never touches a repo with local changes: it logs and skips the pull instead.
"""
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent


def sh(*cmd):
    r = subprocess.run(list(cmd), capture_output=True, text=True)
    out = (r.stdout + r.stderr).strip()
    print("$ {} -> {}{}".format(" ".join(cmd), r.returncode, ("\n" + out[-1500:]) if out else ""))
    return r


def main():
    print("=== agent-config update {}".format(time.strftime("%Y-%m-%d %H:%M:%S")))
    dirty = sh("git", "-C", str(REPO), "status", "--porcelain").stdout.strip()
    if dirty:
        print("local changes in the repo: pull skipped")
    elif sh("git", "-C", str(REPO), "remote").stdout.strip():
        sh("git", "-C", str(REPO), "pull", "--ff-only", "--quiet")
    install = sh(sys.executable, str(REPO / "install.py"), "--no-schedule")
    if shutil.which("claude"):
        sh("claude", "plugin", "marketplace", "update", "cursor-plugins")
        sh("claude", "plugin", "update", "pstack@cursor-plugins")
    if install.returncode != 0:
        print("UPDATE FAILED: install.py exited {}".format(install.returncode))
        return install.returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
