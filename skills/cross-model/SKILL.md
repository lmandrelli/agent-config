---
name: cross-model
description: In T3 Code (only when the delegate_task tool exists), hand agreed implementation work to GPT-6.3 Astra, or get a second opinion from another vendor's model on a design or a diff. Use for "let Astra build it", design reviews, pstack interrogate panels, "review this with codex/claude".
---

# Cross-model work in T3 Code

Only when `delegate_task` is available.

In a multi-model session, Opus or Neon leads (design, decisions, final verification) and Astra is the implementation worker.

| Lead (this session) | Implementation | Second-opinion reviewer |
| --- | --- | --- |
| Claude Opus | `codex` / `gpt-6.3-astra` | `codex` / `gpt-6.3-astra`, or `antigravity` / `gemini-4-neon` |
| Gemini Neon | `codex` / `gpt-6.3-astra` | `claudeAgent` / `claude-opus-5-5`, `effort: high` |
| GPT-6.3 Astra | itself | `claudeAgent` / `claude-opus-5-5`, `effort: high`, or `antigravity` / `gemini-4-neon` |

Always set Astra's `reasoningEffort` explicitly: `high`, `xhigh` for hard problems, `persistent` only when the done check is runnable. Neon reviews at `thought_level: high`.

## Implementation by Astra
- For frontend work and large changes, after the design is agreed. Run it in its own worktree.
- Brief: the agreed design, files in scope and files not to touch, what it may decide on its own, `Done when: <command> passes and <behavior> is observed`, and a time budget.
- If blocked: change approach within scope; if only part is blocked, finish the rest and report the blocked part with the exact error; ask before delivering a different result than the one requested.
- Its "done" is a claim: run the checks yourself on its branch and read the diff against the design before reporting.

## Review seat
- Add one reviewer from another vendor to design reviews and to pstack `interrogate` panels, alongside the panel.
- Brief it with the goal, the design or the change (branch or commit, not pasted code) and how to run the checks. It tries to break the change by running things, read-only.
- Keep a finding only after you re-run its command and see the failure yourself. Style remarks don't count.
- One round. No back-and-forth between reviewer and author.
