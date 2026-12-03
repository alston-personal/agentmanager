#!/bin/bash
# AgentOS External Linux Node Universal Installer & Join Launcher
set -euo pipefail

REF="${1:-main}"
ONE_URL="${AGENTOS_ONE_URL:-https://studio.milkcat.org/dashboard/api/agentos}"
NODE_ID="${AGENTOS_NODE_ID:-$(hostname)}"
ROOT="$HOME/.local/share/AgentOS"
VENV="$ROOT/venv"
STATE="$HOME/.agentos"
WORKSPACE="$HOME/AgentOS"
LAUNCHER="$ROOT/agentos-client"

echo "============================================================"
echo " 🚀 AgentOS Node Universal Join (Linux)"
echo " Node ID : $NODE_ID"
echo " ONE URL : $ONE_URL"
echo "============================================================"

command -v python3 >/dev/null || { echo "❌ python3 is required"; exit 2; }
command -v git >/dev/null || { echo "❌ git is required"; exit 2; }

mkdir -p "$ROOT" "$STATE" "$WORKSPACE"

if [ ! -d "$VENV" ]; then
  echo "📦 Creating Python virtual environment in $VENV..."
  python3 -m venv "$VENV"
fi

echo "⬇️ Installing AgentOS Thin Client..."
"$VENV/bin/python" -m pip install -q --upgrade pip
"$VENV/bin/python" -m pip install -q --upgrade "git+https://github.com/alston-personal/agentmanager.git@$REF"

# Record runtime provenance so Realm nodes.json does not report runtime.status=unknown
PROVENANCE_DIR="$HOME/.local/share/agentos"
mkdir -p "$PROVENANCE_DIR"
RESOLVED_COMMIT="$("$VENV/bin/python" - "$REF" <<'PYEOF'
import importlib.metadata
import json
import subprocess
import sys

ref = sys.argv[1]
commit = ""
for dist_name in ("agentos", "agentmanager", "agentos-node"):
    try:
        dist = importlib.metadata.distribution(dist_name)
    except importlib.metadata.PackageNotFoundError:
        continue
    raw = dist.read_text("direct_url.json")
    if raw:
        info = json.loads(raw)
        commit = str((info.get("vcs_info") or {}).get("commit_id") or "").strip()
        if commit:
            break
if not commit:
    for dist in importlib.metadata.distributions():
        raw = dist.read_text("direct_url.json")
        if not raw:
            continue
        info = json.loads(raw)
        if "agentmanager" in str(info.get("url") or ""):
            commit = str((info.get("vcs_info") or {}).get("commit_id") or "").strip()
            if commit:
                break
if not commit:
    try:
        out = subprocess.check_output(
            ["git", "ls-remote", "https://github.com/alston-personal/agentmanager.git", ref],
            text=True,
            timeout=15,
        ).strip()
        if out:
            commit = out.split()[0]
    except Exception:
        commit = ""
print(commit)
PYEOF
)"
if [ -n "$RESOLVED_COMMIT" ]; then
  "$VENV/bin/python" - "$REF" "$RESOLVED_COMMIT" "$PROVENANCE_DIR/runtime-provenance.json" <<'PYEOF'
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ref, commit, dest = sys.argv[1], sys.argv[2], Path(sys.argv[3])
payload = {
    "schema": "agentos.thin-client-runtime/v0.1",
    "source_ref": ref,
    "source_commit": commit,
    "installed_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
    "install_mode": "linux-venv-installer",
}
tmp = dest.with_name(dest.name + ".tmp")
tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
os.replace(tmp, dest)
PYEOF
fi

cat > "$LAUNCHER" <<EOF
#!/bin/bash
export AGENTOS_CLIENT_HOME="$STATE"
exec "$VENV/bin/agentos-client" "\$@"
EOF
chmod 700 "$LAUNCHER"

# Ensure symlink in ~/.local/bin if available
mkdir -p "$HOME/.local/bin"
ln -sf "$LAUNCHER" "$HOME/.local/bin/agentos-client"

if [ ! -f "$STATE/policy.json" ]; then
  "$LAUNCHER" policy-init --root "$WORKSPACE"
fi

if [ ! -f "$STATE/client.json" ]; then
  echo ""
  echo "🔑 Enrolling as new node to $ONE_URL..."
  echo "Please approve this node on Oracle Core when User Code is displayed."
  echo ""
  exec "$LAUNCHER" join --one "$ONE_URL" --node-id "$NODE_ID" --timeout-seconds 900
fi

"$LAUNCHER" health
"$LAUNCHER" once
echo "============================================================"
echo "✅ agentos_linux_install=PASS"
echo "Node ID: $NODE_ID is online and joined to realm-alston!"
echo "============================================================"

