#!/bin/sh
# One-line install (macOS, Linux):
#   curl -fsSL https://raw.githubusercontent.com/lmandrelli/agent-config/main/bootstrap.sh | sh
# Options are passed to install.py, e.g. `| sh -s -- --dry-run`.
# AGENT_CONFIG_DIR (default ~/DEV/agent-config) and AGENT_CONFIG_REPO override the defaults.
set -eu

REPO_URL="${AGENT_CONFIG_REPO:-https://github.com/lmandrelli/agent-config}"
DIR="${AGENT_CONFIG_DIR:-$HOME/DEV/agent-config}"

for tool in git python3; do
  command -v "$tool" >/dev/null 2>&1 || { echo "agent-config: $tool is required" >&2; exit 1; }
done

if [ -d "$DIR/.git" ]; then
  if [ -n "$(git -C "$DIR" status --porcelain)" ]; then
    echo "agent-config: local changes in $DIR, not pulling"
  else
    git -C "$DIR" pull --ff-only --quiet
  fi
else
  mkdir -p "$(dirname "$DIR")"
  git clone --quiet "$REPO_URL" "$DIR"
fi

exec python3 "$DIR/install.py" "$@"
