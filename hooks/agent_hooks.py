#!/usr/bin/env python3
"""Shared hooks for Claude Code and Codex (stdlib only, Python >= 3.8).

  session-start   inject the overlay of the active model; after a compaction or
                  a resume, also re-inject the task state (decision log, resume notes)
  prompt-submit   Codex only: re-inject the overlay when the model changed mid-thread
  stop            if the repo has a ./verify script and the tree changed since its
                  last run, run it; on failure, block the stop once with the output
  pre-tool        Antigravity only: force a real user prompt before destructive commands

Every hook fails open: any internal error exits 0 without output.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OVERLAYS = REPO / "overlays"
MAX_CONTEXT_CHARS = 6000
LOG_ROWS = 20
LOG_MAX_CHARS = 3500
ROW_MAX_CHARS = 400
STATE_MAX_AGE_DAYS = 14
RESUME_MAX_AGE_HOURS = 72


def state_dir():
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
    d = base / "agent-config"
    d.mkdir(parents=True, exist_ok=True)
    return d


def read_input():
    try:
        return json.load(sys.stdin)
    except Exception:
        return {}


def emit(event, text):
    text = text.strip()
    if not text:
        return
    if len(text) > MAX_CONTEXT_CHARS:
        text = text[:MAX_CONTEXT_CHARS] + "\n[truncated]"
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}))


# ---------- model overlays ----------

def norm_model(model):
    m = (model or "").strip().lower()
    m = re.sub(r"\[.*?\]$", "", m)          # claude-opus-5-5[1m]
    m = m.split("/")[-1]                     # provider/model
    return m


def find_overlay(model):
    """Longest overlay file name that is a prefix of the model id."""
    m = norm_model(model)
    if not m or not OVERLAYS.is_dir():
        return None
    best = None
    for f in OVERLAYS.glob("*.md"):
        stem = f.stem.lower()
        if m == stem or m.startswith(stem + "-") or m.startswith(stem + "."):
            if best is None or len(stem) > len(best.stem):
                best = f
    return best


def overlay_text(model):
    f = find_overlay(model)
    if not f:
        return None, None
    body = f.read_text(encoding="utf-8").strip()
    if not body:
        return f.stem, None
    return f.stem, "## Notes for this model ({})\n{}".format(f.stem, body)


def session_file(session_id):
    sid = re.sub(r"[^A-Za-z0-9_.-]", "_", session_id or "unknown")[:120]
    d = state_dir() / "sessions"
    d.mkdir(exist_ok=True)
    return d / sid


def remember_model(session_id, stem):
    try:
        session_file(session_id).write_text(stem or "", encoding="utf-8")
    except OSError:
        pass


def last_model(session_id):
    try:
        return session_file(session_id).read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def prune_sessions():
    cutoff = time.time() - 30 * 86400
    for f in (state_dir() / "sessions").glob("*"):
        try:
            if f.stat().st_mtime < cutoff:
                f.unlink()
        except OSError:
            pass


# ---------- task state ----------

def git(cwd, *args, timeout=10):
    r = subprocess.run(["git", "-C", str(cwd)] + list(args), capture_output=True,
                       text=True, timeout=timeout)
    return r.stdout if r.returncode == 0 else None


def repo_root(cwd):
    out = git(cwd, "rev-parse", "--show-toplevel")
    return Path(out.strip()) if out else Path(cwd)


def decision_log(root):
    cands = [root / "decisions.tsv"] + sorted((root / ".audit").glob("*.tsv"))
    cutoff = time.time() - STATE_MAX_AGE_DAYS * 86400
    cands = [p for p in cands if p.is_file() and p.stat().st_mtime >= cutoff]
    return max(cands, key=lambda p: p.stat().st_mtime) if cands else None


def resume_notes(root):
    dirs = {Path(tempfile.gettempdir())}
    if os.name != "nt":
        dirs.add(Path("/tmp"))
    cutoff = time.time() - RESUME_MAX_AGE_HOURS * 3600
    found = []
    for d in dirs:
        for p in d.glob("*-resume.md"):
            try:
                if p.stat().st_mtime < cutoff:
                    continue
                head = p.read_text(encoding="utf-8", errors="replace")[:4000]
            except OSError:
                continue
            if str(root) in head or root.name in head:
                found.append(p)
    return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)[:3]


def task_state(cwd):
    root = repo_root(cwd)
    parts = []
    log = decision_log(root)
    if log:
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
        header, rows = (lines[:1], lines[1:]) if lines else ([], [])
        # Newest rows first within a budget, so the latest decision is never the one cut.
        kept, used = [], 0
        for row in reversed(rows[-LOG_ROWS:]):
            row = row if len(row) <= ROW_MAX_CHARS else row[:ROW_MAX_CHARS] + " [cut]"
            if kept and used + len(row) > LOG_MAX_CHARS:
                break
            kept.insert(0, row)
            used += len(row) + 1
        header = [h[:ROW_MAX_CHARS] for h in header]
        parts.append("Decision log `{}` (last {} rows):\n```tsv\n{}\n```".format(
            log, len(kept), "\n".join(header + kept)))
    notes = resume_notes(root)
    if notes:
        parts.append("Resume notes for this repo: " + ", ".join("`{}`".format(p) for p in notes))
    if not parts:
        return None
    return ("## Task state recovered after context reset\n"
            "Read these and the todo list before acting; they are authoritative.\n\n"
            + "\n\n".join(parts))


# ---------- verify gate ----------

def find_verify(root):
    names = ["verify.cmd", "verify.ps1", "verify"] if os.name == "nt" else ["verify"]
    for n in names:
        p = root / n
        if p.is_file() and (os.name == "nt" or os.access(str(p), os.X_OK)):
            return p
    return None


def tree_fingerprint(root):
    h = hashlib.sha256()
    for part in (git(root, "rev-parse", "HEAD"), git(root, "status", "--porcelain"),
                 git(root, "diff", "HEAD", timeout=30)):
        h.update((part or "").encode("utf-8", "replace"))
    # `git diff` ignores untracked files: hash their content too (size + mtime when large).
    for name in (git(root, "ls-files", "--others", "--exclude-standard", "-z") or "").split("\0"):
        p = root / name
        if not name or not p.is_file():
            continue
        st = p.stat()
        h.update(name.encode("utf-8", "replace"))
        if st.st_size <= 1 << 20:
            h.update(p.read_bytes())
        else:
            h.update("{}:{}".format(st.st_size, st.st_mtime_ns).encode())
    return h.hexdigest()


def verify_cache(root):
    d = state_dir() / "verify"
    d.mkdir(exist_ok=True)
    return d / hashlib.sha256(str(root).encode()).hexdigest()[:24]


def run_verify(script, root):
    cmd = [str(script)]
    if script.suffix == ".ps1":
        cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)]
    timeout = int(os.environ.get("AGENT_VERIFY_TIMEOUT", "600"))
    r = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


# ---------- events ----------

def on_session_start(data, harness):
    session_id = data.get("session_id", "")
    # Claude Code doesn't reliably pass `model` (absent in print/SDK sessions), so its
    # notes live statically in claude/CLAUDE.md; overlays are for Codex models.
    stem, text = (None, None) if harness == "claude" else overlay_text(data.get("model"))
    parts = [text] if text else []
    if data.get("source") in ("compact", "resume"):
        st = task_state(data.get("cwd") or os.getcwd())
        if st:
            parts.append(st)
    remember_model(session_id, stem)
    prune_sessions()
    emit("SessionStart", "\n\n".join(parts))


def on_prompt_submit(data, harness):
    model = data.get("model")
    if not model:
        return
    session_id = data.get("session_id", "")
    stem, text = overlay_text(model)
    previous = last_model(session_id)
    if stem == previous:
        return
    remember_model(session_id, stem)
    msg = []
    if previous and previous != stem:
        msg.append("The model changed: the notes for {} no longer apply.".format(previous))
    if text:
        msg.append(text)
    emit("UserPromptSubmit", "\n\n".join(msg))


def cwd_of(data):
    paths = data.get("workspacePaths") or []
    return data.get("cwd") or (paths[0] if paths else None) or os.getcwd()


def on_stop(data, harness):
    if data.get("stop_hook_active") or data.get("continuationActive") \
            or os.environ.get("AGENT_CONFIG_DISABLE_VERIFY"):
        return 0
    root = repo_root(cwd_of(data))
    script = find_verify(root)
    if not script:
        return 0
    # Run once per tree state: a green tree is not re-verified, and a red tree
    # that was already reported does not block every later turn.
    fp = tree_fingerprint(root)
    cache = verify_cache(root)
    if cache.exists() and cache.read_text().strip() == fp:
        return 0
    try:
        code, out = run_verify(script, root)
    except subprocess.TimeoutExpired:
        return 0
    cache.write_text(fp)
    if code == 0:
        return 0
    tail = "\n".join(out.strip().splitlines()[-40:])
    reason = ("`{}` failed (exit {}). Fix the cause without weakening tests, re-run it, "
              "then finish. If the failure is unrelated to your change, say so explicitly.\n\n{}\n"
              .format(script.name, code, tail))
    if harness == "antigravity":  # policy decisions are exit 0 + JSON there
        print(json.dumps({"decision": "continue", "reason": reason}))
        return 0
    sys.stderr.write(reason)
    return 2


# Antigravity only: Gemini 4 Neon has documented cases of inventing a user approval
# and then running a destructive command. Force a real prompt for those commands.
# `[^|;&\n]*` = more words of the same command (options like -C repo, -n prod, -chdir=infra).
ARGS = r"[^|;&\n]*"
DESTRUCTIVE = re.compile(r"""(
    \brm\b""" + ARGS + r"""\s(-\w*[rR]\w*|--recursive)\b       # recursive delete, flags anywhere
  | \bgit\b""" + ARGS + r"""\spush\b""" + ARGS + r"""\s(-\w*f\w*|--force(-with-lease)?)\b
  | \bgit\b""" + ARGS + r"""\s(reset\s""" + ARGS + r"""--hard|clean\s""" + ARGS + r"""-\w*f)
  | \bgh\s+pr\s+merge\b
  | \b(kubectl|oc)\b""" + ARGS + r"""\sdelete\b
  | \bterraform\b""" + ARGS + r"""\s(destroy\b|apply\b""" + ARGS + r"""-auto-approve)
  | \bhelm\b""" + ARGS + r"""\s(uninstall|delete)\b
  | \bdocker\b""" + ARGS + r"""\s(system|volume)\s+prune\b
  | \b(drop|truncate)\s+(table|database|schema)\b
  | \bmkfs\b | \bdd\s""" + ARGS + r"""\bof=/dev/
  | \bRemove-Item\b""" + ARGS + r"""-Recurse
)""", re.I | re.X)


def on_pre_tool(data, harness):
    call = data.get("toolCall") or {}
    args = call.get("args") or {}
    text = " ".join(str(v) for v in args.values()) if isinstance(args, dict) else str(args)
    m = DESTRUCTIVE.search(text)
    if m:
        print(json.dumps({"decision": "force_ask",
                          "reason": "Destructive command ({}): needs a real confirmation from the user."
                          .format(m.group(0).strip()[:60])}))


def main():
    if len(sys.argv) < 2:
        return 0
    event = sys.argv[1]
    harness = sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == "--harness" else "unknown"
    data = read_input()
    if os.environ.get("AGENT_CONFIG_DEBUG"):
        with open(state_dir() / "hooks-debug.log", "a", encoding="utf-8") as f:
            f.write(json.dumps({"harness": harness, "event": event,
                                "input": {k: v for k, v in data.items() if k != "prompt"}}) + "\n")
    try:
        if event == "session-start":
            on_session_start(data, harness)
        elif event == "prompt-submit":
            on_prompt_submit(data, harness)
        elif event == "stop":
            return on_stop(data, harness)
        elif event == "pre-tool":
            on_pre_tool(data, harness)
    except Exception as e:  # fail open
        try:
            with open(state_dir() / "hooks-errors.log", "a", encoding="utf-8") as f:
                f.write("{} {} {}: {!r}\n".format(time.strftime("%Y-%m-%dT%H:%M:%S"), harness, event, e))
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
