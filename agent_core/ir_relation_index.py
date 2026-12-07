#!/usr/bin/env python3
"""
IR Relation Index & Dynamic Lazy Projection (IR-INDEX-01, IR-INDEX-02)
----------------------------------------------------------------------
為 AgentOS ONE Canonical IR 提供概念拓撲索引與動態按需投影能力：
1. 概念萃取與關聯圖譜 (Concept Extraction & Linking):
   - 將沉澱在 continuity/*.json、execution-head.json 中的歷史 decisions、goals 萃取為概念節點。
   - 以 project_id + ir_id + 正規化決策摘要建立無碰撞的世代節點識別。
   - 快取具備版本與來源指紋驗證，並採原子寫入防損毀。
2. 骨架與動態投影 (Skeleton & Dynamic Projection):
   - 嚴格專案隔離：僅召回同 project_id 的決策；身分缺失或衝突時 fail-closed 僅回傳骨架。
   - 評分與門檻：依查詢優先序計算概念與關鍵詞相關度、穩定排序、跨世代去重、嚴格套用上限（含 0）。
   - 移除不相關兜底邏輯，無匹配時回傳空清單，避免跨專案或無關決策污染。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

IR_GRAPH_SCHEMA = "agentos.ir-relation-graph/v1"
INDEXER_VERSION = "2.0.0"

# 跨專案核心概念辭典 (可隨系統演進擴充)
IR_CONCEPTS: dict[str, tuple[str, ...]] = {
    "web_routing_and_gateway": ("nginx", "403", "http 200", "curl", "dns", "gateway", "reverse proxy", "port"),
    "security_and_credentials": ("api key", "secret", "0600", "chmod", "privacy", "detect-secrets", "token", "leak"),
    "dynamic_models": ("model_catalog", "gpt-6", "gemini thinking", "dual_agent", "inference_strength", "consensus"),
    "editorial_and_consistency": ("zeus", "小說", "章節", "矛盾", "審批", "反白", "inline annotation", "改寫", "consistency"),
    "worktree_and_concurrency": ("worktree", "pawclonepool", "parallel", "lock", "clone", "isolation"),
    "governance_and_preflight": ("constitution", "preflight", "protected_branch", "guard", "doc-code", "reality"),
    "persona_and_continuation": ("persona", "character_ir", "canonical_ir", "continuation", "avatar", "mcp", "thin client"),
    "qa_and_automation": ("redmine", "testrail", "confluence", "monthly_report", "scriptless", "issue draft"),
}

_TOKEN_RE = re.compile(r"[a-z0-9_.-]{3,}|[\u4e00-\u9fff]{2,}")


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip()).lower()


def _decision_hash(norm_text: str) -> str:
    return hashlib.sha256(norm_text.encode("utf-8")).hexdigest()[:12]


def _extract_tokens(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(text.lower()))


def extract_ir_concepts(text: str) -> list[str]:
    lower = text.lower()
    matched = []
    for concept, kws in IR_CONCEPTS.items():
        if any(kw in lower for kw in kws):
            matched.append(concept)
    return matched


def _compute_source_fingerprint(root: Path) -> str:
    projects_dir = root / "projects"
    entries: list[str] = []
    if projects_dir.is_dir():
        for proj in sorted(projects_dir.glob("*")):
            if not proj.is_dir():
                continue
            head_file = proj / "execution-head.json"
            if head_file.is_file():
                st = head_file.stat()
                entries.append(f"{proj.name}/execution-head.json:{st.st_size}:{st.st_mtime_ns}")
            cont_dir = proj / "continuity"
            if cont_dir.is_dir():
                for cfile in sorted(cont_dir.glob("*.json")):
                    if cfile.is_file():
                        st = cfile.stat()
                        entries.append(f"{proj.name}/continuity/{cfile.name}:{st.st_size}:{st.st_mtime_ns}")
    payload = "\n".join(entries).encode("utf-8")
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(serialized)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def build_ir_relation_graph(data_root: Path) -> dict[str, Any]:
    """掃描所有專案的 continuity/*.json 與 execution-head.json，構建 IR 拓撲圖譜。"""
    root = Path(data_root).resolve()
    projects_dir = root / "projects"
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    seen_edges: set[tuple[str, str, str]] = set()

    def add_node(
        nid: str,
        kind: str,
        title: str,
        ref: str,
        summary: str = "",
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        if nid not in nodes:
            nodes[nid] = {
                "id": nid,
                "kind": kind,
                "title": title,
                "raw_ref": ref,
                "summary": summary[:280],
                "metadata": metadata or {},
            }

    def add_edge(src: str, dst: str, rel: str) -> None:
        key = (src, dst, rel)
        if key not in seen_edges:
            seen_edges.add(key)
            edges.append({"source": src, "target": dst, "relation": rel})

    if projects_dir.is_dir():
        for proj in sorted(projects_dir.glob("*")):
            if not proj.is_dir():
                continue
            pname = proj.name
            cont_dir = proj / "continuity"
            head_file = proj / "execution-head.json"

            # 1. 索引 execution-head.json
            if head_file.is_file():
                try:
                    head_data = json.loads(head_file.read_text(encoding="utf-8"))
                    goal = head_data.get("active_goal") or head_data.get("goal") or ""
                    if isinstance(goal, str) and goal.strip():
                        hid = f"head:{pname}"
                        add_node(
                            hid,
                            "execution_head",
                            f"Goal of {pname}",
                            f"projects/{pname}/execution-head.json",
                            summary=goal,
                            metadata={"project_id": pname},
                        )
                        for c in extract_ir_concepts(goal):
                            cid = f"concept:{c}"
                            add_node(cid, "concept", c, "concepts")
                            add_edge(hid, cid, "targets_concept")
                except Exception:
                    pass

            # 2. 索引 continuity 中的各代 canonical IR（具世代與文字摘要防碰撞）
            if cont_dir.is_dir():
                for cfile in sorted(cont_dir.glob("*.json")):
                    try:
                        cdata = json.loads(cfile.read_text(encoding="utf-8"))
                        cir = cdata.get("canonical_ir") or cdata
                        if not isinstance(cir, dict):
                            continue
                        ir_project_id = cir.get("project_id") or pname
                        if not isinstance(ir_project_id, str) or not ir_project_id.strip():
                            continue
                        ir_project_id = ir_project_id.strip()
                        ir_id = cir.get("ir_id") or cfile.stem
                        if not isinstance(ir_id, str) or not ir_id.strip():
                            ir_id = cfile.stem
                        decisions = cir.get("decisions", [])
                        if not isinstance(decisions, list):
                            continue
                        for idx, dec in enumerate(decisions):
                            if not isinstance(dec, str) or not dec.strip():
                                continue
                            norm = _normalize_text(dec)
                            dhash = _decision_hash(norm)
                            did = f"decision:{ir_project_id}:{ir_id}:{dhash}"
                            add_node(
                                did,
                                "decision",
                                f"{ir_project_id} Dec {dhash[:6]}",
                                f"projects/{pname}/continuity/{cfile.name}#decisions[{idx}]",
                                summary=dec.strip(),
                                metadata={
                                    "project_id": ir_project_id,
                                    "ir_id": ir_id,
                                    "norm_text": norm,
                                },
                            )
                            for c in extract_ir_concepts(dec):
                                cid = f"concept:{c}"
                                add_node(cid, "concept", c, "concepts")
                                add_edge(did, cid, "relates_to_concept")
                    except Exception:
                        pass

    graph = {
        "schema": IR_GRAPH_SCHEMA,
        "indexer_version": INDEXER_VERSION,
        "source_fingerprint": _compute_source_fingerprint(root),
        "rebuilt_at": _utc_now(),
        "stats": {
            "node_count": len(nodes),
            "edge_count": len(edges),
        },
        "nodes": list(nodes.values()),
        "edges": edges,
    }

    out_file = root / "knowledge" / "ir_relation_graph.json"
    try:
        _atomic_write_json(out_file, graph)
    except Exception:
        # 寫入快取失敗時仍回傳記憶體中建構完成的圖譜，不中斷投影
        pass
    return graph


def load_or_rebuild_ir_graph(data_root: Path) -> dict[str, Any]:
    root = Path(data_root).resolve()
    out_file = root / "knowledge" / "ir_relation_graph.json"
    expected_fp = _compute_source_fingerprint(root)
    if out_file.is_file():
        try:
            d = json.loads(out_file.read_text(encoding="utf-8"))
            if (
                isinstance(d, dict)
                and d.get("schema") == IR_GRAPH_SCHEMA
                and d.get("indexer_version") == INDEXER_VERSION
                and d.get("source_fingerprint") == expected_fp
                and isinstance(d.get("nodes"), list)
                and isinstance(d.get("edges"), list)
            ):
                return d
        except Exception:
            pass
    try:
        return build_ir_relation_graph(root)
    except Exception:
        return {
            "schema": IR_GRAPH_SCHEMA,
            "indexer_version": INDEXER_VERSION,
            "source_fingerprint": expected_fp,
            "nodes": [],
            "edges": [],
        }


def project_canonical_ir(
    raw_ir: dict[str, Any],
    query_intent: str = "",
    data_root: Optional[Path] = None,
    max_recalled_decisions: int = 4,
    expected_project_id: Optional[str] = None,
) -> dict[str, Any]:
    """
    動態骨架投影：
    將 Canonical IR 精煉為「極簡骨架 + 專案隔離的意圖關聯召回決策 + 首要待辦」。
    """
    all_decisions = raw_ir.get("decisions", []) if isinstance(raw_ir.get("decisions"), list) else []
    pending_tasks = raw_ir.get("pending_tasks", []) if isinstance(raw_ir.get("pending_tasks"), list) else []
    active_goal = raw_ir.get("goal") or (
        raw_ir.get("continuation", {}).get("next_action")
        if isinstance(raw_ir.get("continuation"), dict)
        else ""
    ) or ""

    raw_project_id = raw_ir.get("project_id")
    project_id = raw_project_id.strip() if isinstance(raw_project_id, str) and raw_project_id.strip() else None

    # Fail-closed 專案身分驗證：缺失或與 expected_project_id 衝突時，絕不默認 Core，直接停用召回
    identity_valid = project_id is not None and (
        expected_project_id is None or expected_project_id.strip() == project_id
    )

    recalled_decisions: list[str] = []

    if identity_valid and max_recalled_decisions > 0:
        root = data_root or Path(os.environ.get("AGENT_DATA_ROOT", "/home/ubuntu/agent-data"))
        graph = load_or_rebuild_ir_graph(root)

        # 查詢優先序：明確 query_intent -> 首項待辦 -> active_goal
        primary_query = (
            query_intent.strip()
            if isinstance(query_intent, str) and query_intent.strip()
            else (
                pending_tasks[0]
                if pending_tasks and isinstance(pending_tasks[0], str) and pending_tasks[0].strip()
                else active_goal
            )
        )
        query_concepts = set(extract_ir_concepts(primary_query))
        query_tokens = _extract_tokens(primary_query)

        if query_concepts or query_tokens:
            # 建立 decision_id -> concepts 映射
            dec_concepts: dict[str, set[str]] = {}
            for edge in graph.get("edges", []):
                if not isinstance(edge, dict):
                    continue
                src = edge.get("source", "")
                tgt = edge.get("target", "")
                if src.startswith("decision:") and tgt.startswith("concept:"):
                    dec_concepts.setdefault(src, set()).add(tgt.split(":", 1)[1])

            scored: list[tuple[int, str, str, str]] = []
            for node in graph.get("nodes", []):
                if not isinstance(node, dict) or node.get("kind") != "decision":
                    continue
                meta = node.get("metadata") if isinstance(node.get("metadata"), dict) else {}
                # 嚴格專案隔離
                if meta.get("project_id") != project_id:
                    continue
                summary = node.get("summary", "")
                if not isinstance(summary, str) or not summary.strip():
                    continue
                did = str(node.get("id", ""))
                concept_hits = len(query_concepts & dec_concepts.get(did, set()))
                token_hits = len(query_tokens & _extract_tokens(summary))
                score = concept_hits * 3 + token_hits
                if score >= 1:
                    norm = meta.get("norm_text") or _normalize_text(summary)
                    scored.append((score, did, summary, norm))

            # 穩定排序：分數降冪，同分以 decision id 字典序升冪
            scored.sort(key=lambda item: (-item[0], item[1]))

            seen_norm: set[str] = set()
            for _score, _did, summary, norm in scored:
                if norm in seen_norm:
                    continue
                seen_norm.add(norm)
                recalled_decisions.append(summary)
                if len(recalled_decisions) >= max_recalled_decisions:
                    break

    projected_ir = {
        "schema_version": "agentos.projected-ir/v1",
        "projection_mode": "dynamic_lazy_hydrated",
        "project_id": project_id,
        "index_id": raw_ir.get("index_id"),
        "ir_id": raw_ir.get("ir_id"),
        "active_goal": active_goal,
        "next_action": raw_ir.get("next_action") or (
            raw_ir.get("continuation", {}).get("next_action")
            if isinstance(raw_ir.get("continuation"), dict)
            else None
        ),
        # 嚴格落實 One-Pending-Task-Per-Turn，只投影第一項
        "current_task": pending_tasks[0] if pending_tasks else None,
        "total_pending_count": len(pending_tasks),
        # 嚴格專案隔離與評分門檻召回，無匹配時回傳空清單
        "recalled_relevant_decisions": recalled_decisions,
        "total_historical_decisions_archived": len(all_decisions),
    }

    return projected_ir


if __name__ == "__main__":
    root = Path(os.environ.get("AGENT_DATA_ROOT", "/home/ubuntu/agent-data"))
    g = build_ir_relation_graph(root)
    print(f"✅ IR Relation Graph built: {g['stats']['node_count']} nodes, {g['stats']['edge_count']} edges")
