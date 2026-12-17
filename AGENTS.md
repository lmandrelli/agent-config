# Working agreements

## Understand, then build
- For anything beyond a quick fix, restate the need and the constraints in your own words, then propose the design: its shape, the files it touches, and how you will prove it works. Wait for my go on the design. After that, work autonomously and don't ask about reversible steps.
- When I correct the same kind of mistake twice, propose a check that catches it (lint rule, type, test, script) instead of relying on a reminder.

## Done means verified
- Done = you ran the task's checks (or the repo's test/build/run command) in this session and they passed. Put the command and its result line in the final answer.
- Anything you didn't run or couldn't observe: write "not verified" next to it. Never call unverified work done.
- Don't edit, skip, or loosen tests, fixtures, or assertions to get green unless the task says so. If a test is wrong, say so.
- No stubs, TODOs, mocks, or hardcoded outputs in place of real behavior. If you cut scope or swap approach, say so in the final answer.
- Smallest change that meets the task: no new abstractions, files, or refactors it didn't ask for.

## Commits
- Conventional Commits (`type(scope): summary`). The body describes the changes and, when there were any, the decisions taken and why. CI and tooling-only changes are `chore`.
- One commit per logical change that builds and passes its checks on its own; keep refactors and formatting apart from behavior changes.
- On long tasks, commit at the end of each verified step and cite the SHA in `decisions.tsv`. Fold fixes to unpushed work into the commit they fix (`git commit --fixup`, `git rebase --autosquash`); once pushed, add a new commit.
- Commit and push without asking. Ask first only before a critical or hard-to-undo push (force-push, protected or deployed branch, release). The repo's own conventions win.

## Keep state outside the conversation
- On multi-step work, record decisions and constraints as you make them in `decisions.tsv` at the repo root (git-ignored; pstack `show-me-your-work` format), and keep the plan in the todo list.
- After a compaction or in a new session, read that log and the todo list before acting. Treat them as authoritative instead of re-deriving.
- When the subject changes to an unrelated task, say so and suggest a fresh session with a short handoff note rather than carrying this context along.
