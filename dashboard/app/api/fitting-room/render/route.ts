import { execFileSync } from 'node:child_process';
import { NextRequest, NextResponse } from 'next/server';
import { verifyToken } from '@/lib/auth';
import { isMilkcatAdmin } from '@/lib/auth/roles';
import { AGENT_DATA_ROOT } from '@/lib/data-root';
import { normalizeSelectedLayers } from '@/lib/tryon-jobs';

const REPO_ROOT = process.env.AGENT_PROJECT_ROOT || '/home/ubuntu/agentmanager';
const PYTHON_BIN = '/home/ubuntu/.local/share/mio-tryon-venv/bin/python';

function getIdentity(request: NextRequest) {
  const token = request.cookies.get('auth_token')?.value;
  if (!token) return null;
  const identity = verifyToken(token);
  if (!identity || !identity.username) return null;
  return identity;
}

export async function POST(request: NextRequest) {
  const identity = getIdentity(request);
  if (!identity) {
    return NextResponse.json({ error: 'Authentication required' }, { status: 401 });
  }

  try {
    const body = await request.json();
    const subjectId =
      typeof body?.subjectId === 'string' && body.subjectId.trim()
        ? body.subjectId.trim()
        : 'mio';
    const selectedLayers = normalizeSelectedLayers(body?.selectedLayers);
    if (!Object.keys(selectedLayers).length) {
      return NextResponse.json({ error: 'Select at least one garment' }, { status: 400 });
    }

    const isOwner = isMilkcatAdmin(identity);
    const payload = JSON.stringify({
      actor_id: identity.username,
      subject_id: subjectId,
      selected_layers: selectedLayers,
      is_owner_or_system: isOwner,
    });

    const pyCode = `
import json, sys
sys.path.insert(0, ${JSON.stringify(REPO_ROOT)})
from agent_core.fitting_room_service import FittingRoomService
req = json.loads(sys.stdin.read())
svc = FittingRoomService(data_root=${JSON.stringify(AGENT_DATA_ROOT)})
job = svc.create_tryon_job(
    actor_id=req["actor_id"],
    subject_id=req["subject_id"],
    selected_layers=req["selected_layers"],
    is_owner_or_system=req["is_owner_or_system"],
)
print(json.dumps({
    "jobId": job["jobId"],
    "status": job["status"],
    "requestedAt": job["requestedAt"],
    "billing": job.get("billing"),
}))
`;
    const out = execFileSync(PYTHON_BIN, ['-c', pyCode], {
      input: payload,
      encoding: 'utf8',
      timeout: 15000,
    });
    const created = JSON.parse(out.trim());
    return NextResponse.json({ success: true, ...created }, { status: 201 });
  } catch (error) {
    const message = error instanceof Error ? error.message : 'Failed to create fitting-room try-on job';
    const status = message.includes('insufficient') ? 402 : message.includes('PermissionError') ? 403 : 400;
    return NextResponse.json({ error: message }, { status });
  }
}
