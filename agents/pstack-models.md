# pstack model configuration for Codex and Antigravity (read by pstack skills from ~/.agents/pstack-models.md).
# `inherit-parent` as a value: the role runs on the parent chat model (GPT-6.3 Astra in Codex, Gemini 4 Neon in Antigravity). Alias entries in a panel list still count toward its fan-out.
# Panels stay single-vendor here; do cross-vendor review from T3 Code (e.g. Opus reviewing Astra's work).
# defaults: 3
# budget: medium (high)
feature, refactoring: inherit-parent
bug-fix: inherit-parent
perf-issue: inherit-parent
hillclimb: inherit-parent
judgment and prose: inherit-parent
arena runners: inherit-parent, inherit-parent
arena cross-judge pool: inherit-parent
swarm workers: inherit-parent
interrogate reviewers: inherit-parent, inherit-parent
