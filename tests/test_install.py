"""Installer regression tests in a throwaway HOME (offline, never schedules anything)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOOK = REPO / "hooks" / "agent_hooks.py"


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.data = self.home / ".local" / "share"
        self.env = dict(os.environ, HOME=str(self.home), XDG_DATA_HOME=str(self.data),
                        XDG_STATE_HOME=str(self.home / ".local" / "state"),
                        AGENT_CONFIG_OFFLINE="1", PATH="/usr/bin:/bin")
        mirror = self.data / "agent-config" / "pstack"
        (mirror / "skills" / "setup-pstack").mkdir(parents=True)
        (mirror / "skills" / "setup-pstack" / "SKILL.md").write_text("---\nname: setup-pstack\n---\n")
        (mirror / "agents").mkdir()
        (mirror / "agents" / "poteto-agent.md").write_text("---\nname: poteto-agent\ndescription: d\n---\nbody\n")
        self.C, self.L = self.home / ".codex", self.home / ".claude"
        self.S = self.home / ".agents" / "skills"
        for d in (self.C, self.L, self.S):
            d.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self.tmp.cleanup()

    def install(self, *args):
        return subprocess.run([sys.executable, str(REPO / "install.py"), "--no-schedule"] + list(args),
                              env=self.env, capture_output=True, text=True)

    def test_round_trip_is_idempotent_and_restores_files(self):
        originals = {self.L / "CLAUDE.md": "# mine\n", self.C / "AGENTS.md": "x\n",
                     self.C / "config.toml": 'model = "old"\n\n[tui]\nx = 1\n'}
        for p, s in originals.items():
            p.write_text(s)
        self.assertEqual(self.install().returncode, 0)
        self.assertIn("0 change(s)", self.install().stdout)
        self.install("--uninstall")
        self.assertEqual((self.L / "CLAUDE.md").read_text(), "# mine\n")
        self.assertEqual((self.C / "AGENTS.md").read_text(), "x\n")

    def test_user_files_are_not_overwritten_or_removed(self):
        agent = self.C / "agents" / "pstack-poteto-agent.toml"
        agent.parent.mkdir()
        agent.write_text('name = "mine"\n')
        team = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "python3 /opt/team/check_agent_hooks.py"}]}]}}
        (self.C / "hooks.json").write_text(json.dumps(team))
        sibling = self.home / "DEV" / "agent-config-personal" / "skills" / "alice"
        sibling.mkdir(parents=True)
        os.symlink(str(sibling), str(self.S / "alice"))
        self.install()
        self.install("--uninstall")
        self.assertEqual(agent.read_text(), 'name = "mine"\n')
        self.assertIn("check_agent_hooks", (self.C / "hooks.json").read_text())
        self.assertTrue((self.S / "alice").is_symlink())

    def test_user_plugin_settings_survive(self):
        mine = {"enabledPlugins": {"pstack@cursor-plugins": False},
                "extraKnownMarketplaces": {"cursor-plugins": {"source": {"source": "github", "repo": "cursor/plugins"}}}}
        (self.L / "settings.json").write_text(json.dumps(mine))
        self.install("--only", "claude")
        s = json.loads((self.L / "settings.json").read_text())
        self.assertIs(s["enabledPlugins"]["pstack@cursor-plugins"], False)
        self.install("--only", "claude", "--uninstall")
        s = json.loads((self.L / "settings.json").read_text())
        self.assertEqual(s, mine)

    def test_claude_attribution_disabled_and_restored(self):
        (self.L / "settings.json").write_text(json.dumps({"attribution": {"commit": "x", "pr": "y"}}))
        self.install("--only", "claude")
        s = json.loads((self.L / "settings.json").read_text())
        self.assertEqual(s["attribution"], {"commit": "", "pr": ""})
        self.assertIs(s["includeCoAuthoredBy"], False)
        self.assertIs(s["autoMemoryEnabled"], False)
        self.install("--only", "claude", "--uninstall")
        s = json.loads((self.L / "settings.json").read_text())
        self.assertEqual(s, {"attribution": {"commit": "x", "pr": "y"}})

    def test_codex_memory_tables_set_and_preserve_existing_keys(self):
        cfg = self.C / "config.toml"
        cfg.write_text('model = "old"\n\n[features]\ncustom_flag = true\nmemories = true\n\n[tui]\nx = 1\n')
        self.assertEqual(self.install("--only", "codex").returncode, 0)
        text = cfg.read_text()
        self.assertIn("custom_flag = true", text)
        self.assertIn("memories = false", text)
        self.assertIn("external_agent_memory_import = false", text)
        self.assertIn("[memories]", text)
        self.assertIn("use_memories = false", text)
        self.assertIn("generate_memories = false", text)
        self.assertIn("0 change(s)", self.install("--only", "codex").stdout)

    def test_antigravity_skills_manifest_and_t3_hooks_link(self):
        cfg = self.home / ".gemini" / "config"
        cfg.mkdir(parents=True)
        (cfg / "skills.json").write_text(json.dumps({"entries": [{"path": "team/skills"}]}))
        t3 = self.home / ".t3" / "userdata" / "providers" / "antigravity" / "abc" / "config"
        t3.mkdir(parents=True)
        self.install("--only", "antigravity")
        sj = json.loads((cfg / "skills.json").read_text())
        self.assertEqual(sj["entries"], [{"path": "team/skills"}, {"path": "~/.agents/skills"}])
        self.assertEqual(os.readlink(str(t3 / "hooks.json")), str(cfg / "hooks.json"))
        self.install("--only", "antigravity", "--uninstall")
        sj = json.loads((cfg / "skills.json").read_text())
        self.assertEqual(sj["entries"], [{"path": "team/skills"}])
        self.assertFalse((t3 / "hooks.json").is_symlink())

    def test_links_to_removed_repo_skills_are_cleaned(self):
        stale = REPO / "skills" / "no-longer-here"
        for root in (self.L / "skills", self.S):
            root.mkdir(parents=True, exist_ok=True)
            os.symlink(str(stale), str(root / "no-longer-here"))
        self.install()
        self.assertFalse((self.L / "skills" / "no-longer-here").is_symlink())
        self.assertFalse((self.S / "no-longer-here").is_symlink())

    def test_auto_compact_window_set_once_and_user_value_kept(self):
        self.install("--only", "claude")
        s = json.loads((self.L / "settings.json").read_text())
        self.assertEqual(s["autoCompactWindow"], 400000)
        self.install("--only", "claude", "--uninstall")
        self.assertNotIn("autoCompactWindow", json.loads((self.L / "settings.json").read_text()))
        (self.L / "settings.json").write_text(json.dumps({"autoCompactWindow": 1000000}))
        self.install("--only", "claude")
        self.install("--only", "claude", "--uninstall")
        self.assertEqual(json.loads((self.L / "settings.json").read_text())["autoCompactWindow"], 1000000)

    def test_toml_edge_cases_stay_valid(self):
        cfg = self.C / "config.toml"
        cfg.write_text('  model = "personal"\n[profiles.work]\nmodel = "work"\n')
        self.install("--only", "codex")
        text = cfg.read_text()
        self.assertEqual(text.count("model = "), 2, text)
        self.assertIn('model = "gpt-6.3-astra"', text.splitlines()[0])
        self.assertIn('model = "work"', text)
        cfg.write_text('developer_instructions = """\nmodel = text\n"""\n')
        self.install("--only", "codex")
        text = cfg.read_text()
        self.assertIn("\nmodel = text\n", text)
        self.assertIn('\nmodel = "gpt-6.3-astra"', text)

    def test_crlf_blank_lines_and_trailing_spaces_preserved(self):
        f = self.C / "AGENTS.md"
        original = b"one\r\n\r\n\r\ntwo  \r\n"
        f.write_bytes(original)
        self.install("--only", "codex")
        self.assertTrue(f.read_bytes().startswith(original))
        self.install("--only", "codex", "--uninstall")
        self.assertEqual(f.read_bytes(), original)

    def test_duplicate_blocks_collapse_to_one(self):
        self.install("--only", "claude")
        f = self.L / "CLAUDE.md"
        f.write_text(f.read_text() * 2)
        self.install("--only", "claude")
        self.assertEqual(f.read_text().count("agent-config:begin"), 1)
        self.install("--only", "claude", "--uninstall")
        self.assertEqual(f.read_text().count("agent-config:begin"), 0)

    def test_invalid_json_changes_nothing(self):
        (self.L / "settings.json").write_text("{")
        r = self.install()
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse((self.L / "CLAUDE.md").exists())

    def test_partial_uninstall_keeps_shared_resources(self):
        self.install()
        self.assertTrue((self.S / "setup-pstack").exists())
        sj = json.loads((self.home / ".gemini" / "config" / "skills.json").read_text())
        self.assertIn({"path": "~/.agents/skills"}, sj["entries"])
        self.install("--only", "claude", "--uninstall")
        self.assertTrue((self.S / "setup-pstack").exists())
        self.assertTrue((self.data / "agent-config" / "pstack").exists())

    def test_verify_gate_sees_untracked_changes(self):
        r = self.home / "proj"
        subprocess.run(["git", "init", "-q", str(r)], check=True)
        subprocess.run(["git", "-C", str(r), "-c", "user.email=t@t", "-c", "user.name=t",
                        "commit", "-qm", "init", "--allow-empty"], check=True)
        (r / "verify").write_text("#!/bin/sh\ngrep -q good input\n")
        (r / "verify").chmod(0o755)

        def stop():
            return subprocess.run([sys.executable, str(HOOK), "stop", "--harness", "codex"],
                                  input=json.dumps({"cwd": str(r)}), env=self.env,
                                  capture_output=True, text=True).returncode
        (r / "input").write_text("good\n")
        self.assertEqual(stop(), 0)
        (r / "input").write_text("bad\n")
        self.assertEqual(stop(), 2)

    def test_newest_decision_survives_truncation(self):
        r = self.home / "proj2"
        r.mkdir()
        (r / "decisions.tsv").write_text("header\n" + ("x" * 500 + "\n") * 19999 + "LATEST\n")
        out = subprocess.run([sys.executable, str(HOOK), "session-start", "--harness", "codex"],
                             input=json.dumps({"cwd": str(r), "source": "compact"}), env=self.env,
                             capture_output=True, text=True).stdout
        self.assertIn("LATEST", out)


if __name__ == "__main__":
    unittest.main()
