'use client';

import React, { useEffect, useState } from 'react';

type SubjectItem = {
  subjectId: string;
  label: string;
  isPreset: boolean;
  createdAt?: string;
  expiresAt?: string;
};

type GarmentItem = {
  garmentId: string;
  name: string;
  retailer: string;
  slot: string;
  price: number | null;
  source: {
    canonicalUrl: string;
    imageUrl: string | null;
  };
};

type SessionInfo = {
  username: string;
  isOwnerOrSystem: boolean;
  availableCredits: number;
  pricing: { cacheHit: number; tryonBatch: number; ownerWaived: boolean };
  subjects: SubjectItem[];
};

const SLOT_LABELS: Record<string, string> = {
  upper_inner: '內搭',
  upper_main: '上衣',
  upper_outer: '外套',
  lower_main: '下身',
  onepiece: '洋裝',
  socks: '襪子',
  shoes: '鞋子',
  bag: '包包',
  accessory_1: '帽子',
  accessory_2: '絲巾',
};

export default function FittingRoomPage() {
  const [session, setSession] = useState<SessionInfo | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);
  const [garments, setGarments] = useState<GarmentItem[]>([]);
  const [subjectId, setSubjectId] = useState<string>('mio');
  const [selected, setSelected] = useState<Record<string, GarmentItem>>({});
  const [uploading, setUploading] = useState(false);
  const [rendering, setRendering] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string>('');
  const [previewUrl, setPreviewUrl] = useState<string>('/personas/mio/mio-base-v2.webp');

  async function loadSession() {
    const res = await fetch('/dashboard/api/fitting-room/subject', { credentials: 'include' });
    if (res.status === 401) {
      setAuthError('請先登入 Milkcat 帳號即可使用個人試衣間與 Credits 扣點功能。');
      return;
    }
    if (res.ok) {
      const data: SessionInfo = await res.json();
      setSession(data);
      setAuthError(null);
    }
  }

  async function loadCatalog() {
    const res = await fetch('/dashboard/api/wardrobe/catalog?characterId=sunlake-milkcat-ai-001');
    if (res.ok) {
      const data = await res.json();
      setGarments(Array.isArray(data?.garments) ? data.garments : []);
    }
  }

  useEffect(() => {
    loadSession();
    loadCatalog();
  }, []);

  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setStatusMsg('正在上傳並清除 EXIF...');
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await fetch('/dashboard/api/fitting-room/subject', {
        method: 'POST',
        body: fd,
        credentials: 'include',
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data?.error || '上傳失敗');
      setSubjectId(data.subjectId);
      setStatusMsg(`已建立專屬主體 ${data.subjectId}（24 小時後自動清除）`);
      await loadSession();
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : '上傳失敗');
    } finally {
      setUploading(false);
      e.target.value = '';
    }
  }

  function toggleGarment(item: GarmentItem) {
    setSelected((prev) => {
      const next = { ...prev };
      if (next[item.slot]?.garmentId === item.garmentId) {
        delete next[item.slot];
      } else {
        next[item.slot] = item;
      }
      return next;
    });
  }

  async function handleTryOn() {
    const entries = Object.entries(selected);
    if (!entries.length) {
      setStatusMsg('請至少選擇一件單品');
      return;
    }
    setRendering(true);
    setStatusMsg('正在送出試穿任務...');
    try {
      const selectedLayers: Record<string, unknown> = {};
      for (const [slot, g] of entries) {
        selectedLayers[slot] = {
          garmentId: g.garmentId,
          name: g.name,
          layer: slot,
          sourceImageUrl: g.source.imageUrl || g.source.canonicalUrl,
        };
      }
      const res = await fetch('/dashboard/api/fitting-room/render', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({ subjectId, selectedLayers }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data?.error || '建立試穿任務失敗');

      const jobId = data.jobId;
      setStatusMsg(`試穿生成中（Job: ${jobId.slice(-8)}）...`);
      for (let i = 0; i < 60; i++) {
        await new Promise((r) => setTimeout(r, 2000));
        const poll = await fetch(`/dashboard/api/wardrobe/tryon/jobs/${encodeURIComponent(jobId)}`, {
          credentials: 'include',
        });
        if (!poll.ok) continue;
        const job = await poll.json();
        if (job?.status === 'ready' && job?.output?.asset) {
          setPreviewUrl(`${job.output.asset}?t=${Date.now()}`);
          setStatusMsg('試穿完成！');
          await loadSession();
          return;
        }
        if (job?.status === 'failed') {
          throw new Error(job?.error?.message || '試穿失敗（已自動退還 Credits）');
        }
      }
      setStatusMsg('等待逾時，請稍後重新整理查看結果。');
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : '試穿失敗');
    } finally {
      setRendering(false);
    }
  }

  return (
    <main className="min-h-screen bg-[#0b1020] text-slate-100 p-6">
      <div className="max-w-6xl mx-auto space-y-6">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">AI 試衣間（Fitting Room）</h1>
            <p className="text-sm text-slate-400">
              單一試穿引擎：可直接幫澪換裝，或上傳自己的全身照試穿（隱私隔離、24h 自動清除）
            </p>
          </div>
          {session && (
            <div className="flex items-center gap-3 text-sm">
              <span className="rounded-full bg-slate-800 px-3 py-1">
                Credits 餘額：<strong>{session.availableCredits}</strong>
              </span>
              <span className="rounded-full bg-indigo-950 border border-indigo-700 px-3 py-1 text-indigo-200">
                {session.isOwnerOrSystem
                  ? '站長／澪內部模式（免扣點）'
                  : `快取 0 點｜新生成 ${session.pricing.tryonBatch} 點／批`}
              </span>
            </div>
          )}
        </header>

        {authError && (
          <div className="rounded-lg border border-amber-700 bg-amber-950/50 p-4 text-amber-200 text-sm">
            {authError}
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <section className="lg:col-span-4 space-y-4">
            <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-4 space-y-4">
              <div className="aspect-[3/4] w-full overflow-hidden rounded-xl bg-slate-950 flex items-center justify-center">
                <img src={previewUrl} alt="試穿預覽" className="h-full w-full object-contain" />
              </div>

              <div className="space-y-2">
                <label className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  選擇試穿主體
                </label>
                <div className="flex flex-wrap gap-2">
                  {(session?.subjects || [{ subjectId: 'mio', label: '澪（預設）', isPreset: true }]).map((s) => (
                    <button
                      key={s.subjectId}
                      type="button"
                      onClick={() => {
                        setSubjectId(s.subjectId);
                        if (s.isPreset) setPreviewUrl('/personas/mio/mio-base-v2.webp');
                      }}
                      className={`rounded-lg px-3 py-1.5 text-xs font-medium border ${
                        subjectId === s.subjectId
                          ? 'border-sky-400 bg-sky-500/20 text-sky-100'
                          : 'border-slate-700 bg-slate-800 text-slate-300'
                      }`}
                    >
                      {s.label}
                    </button>
                  ))}
                </div>

                <label className="mt-2 inline-flex cursor-pointer items-center gap-2 rounded-lg border border-dashed border-slate-600 px-3 py-2 text-xs text-slate-300 hover:border-sky-400">
                  <span>{uploading ? '上傳中...' : '+ 上傳我的全身照（JPG/PNG/WEBP，24h 自動刪除）'}</span>
                  <input
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    className="hidden"
                    disabled={uploading || !session}
                    onChange={handleUpload}
                  />
                </label>
              </div>

              <button
                type="button"
                disabled={rendering || !session}
                onClick={handleTryOn}
                className="w-full rounded-xl bg-gradient-to-r from-sky-400 to-indigo-400 py-2.5 text-sm font-semibold text-slate-950 disabled:opacity-50"
              >
                {rendering ? '試穿生成中...' : `試穿這套（已選 ${Object.keys(selected).length} 件）`}
              </button>

              {statusMsg && <p className="text-xs text-slate-300">{statusMsg}</p>}
            </div>
          </section>

          <section className="lg:col-span-8">
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-4">
              {garments.map((g) => {
                const isSelected = selected[g.slot]?.garmentId === g.garmentId;
                return (
                  <button
                    key={g.garmentId}
                    type="button"
                    onClick={() => toggleGarment(g)}
                    className={`text-left rounded-xl border p-3 transition ${
                      isSelected
                        ? 'border-sky-400 bg-sky-950/40'
                        : 'border-slate-800 bg-slate-900/60 hover:border-slate-600'
                    }`}
                  >
                    <div className="aspect-[3/4] w-full overflow-hidden rounded-lg bg-slate-950 mb-2">
                      {g.source.imageUrl ? (
                        <img
                          src={g.source.imageUrl}
                          alt={g.name}
                          className="h-full w-full object-cover"
                        />
                      ) : (
                        <div className="h-full w-full flex items-center justify-center text-xs text-slate-500">
                          無預覽圖
                        </div>
                      )}
                    </div>
                    <div className="text-[11px] text-sky-300">
                      {g.retailer} · {SLOT_LABELS[g.slot] || g.slot}
                    </div>
                    <div className="text-sm font-medium truncate">{g.name}</div>
                    {g.price != null && (
                      <div className="text-xs text-slate-400">NT${g.price}</div>
                    )}
                  </button>
                );
              })}
            </div>
          </section>
        </div>
      </div>
    </main>
  );
}
