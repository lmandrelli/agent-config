"""python3 -m unittest discover -s tests   (stdlib only)"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOOK = REPO / "hooks" / "agent_hooks.py"


def run_hook(event, payload, env_extra=None, harness="codex"):
    env = dict(os.environ, **(env_extra or {}))
    r = subprocess.run([sys.executable, str(HOOK), event, "--harness", harness],
                       input=json.dumps(payload), capture_output=True, text=True, env=env)
    ctx = None
    if r.stdout.strip():
        ctx = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
    return r.returncode, ctx, r.stderr


class HookTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = Path(self.tmp.name) / "state"
        self.env = {"XDG_STATE_HOME": str(self.state), "LOCALAPPDATA": str(self.state)}
        self.repo = Path(self.tmp.name) / "proj"
        self.repo.mkdir()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.email=t@t", "-c", "user.name=t",
                        "commit", "-q", "--allow-empty", "-m", "init"], check=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_overlay_injected_for_matching_model_only(self):
        _, ctx, _ = run_hook("session-start", {"session_id": "a", "model": "gpt-6.3-astra",
                                               "source": "startup", "cwd": str(self.repo)}, self.env)
        self.assertIn("gpt-6.3-astra", ctx)
        _, ctx, _ = run_hook("session-start", {"session_id": "b", "model": "gpt-6.2-sol",
                                               "source": "startup", "cwd": str(self.repo)}, self.env)
        self.assertIsNone(ctx)

    def test_model_suffixes_are_normalized(self):
        _, ctx, _ = run_hook("session-start", {"session_id": "c", "model": "openai/GPT-6.3-Astra[1m]",
                                               "source": "startup", "cwd": str(self.repo)}, self.env)
        self.assertIn("gpt-6.3-astra", ctx)

    def test_prompt_submit_only_on_model_change(self):
        base = {"session_id": "d", "cwd": str(self.repo)}
        run_hook("session-start", dict(base, model="gpt-6.3-astra", source="startup"), self.env)
        _, ctx, _ = run_hook("prompt-submit", dict(base, model="gpt-6.3-astra"), self.env)
        self.assertIsNone(ctx)
        _, ctx, _ = run_hook("prompt-submit", dict(base, model="gpt-6.2-sol"), self.env)
        self.assertIn("no longer apply", ctx)
        _, ctx, _ = run_hook("prompt-submit", dict(base, model="gpt-6.3-astra"), self.env)
        self.assertIn("Notes for this model", ctx)

    def test_state_reinjected_after_compaction(self):
        (self.repo / "decisions.tsv").write_text(
            "ts\tphase\tdecision\twhy\tevidence\tresult\n"
            + "".join("t{}\tbuild\tchoice {}\tbecause\tsha\tok\n".format(i, i) for i in range(30)))
        _, ctx, _ = run_hook("session-start", {"session_id": "e", "model": "claude-opus-5-5",
                                               "source": "compact", "cwd": str(self.repo)}, self.env)
        self.assertIn("choice 29", ctx)
        self.assertNotIn("choice 5\t", ctx)
        self.assertIn("ts\tphase", ctx)
        _, ctx, _ = run_hook("session-start", {"session_id": "f", "model": "claude-opus-5-5",
                                               "source": "startup", "cwd": str(self.repo)}, self.env)
        self.assertTrue(ctx is None or "choice" not in ctx)

    def test_stop_gate(self):
        payload = {"session_id": "g", "cwd": str(self.repo), "stop_hook_active": False}
        code, _, _ = run_hook("stop", payload, self.env)
        self.assertEqual(code, 0, "no ./verify: never blocks")

        verify = self.repo / "verify"
        verify.write_text("#!/bin/sh\necho boom; exit 1\n")
        verify.chmod(0o755)
        code, _, err = run_hook("stop", payload, self.env)
        self.assertEqual(code, 2)
        self.assertIn("boom", err)
        code, _, _ = run_hook("stop", payload, self.env)
        self.assertEqual(code, 0, "same red tree is reported once")
        code, _, _ = run_hook("stop", dict(payload, stop_hook_active=True), self.env)
        self.assertEqual(code, 0)

        verify.write_text("#!/bin/sh\nexit 0\n")
        code, _, _ = run_hook("stop", payload, self.env)
        self.assertEqual(code, 0)

    def test_antigravity_destructive_commands_force_a_prompt(self):
        for cmd, expect in [("rm -rf build/", True), ("rm -fr /tmp/x", True), ("git push --force origin main", True),
                            ("git push origin main", False), ("terraform apply -auto-approve", True),
                            ("terraform plan", False), ("kubectl delete ns prod", True), ("ls -la", False),
                            ("rm file.txt", False), ("gh pr merge 12 --squash", True),
                            ("rm -f -r build/", True), ("git -C repo push --force", True),
                            ("kubectl -n prod delete pod x", True), ("terraform -chdir=infra destroy", True),
                            ("git -C repo push origin main", False), ("kubectl -n prod get pods", False),
                            ("git push --force-with-lease", True), ("rm -f file.txt", False)]:
            r = subprocess.run([sys.executable, str(HOOK), "pre-tool", "--harness", "antigravity"],
                               input=json.dumps({"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}),
                               capture_output=True, text=True, env=dict(os.environ, **self.env))
            out = json.loads(r.stdout) if r.stdout.strip() else {}
            self.assertEqual(out.get("decision") == "force_ask", expect, cmd)

    def test_antigravity_stop_uses_continue_decision(self):
        verify = self.repo / "verify"
        verify.write_text("#!/bin/sh\necho nope; exit 3\n")
        verify.chmod(0o755)
        payload = {"conversationId": "h", "workspacePaths": [str(self.repo)], "continuationActive": False}
        r = subprocess.run([sys.executable, str(HOOK), "stop", "--harness", "antigravity"],
                           input=json.dumps(payload), capture_output=True, text=True,
                           env=dict(os.environ, **self.env))
        self.assertEqual(r.returncode, 0)
        out = json.loads(r.stdout)
        self.assertEqual(out["decision"], "continue")
        self.assertIn("nope", out["reason"])
        r = subprocess.run([sys.executable, str(HOOK), "stop", "--harness", "antigravity"],
                           input=json.dumps(dict(payload, continuationActive=True)), capture_output=True,
                           text=True, env=dict(os.environ, **self.env))
        self.assertEqual(r.stdout.strip(), "")

    def test_garbage_input_fails_open(self):
        r = subprocess.run([sys.executable, str(HOOK), "session-start"], input="not json",
                           capture_output=True, text=True, env=dict(os.environ, **self.env))
        self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
