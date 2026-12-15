import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { NextRequest, NextResponse } from 'next/server';
import { verifyToken } from '@/lib/auth';
import { isMilkcatAdmin } from '@/lib/auth/roles';
import { AGENT_DATA_ROOT } from '@/lib/data-root';

const REPO_ROOT = process.env.AGENT_PROJECT_ROOT || '/home/ubuntu/agentmanager';
const PYTHON_BIN = '/home/ubuntu/.local/share/mio-tryon-venv/bin/python';
const ALLOWED_MIME = new Set(['image/jpeg', 'image/png', 'image/webp']);
const MAX_BYTES = 10 * 1024 * 1024;

function getIdentity(request: NextRequest) {
  const token = request.cookies.get('auth_token')?.value;
  if (!token) return null;
  const identity = verifyToken(token);
  if (!identity || !identity.username) return null;
  return identity;
}

export async function GET(request: NextRequest) {
  const identity = getIdentity(request);
  if (!identity) {
    return NextResponse.json({ error: 'Authentication required' }, { status: 401 });
  }

  const username = identity.username;
  const isOwner = isMilkcatAdmin(identity);
  const subjectsDir = path.join(
    AGENT_DATA_ROOT,
    'projects',
    'dressup-simulator',
    'user_subjects',
    username
  );

  const userSubjects: Array<{ subjectId: string; createdAt: string; expiresAt: string }> = [];
  if (fs.existsSync(subjectsDir)) {
    for (const file of fs.readdirSync(subjectsDir)) {
      if (!file.endsWith('.json')) continue;
      try {
        const meta = JSON.parse(fs.readFileSync(path.join(subjectsDir, file), 'utf8'));
        if (meta?.subjectId && meta?.ownerId === username) {
          userSubjects.push({
            subjectId: String(meta.subjectId),
            createdAt: String(meta.createdAt || ''),
            expiresAt: String(meta.expiresAt || ''),
          });
        }
      } catch {
        // Ignore malformed sidecars
      }
    }
  }

  let availableCredits = 0;
  try {
    const pyCode = `
import json, sys
sys.path.insert(0, ${JSON.stringify(REPO_ROOT)})
from agent_core.fitting_room_service import FittingRoomService
svc = FittingRoomService(data_root=${JSON.stringify(AGENT_DATA_ROOT)})
print(json.dumps(svc.ledger.summary(${JSON.stringify(username)})))
`;
    const out = execFileSync(PYTHON_BIN, ['-c', pyCode], { encoding: 'utf8', timeout: 10000 });
    const summary = JSON.parse(out.trim());
    availableCredits = Number(summary?.available ?? 0);
  } catch {
    availableCredits = 0;
  }

  return NextResponse.json({
    username,
    isOwnerOrSystem: isOwner,
    availableCredits,
    pricing: {
      cacheHit: 0,
      tryonBatch: 2,
      ownerWaived: isOwner,
    },
    subjects: [
      { subjectId: 'mio', label: '澪（預設）', isPreset: true },
      ...userSubjects
        .sort((a, b) => b.createdAt.localeCompare(a.createdAt))
        .map((s) => ({ ...s, label: `我的全身照 (${s.subjectId.slice(-6)})`, isPreset: false })),
    ],
  });
}

export async function POST(request: NextRequest) {
  const identity = getIdentity(request);
  if (!identity) {
    return NextResponse.json({ error: 'Authentication required' }, { status: 401 });
  }

  try {
    const formData = await request.formData();
    const file = formData.get('file');
    if (!(file instanceof File)) {
      return NextResponse.json({ error: 'Missing image file' }, { status: 400 });
    }
    if (!ALLOWED_MIME.has(file.type)) {
      return NextResponse.json({ error: 'Only JPEG, PNG, or WEBP images are supported' }, { status: 400 });
    }
    const arrayBuffer = await file.arrayBuffer();
    if (arrayBuffer.byteLength === 0 || arrayBuffer.byteLength > MAX_BYTES) {
      return NextResponse.json({ error: 'Image size must be between 1 byte and 10 MB' }, { status: 400 });
    }

    const pyCode = `
import json, sys
sys.path.insert(0, ${JSON.stringify(REPO_ROOT)})
from agent_core.fitting_room_service import FittingRoomService
raw = sys.stdin.buffer.read()
svc = FittingRoomService(data_root=${JSON.stringify(AGENT_DATA_ROOT)})
meta = svc.register_subject(${JSON.stringify(identity.username)}, raw, ttl_hours=24)
print(json.dumps({"subjectId": meta["subjectId"], "createdAt": meta["createdAt"], "expiresAt": meta["expiresAt"]}))
`;
    const out = execFileSync(PYTHON_BIN, ['-c', pyCode], {
      input: Buffer.from(arrayBuffer),
      encoding: 'utf8',
      timeout: 15000,
    });
    const meta = JSON.parse(out.trim());
    return NextResponse.json({ success: true, ...meta }, { status: 201 });
  } catch (error) {
    const message = error instanceof Error ? error.message : 'Failed to upload subject photo';
    return NextResponse.json({ error: message }, { status: 400 });
  }
}
