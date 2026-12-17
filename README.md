# agent-config

One small, versioned setup for three coding-agent harnesses — **Claude Code**, **Codex** and **Antigravity** — kept in sync across machines (macOS, Linux, Windows) and updated daily.

Philosophy: trust frontier models, add as little prose as possible, and prefer *verifying* code over *reviewing* it ([pstack](https://github.com/cursor/plugins/tree/main/pstack) by Lauren Tan). Every line of instruction here has to earn its place; delete what stops helping.

## What it installs

| | Claude Code (richest) | Codex | Antigravity |
|---|---|---|---|
| Shared rules (`AGENTS.md`) | managed block in `~/.claude/CLAUDE.md` | managed block in `~/.codex/AGENTS.md` | managed block in `~/.gemini/GEMINI.md` |
| Model notes | `claude/CLAUDE.md` (static) | `overlays/<model-id>.md`, injected by hook for the active model only | `overlays/gemini-*.md` (static: Antigravity only runs Gemini) |
| pstack | official plugin `pstack@cursor-plugins`, auto-update on | [backnotprop/pstack](https://github.com/backnotprop/pstack) mirror → `~/.agents/skills`, subagents → `~/.codex/agents/pstack-*.toml` | same mirror via `~/.agents/skills` |
| Own skills (`skills/`) | `~/.claude/skills` | `~/.agents/skills` | `~/.agents/skills`, registered in `~/.gemini/config/skills.json` (T3's Antigravity profile only follows that manifest) |
| Commit attribution | disabled (`attribution` empty, `includeCoAuthoredBy: false`) | account setting, not local: none seen in practice | none seen |
| Hooks | `SessionStart`, `Stop` | `SessionStart`, `UserPromptSubmit`, `Stop` | `Stop`, `PreToolUse` (`~/.gemini/config/hooks.json`, also linked into T3 Code's Antigravity profile, which doesn't link it itself) |

Existing content is never overwritten: instruction files get one block between `agent-config` markers, JSON/TOML settings are merged, and each file is backed up once to `*.agent-config.bak`.

### Hooks (`hooks/agent_hooks.py`, stdlib Python, fails open)
- **Model overlay** (Codex): injects `overlays/<model-id>.md` for the active model, and re-injects it if the model changes mid-thread. An overlay disappears by itself when you move to another model, so notes written for an old model can't degrade a new one.
- **State after compaction / resume**: re-injects the tail of the pstack decision log (`decisions.tsv` or `.audit/*.tsv` at the repo root) and any matching `/tmp/*-resume.md` note, so decisions and constraints survive a compaction.
- **Destructive-command prompt** (Antigravity only): `rm -rf`, force-push, `terraform destroy`/`apply -auto-approve`, `kubectl delete`, `gh pr merge`, `DROP TABLE`… get a `force_ask` confirmation. Gemini 4 Neon has documented cases of inventing a user approval before such commands. Delete the `PreToolUse` entry if you don't want it.
- **Verify gate** (opt-in per repo): if the repo root has an executable `./verify` (`verify.cmd`/`verify.ps1` on Windows) and the tree changed since its last run, it runs it when the agent stops. On failure the agent gets the output and one more turn. Disable with `AGENT_CONFIG_DISABLE_VERIFY=1`, tune with `AGENT_VERIFY_TIMEOUT` (seconds, default 600).

## Install

One line (clones to `~/DEV/agent-config`, or pulls if it's already there, then installs and schedules the daily update):

```sh
curl -fsSL https://raw.githubusercontent.com/lmandrelli/agent-config/main/bootstrap.sh | sh                 # macOS, Linux
curl -fsSL https://raw.githubusercontent.com/lmandrelli/agent-config/main/bootstrap.sh | sh -s -- --dry-run # preview
```
```powershell
irm https://raw.githubusercontent.com/lmandrelli/agent-config/main/bootstrap.ps1 | iex                     # Windows
```

Or by hand: `git clone https://github.com/lmandrelli/agent-config ~/DEV/agent-config && python3 ~/DEV/agent-config/install.py`. Forks: set `AGENT_CONFIG_REPO` (and optionally `AGENT_CONFIG_DIR`).

Then, once per machine:
- **Codex**: hooks must be trusted. Start `codex`, run `/hooks`, review and trust the three `agent_hooks.py` entries.
- **pstack model roles** are committed: `claude/pstack-models.md` (budget medium, review panels at high) is linked to `~/.claude/rules/`, and `agents/pstack-models.md` (`inherit-parent` everywhere) to `~/.agents/` for Codex and Antigravity. To change them, re-run `/pstack:setup-pstack` and copy the result back into the repo.
- **Windows**: enable Developer Mode so symlinks work (otherwise files are copied and won't follow updates).

Requirements: `git`, Python ≥ 3.8 (stdlib only).

## Update

`update.py` runs daily (launchd at 09:00 / systemd user timer / Windows scheduled task): `git pull --ff-only` (skipped if the repo has local changes), refresh the pstack mirror, re-run the installer, update the Claude plugin. Logs: `~/Library/Logs/agent-config/update.log` on macOS, `journalctl --user -u agent-config-update` on Linux.

Auto-update means third-party skill text (pstack) reaches your agents without review. If that matters to you, pin the mirror and drop the plugin's `autoUpdate`.

## Uninstall

```sh
python3 install.py --uninstall
```

Removes the managed blocks, hook entries, plugin, skill links, generated agents and the scheduled job. The `model`/`model_reasoning_effort` keys set in `~/.codex/config.toml` are left as they are; the original file is in `config.toml.agent-config.bak`.

## Tests

```sh
python3 -m unittest discover -s tests
```

## Cross-model work in T3 Code

In a multi-model session (T3 Code, where `delegate_task` exists), Opus or Neon leads and GPT-6.3 Astra implements: `skills/cross-model` says how to hand agreed work to an Astra worker with an explicit effort and a runnable done check, then verify it, and how to add one reviewer from another vendor to design reviews and pstack `interrogate` panels. A Codex-only session keeps the full pstack (skills in `~/.agents/skills`, `pstack-*` agents, `inherit-parent` roles). pstack skills are explicit-only and a `$poteto-mode` mention typed in a prompt is not resolved by `codex exec` or T3: ask in plain words ("use the poteto-mode skill") and the agent loads it. Neon can also be the second-opinion reviewer through T3's `antigravity` provider (allowed on personal plans since Google's FAQ update: unmodified `agy`, no OAuth reuse).

## Known limits
- **pstack's explicit-only skills** (`poteto-mode`, …) are not listed to the model in Codex or Antigravity: ask in plain words ("use the poteto-mode skill") and the agent loads it from `~/.agents/skills`.
- **Antigravity hooks in T3 Code** rely on a `hooks.json` link inside T3's Antigravity profile; a T3 update that rebuilds the profile drops it until the next daily update re-links it.
- **Antigravity bypass mode** ignores the `force_ask` confirmation on destructive commands; it only applies in the other permission modes.

## Effort defaults (Dec 2026 evidence)
- **Opus 5.5**: medium by default; high for unfamiliar code, infra and migrations; xhigh for hard or unattended work. Avoid max.
- **GPT-6.3 Astra**: high. Set it per thread in T3 Code and don't change it mid-thread.
- **Gemini 4 Neon**: high for agentic coding (set it explicitly: docs and launch post disagree on the default); xhigh only for short, single hard problems. Start a new conversation with a handoff note before ~250K tokens.

## Notes
- In **T3 Code**, Claude sessions load this setup (user settings, CLAUDE.md, plugins, hooks). For Codex threads, T3 sends its own reasoning effort per thread: pick it explicitly (high for GPT-6.3 Astra); `config.toml` is ignored there.
- Codex 0.178.x has open early-stop reports. If a run stops after one or two steps, check the rollout for a `configuration_update` event and consider 0.177.4.
