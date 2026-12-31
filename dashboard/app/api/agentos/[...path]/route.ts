import { NextRequest } from "next/server";

const UPSTREAM = "http://127.0.0.1:8780";

const ALLOWED: Record<string, Set<string>> = {
  // GET /v1/dispatch exposes the authenticated Runner Window catalog only.
  // All authorization remains enforced by the upstream ONE; no POST dispatch is added.
  GET: new Set([
    "/v1/health",
    "/v1/tasks",
    "/v1/bootstrap",
    "/v1/dispatch",
    "/v1/delegation/receipt",
    "/v1/receipts",
  ]),
  POST: new Set([
    "/v1/join/request",
    "/v1/join/status",
    "/v1/join/claim",
    "/v1/enroll",
    "/v1/heartbeat",
    "/v1/benchmark",
    "/v1/receipts",
    "/v1/resolve",
    "/v1/tasks",
    "/v1/delegation/request",
    "/v1/secrets/list",
    "/v1/secrets/resolve",
  ]),
};

// This is the only write intent intentionally exposed through the main Dashboard
// Realm proxy. The ONE scheduler still validates signed GitHub OIDC and source SHA.
function hasExactKeys(input: Record<string, unknown>, expected: string[]): boolean {
  const keys = Object.keys(input).sort();
  return keys.length === expected.length && keys.every((key, i) => key === expected[i]);
}

async function isApprovedRainExitDispatch(request: NextRequest): Promise<boolean> {
  if (!request.headers.get("authorization")?.startsWith("Bearer ")) return false;
  if (!request.headers.get("content-type")?.toLowerCase().startsWith("application/json")) return false;
  const length = Number(request.headers.get("content-length") || "0");
  if (!Number.isFinite(length) || length > 4096) return false;
  const raw = await request.clone().text();
  if (!raw || raw.length > 4096) return false;
  try {
    const body: unknown = JSON.parse(raw);
    if (!body || typeof body !== "object" || Array.isArray(body)) return false;
    const v = body as Record<string, unknown>;
    if (!hasExactKeys(v, ["capability", "operation", "payload", "schema", "source_commit"])) return false;
    if (v.schema !== "agentos.runner-window-dispatch/v1") return false;
    if (v.capability !== "media.vision-studio" || v.operation !== "produce") return false;
    if (typeof v.source_commit !== "string" || !/^[0-9a-f]{40}$/.test(v.source_commit)) return false;
    if (!v.payload || typeof v.payload !== "object" || Array.isArray(v.payload)) return false;
    const payload = v.payload as Record<string, unknown>;
    return hasExactKeys(payload, ["project_id"]) && payload.project_id === "rain-exit-v001";
  } catch {
    return false;
  }
}

// Only a signed protected-main Runtime Repair workflow may actually execute
// this operation. The Dashboard validates shape; the ONE upstream verifies
// GitHub OIDC claims, exact workflow ref, event, source SHA and scheduler lock.
async function isApprovedMainRuntimeRepairDispatch(request: NextRequest): Promise<boolean> {
  if (!request.headers.get("authorization")?.startsWith("Bearer ")) return false;
  if (!request.headers.get("content-type")?.toLowerCase().startsWith("application/json")) return false;
  const length = Number(request.headers.get("content-length") || "0");
  if (!Number.isFinite(length) || length > 4096) return false;
  const raw = await request.clone().text();
  if (!raw || raw.length > 4096) return false;
  try {
    const obj: unknown = JSON.parse(raw);
    if (!obj || typeof obj !== "object" || Array.isArray(obj)) return false;
    const v = obj as Record<string, unknown>;
    if (!hasExactKeys(v, ["capability", "operation", "payload", "schema", "source_commit"])) return false;
    if (v.schema !== "agentos.runner-window-dispatch/v1" ||
        v.capability !== "agentos.runtime" || v.operation !== "repair") return false;
    if (typeof v.source_commit !== "string" || !/^[0-9a-f]{40}$/.test(v.source_commit)) return false;
    if (!v.payload || typeof v.payload !== "object" || Array.isArray(v.payload)) return false;
    return hasExactKeys(v.payload as Record<string, unknown>, []);
  } catch {
    return false;
  }
}

