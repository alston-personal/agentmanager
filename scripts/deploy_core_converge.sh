#!/usr/bin/env bash
# Single-entrypoint Core release convergence script for Oracle VM.
# 1. Materializes $AGENT_DATA_ROOT/releases/core/<HEAD> and flips releases/core/current
# 2. Replaces hardcoded /releases/core/<sha> in user systemd units with /releases/core/current
# 3. Reloads systemd and restarts active converged services
# 4. Updates Antigravity ONE MCP & PreInvocation/Stop hooks and action-runtime
# 5. Runs scripts/deploy_drift_guard.py to verify zero deployment drift
set -euo pipefail

REPO="${AGENTOS_REPO:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
DATA="${AGENT_DATA_ROOT:-$(dirname "$REPO")/agent-data}"
SHA="$(git -C "$REPO" rev-parse HEAD)"
REL_DIR="$DATA/releases/core/$SHA"

echo "[converge] target SHA: $SHA"

if [ ! -d "$REL_DIR" ]; then
  mkdir -p "$REL_DIR"
  git -C "$REPO" archive "$SHA" | tar -x -C "$REL_DIR"
fi
if [ -f "$REPO/.env" ]; then
  ln -sfn "$REPO/.env" "$REL_DIR/.env"
fi
ln -sfn "$REL_DIR" "$DATA/releases/core/current"

if [ -d "$DATA/runtime/agentos-lobster" ]; then
  ln -sfn "$DATA/releases/core/current" "$DATA/runtime/agentos-lobster/current"
fi

python3 - "$DATA" <<'PY'
import glob, os, re, subprocess, sys

data_root = sys.argv[1].rstrip("/")
pattern = re.compile(re.escape(data_root) + r"/releases/core/[0-9a-f]{32,40}\b")
unit_dir = os.path.expanduser("~/.config/systemd/user")
changed = []
for path in sorted(glob.glob(os.path.join(unit_dir, "*.service"))):
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        text = f.read()
    new_text = pattern.sub(f"{data_root}/releases/core/current", text)
    if new_text != text:
        with open(path, "w", encoding="utf-8") as f:
            f.write(new_text)
        changed.append(os.path.basename(path))

print(f"[converge] updated systemd units: {changed}")
subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
for unit in changed:
    res = subprocess.run(["systemctl", "--user", "is-active", unit], capture_output=True, text=True)
    if res.stdout.strip() == "active":
        subprocess.run(["systemctl", "--user", "restart", unit], check=True)
        print(f"[converge] restarted: {unit}")
PY

if systemctl --user is-active --quiet lobster-engine.service 2>/dev/null; then
  systemctl --user restart lobster-engine.service
  echo "[converge] restarted: lobster-engine.service"
fi

if [ -f "$REPO/scripts/install_antigravity_one_mcp_oracle.py" ]; then
  python3 "$REPO/scripts/install_antigravity_one_mcp_oracle.py" >/dev/null
  echo "[converge] refreshed Antigravity ONE MCP & PreInvocation hook"
fi

if [ -f "$REPO/scripts/install_action_relay_user.sh" ]; then
  bash "$REPO/scripts/install_action_relay_user.sh" >/dev/null
  echo "[converge] refreshed action-runtime & agentos-action-relay"
fi

python3 "$REPO/scripts/deploy_drift_guard.py" --repo-root "$REPO" --data-root "$DATA" --expected-sha "$SHA"