// This is a separate fixed migration intent, not a generic dispatch grant.
// ONE validates signed scheduler OIDC, source SHA, allowlisted action and locks.
async function isApprovedGalaxyMonitorMigration(request: NextRequest): Promise<boolean> {
  if (!request.headers.get("authorization")?.startsWith("Bearer ")) return false;
  if (!request.headers.get("content-type")?.toLowerCase().startsWith("application/json")) return false;
  const length = Number(request.headers.get("content-length") || "0");
  if (!Number.isFinite(length) || length > 4096) return false;
  const raw = await request.clone().text();
  if (!raw || raw.length > 4096) return false;
  try {
    const body: unknown = JSON.parse(raw);
    if (!body || typeof body !== "object" || Array.isArray(body)) return false;
    const v = body as Record<string, unknown>;
    if (!hasExactKeys(v, ["capability", "operation", "payload", "schema", "source_commit"])) return false;
    if (v.schema !== "agentos.runner-window-dispatch/v1") return false;
    if (v.capability !== "social.monitor" || v.operation !== "runtime.migrate") return false;
    if (typeof v.source_commit !== "string" || !/^[0-9a-f]{40}$/.test(v.source_commit)) return false;
    if (!v.payload || typeof v.payload !== "object" || Array.isArray(v.payload)) return false;
    return hasExactKeys(v.payload as Record<string, unknown>, []);
  } catch {
    return false;
  }
}

const GALAXY_MONITOR_STATUS_PATH = /^\/v1\/dispatch\/requests\/agentos\.social_threads_experiment_monitor\.migrate_runtime-[A-Za-z0-9._:-]{1,160}$/;

const RAIN_EXIT_STATUS_PATH = /^\/v1\/dispatch\/requests\/agentos\.vision_studio\.produce-[A-Za-z0-9._:-]{1,160}$/;
const RUNTIME_REPAIR_STATUS_PATH = /^\/v1\/dispatch\/requests\/agentos\.transport\.repair-[0-9]{9,12}-[0-9a-f]{8}$/;

function safePath(parts: string[]): string {
  const path = "/" + parts.map((part) => encodeURIComponent(decodeURIComponent(part))).join("/");
  if (!path.startsWith("/v1/")) throw new Error("invalid Realm path");
  return path;
}

async function proxy(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const method = request.method.toUpperCase();
  const { path: parts } = await context.params;
  const rawPath = safePath(parts || []);
  const path = rawPath.length > 1 ? rawPath.replace(/\/+$/, "") : rawPath;
  const readApprovedReceipt = method === "GET" &&
    (RAIN_EXIT_STATUS_PATH.test(path) || RUNTIME_REPAIR_STATUS_PATH.test(path) || GALAXY_MONITOR_STATUS_PATH.test(path));
  const postApprovedFilm = method === "POST" && path === "/v1/dispatch" &&
    await isApprovedRainExitDispatch(request);
  const postApprovedRuntimeRepair = method === "POST" && path === "/v1/dispatch" &&
    await isApprovedMainRuntimeRepairDispatch(request);
  const postApprovedGalaxy = method === "POST" && path === "/v1/dispatch" &&
    await isApprovedGalaxyMonitorMigration(request);
  if (!ALLOWED[method]?.has(path) && !readApprovedReceipt && !postApprovedFilm &&
      !postApprovedRuntimeRepair && !postApprovedGalaxy) {
    return Response.json(
      { ok: false, error: "Realm gateway route not allowlisted", method, path },
      { status: 404 },
    );
  }

  const incoming = new URL(request.url);
  const target = new URL(path + incoming.search, UPSTREAM);
  const headers = new Headers({ Accept: "application/json" });
  const authorization = request.headers.get("authorization");
  const contentType = request.headers.get("content-type");
  if (authorization) headers.set("authorization", authorization);
  if (contentType) headers.set("content-type", contentType);

  const init: RequestInit = { method, headers, cache: "no-store", redirect: "manual" };
  if (method !== "GET" && method !== "HEAD") init.body = await request.arrayBuffer();

  try {
    const upstream = await fetch(target, init);
    const body = await upstream.arrayBuffer();
    return new Response(body, {
      status: upstream.status,
      headers: {
        "content-type": upstream.headers.get("content-type") || "application/json; charset=utf-8",
        "cache-control": "no-store",
        "x-agentos-realm-gateway": "v0.1",
      },
    });
  } catch (error) {
    return Response.json(
      { ok: false, error: `Realm upstream unavailable: ${error instanceof Error ? error.message : "unknown"}` },
      { status: 502, headers: { "cache-control": "no-store", "x-agentos-realm-gateway": "v0.1" } },
    );
  }
}

export async function GET(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  return proxy(request, context);
}

export async function POST(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  return proxy(request, context);
}
