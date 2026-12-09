"""AgentOS 共用 SaaS 會員 Credits 帳本、定期 Renew、加購包與金流引擎（SQLite）。"""

from __future__ import annotations

import json
import os
import secrets
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_TIERS: Dict[str, Dict[str, Any]] = {
    "free": {"monthly_credits": 20, "prompt_limit": 1, "paid": False, "price_usd": 0},
    "basic": {"monthly_credits": 100, "prompt_limit": 2, "paid": True, "price_usd": 9},
    "pro": {"monthly_credits": 350, "prompt_limit": 5, "paid": True, "price_usd": 24},
    "studio": {"monthly_credits": 1000, "prompt_limit": 20, "paid": True, "price_usd": 59},
}


class InsufficientCreditsError(RuntimeError):
    """餘額不足時拋出。"""


class RedeemError(RuntimeError):
    """序號無效或已兌換時拋出。"""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _now_ym() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def _default_db_path() -> Path:
    data_root = os.environ.get("AGENT_DATA_ROOT", "/home/ubuntu/agent-data")
    return Path(data_root) / "saas_billing" / "billing.sqlite3"


class SaaSBillingStore:
    """多產品共用的 SaaS Credits 帳本與金流管理引擎。"""

    def __init__(
        self,
        db_path: Optional[Path | str] = None,
        tiers: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> None:
        self.db_path = Path(db_path) if db_path else _default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.tiers = tiers or DEFAULT_TIERS
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS accounts (
                    app_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    email TEXT NOT NULL DEFAULT '',
                    display_name TEXT NOT NULL DEFAULT '',
                    provider TEXT NOT NULL DEFAULT 'email',
                    tier TEXT NOT NULL DEFAULT 'free',
                    monthly_credits INTEGER NOT NULL DEFAULT 20,
                    monthly_quota INTEGER NOT NULL DEFAULT 20,
                    topup_credits INTEGER NOT NULL DEFAULT 0,
                    last_renew_ym TEXT NOT NULL,
                    is_admin INTEGER NOT NULL DEFAULT 0,
                    disabled INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (app_id, user_id)
                );

                CREATE TABLE IF NOT EXISTS ledger_entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    app_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    delta_monthly INTEGER NOT NULL DEFAULT 0,
                    delta_topup INTEGER NOT NULL DEFAULT 0,
                    reason TEXT NOT NULL,
                    external_ref TEXT,
                    meta_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                CREATE UNIQUE INDEX IF NOT EXISTS idx_ledger_ext_ref
                    ON ledger_entries(app_id, external_ref)
                    WHERE external_ref IS NOT NULL;

                CREATE TABLE IF NOT EXISTS redeem_codes (
                    code TEXT PRIMARY KEY,
                    app_id TEXT NOT NULL,
                    grant_tier TEXT,
                    grant_topup_credits INTEGER NOT NULL DEFAULT 0,
                    used_by_user_id TEXT,
                    used_at TEXT,
                    created_at TEXT NOT NULL
                );
                """
            )

    def _tier_cfg(self, tier: str) -> Dict[str, Any]:
        key = (tier or "free").lower()
        return self.tiers.get(key, self.tiers["free"])

    def _format_account(self, row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        cfg = self._tier_cfg(d["tier"])
        d["total_credits"] = int(d["monthly_credits"]) + int(d["topup_credits"])
        d["prompt_limit"] = int(cfg.get("prompt_limit", 1))
        d["is_paid"] = bool(cfg.get("paid", False))
        d["is_admin"] = bool(d["is_admin"])
        d["disabled"] = bool(d["disabled"])
        return d

    def ensure_account(
        self,
        app_id: str,
        user_id: str,
        email: str = "",
        display_name: str = "",
        provider: str = "email",
        default_tier: str = "free",
        is_admin: bool = False,
        now_ym: Optional[str] = None,
    ) -> Dict[str, Any]:
        """建立或讀取帳號，並於跨月時自動 Renew 月度 Credits。"""
        ym = now_ym or _now_ym()
        now = _now_iso()
        cfg = self._tier_cfg(default_tier)
        quota = int(cfg["monthly_credits"])

        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM accounts WHERE app_id = ? AND user_id = ?",
                (app_id, user_id),
            ).fetchone()
            if row is None:
                conn.execute(
                    """
                    INSERT INTO accounts (
                        app_id, user_id, email, display_name, provider,
                        tier, monthly_credits, monthly_quota, topup_credits,
                        last_renew_ym, is_admin, disabled, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, 0, ?, ?)
                    """,
                    (
                        app_id, user_id, email, display_name, provider,
                        default_tier.lower(), quota, quota, ym, 1 if is_admin else 0, now, now,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO ledger_entries (app_id, user_id, delta_monthly, delta_topup, reason, meta_json, created_at)
                    VALUES (?, ?, ?, 0, 'initial_grant', ?, ?)
                    """,
                    (app_id, user_id, quota, json.dumps({"tier": default_tier.lower()}), now),
                )
            else:
                # 跨月自動 Renew 月度額度（加購點數 topup_credits 永不過期保留）
                if row["last_renew_ym"] != ym:
                    cur_cfg = self._tier_cfg(row["tier"])
                    new_quota = int(cur_cfg["monthly_credits"])
                    delta = new_quota - int(row["monthly_credits"])
                    conn.execute(
                        """
                        UPDATE accounts
                        SET monthly_credits = ?, monthly_quota = ?, last_renew_ym = ?, updated_at = ?
                        WHERE app_id = ? AND user_id = ?
                        """,
                        (new_quota, new_quota, ym, now, app_id, user_id),
                    )
                    conn.execute(
                        """
                        INSERT INTO ledger_entries (app_id, user_id, delta_monthly, delta_topup, reason, meta_json, created_at)
                        VALUES (?, ?, ?, 0, 'monthly_renew', ?, ?)
                        """,
                        (app_id, user_id, delta, json.dumps({"ym": ym, "quota": new_quota}), now),
                    )
                if email and email != row["email"]:
                    conn.execute(
                        "UPDATE accounts SET email = ?, updated_at = ? WHERE app_id = ? AND user_id = ?",
                        (email, now, app_id, user_id),
                    )
            fresh = conn.execute(
                "SELECT * FROM accounts WHERE app_id = ? AND user_id = ?",
                (app_id, user_id),
            ).fetchone()
            return self._format_account(fresh)

    def consume_credits(
        self,
        app_id: str,
        user_id: str,
        cost: int,
        reason: str = "usage",
        meta: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """扣除 Credits：優先扣月度額度，不足部分再扣永不過期加購點數。"""
        if cost < 0:
            raise ValueError("cost must be >= 0")
        now = _now_iso()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM accounts WHERE app_id = ? AND user_id = ?",
                (app_id, user_id),
            ).fetchone()
            if row is None:
                raise KeyError(f"Account not found: {app_id}/{user_id}")
            if row["disabled"]:
                raise PermissionError("此帳號已停用")
            m_bal = int(row["monthly_credits"])
            t_bal = int(row["topup_credits"])
            if m_bal + t_bal < cost:
                raise InsufficientCreditsError(f"Credits 不足（需要 {cost}，目前剩餘 {m_bal + t_bal}）")

            use_m = min(m_bal, cost)
            use_t = cost - use_m
            conn.execute(
                """
                UPDATE accounts
                SET monthly_credits = ?, topup_credits = ?, updated_at = ?
                WHERE app_id = ? AND user_id = ?
                """,
                (m_bal - use_m, t_bal - use_t, now, app_id, user_id),
            )
            conn.execute(
                """
                INSERT INTO ledger_entries (app_id, user_id, delta_monthly, delta_topup, reason, meta_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (app_id, user_id, -use_m, -use_t, reason, json.dumps(meta or {}, ensure_ascii=False), now),
            )
            fresh = conn.execute(
                "SELECT * FROM accounts WHERE app_id = ? AND user_id = ?",
                (app_id, user_id),
            ).fetchone()
            return self._format_account(fresh)

    def grant_topup_credits(
        self,
        app_id: str,
        user_id: str,
        credits: int,
        reason: str = "topup",
        external_ref: Optional[str] = None,
        meta: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """發放永不過期加購／獎勵點數（支援 external_ref 冪等防重）。"""
        now = _now_iso()
        with self._lock, self._connect() as conn:
            if external_ref:
                dup = conn.execute(
                    "SELECT id FROM ledger_entries WHERE app_id = ? AND external_ref = ?",
                    (app_id, external_ref),
                ).fetchone()
                if dup:
                    row = conn.execute(
                        "SELECT * FROM accounts WHERE app_id = ? AND user_id = ?",
                        (app_id, user_id),
                    ).fetchone()
                    return self._format_account(row)
            conn.execute(
                "UPDATE accounts SET topup_credits = topup_credits + ?, updated_at = ? WHERE app_id = ? AND user_id = ?",
                (int(credits), now, app_id, user_id),
            )
            conn.execute(
                """
                INSERT INTO ledger_entries (app_id, user_id, delta_monthly, delta_topup, reason, external_ref, meta_json, created_at)
                VALUES (?, ?, 0, ?, ?, ?, ?, ?)
                """,
                (app_id, user_id, int(credits), reason, external_ref, json.dumps(meta or {}, ensure_ascii=False), now),
            )
            fresh = conn.execute(
                "SELECT * FROM accounts WHERE app_id = ? AND user_id = ?",
                (app_id, user_id),
            ).fetchone()
            return self._format_account(fresh)

    def set_tier(
        self,
        app_id: str,
        user_id: str,
        tier: str,
        reason: str = "plan_upgrade",
        external_ref: Optional[str] = None,
    ) -> Dict[str, Any]:
        """變更訂閱方案，若為升級則立即補足月度額度至新方案上限。"""
        tier_key = tier.lower()
        if tier_key not in self.tiers:
            raise ValueError(f"Unknown tier: {tier}")
        new_quota = int(self.tiers[tier_key]["monthly_credits"])
        now = _now_iso()
        with self._lock, self._connect() as conn:
            if external_ref:
                dup = conn.execute(
                    "SELECT id FROM ledger_entries WHERE app_id = ? AND external_ref = ?",
                    (app_id, external_ref),
                ).fetchone()
                if dup:
                    row = conn.execute(
                        "SELECT * FROM accounts WHERE app_id = ? AND user_id = ?",
                        (app_id, user_id),
                    ).fetchone()
                    return self._format_account(row)
            row = conn.execute(
                "SELECT * FROM accounts WHERE app_id = ? AND user_id = ?",
                (app_id, user_id),
            ).fetchone()
            if row is None:
                raise KeyError(f"Account not found: {app_id}/{user_id}")
            new_monthly = max(int(row["monthly_credits"]), new_quota) if new_quota >= int(row["monthly_quota"]) else min(int(row["monthly_credits"]), new_quota)
            delta = new_monthly - int(row["monthly_credits"])
            conn.execute(
                """
                UPDATE accounts
                SET tier = ?, monthly_credits = ?, monthly_quota = ?, updated_at = ?
                WHERE app_id = ? AND user_id = ?
                """,
                (tier_key, new_monthly, new_quota, now, app_id, user_id),
            )
            conn.execute(
                """
                INSERT INTO ledger_entries (app_id, user_id, delta_monthly, delta_topup, reason, external_ref, meta_json, created_at)
                VALUES (?, ?, ?, 0, ?, ?, ?, ?)
                """,
                (app_id, user_id, delta, reason, external_ref, json.dumps({"tier": tier_key, "quota": new_quota}), now),
            )
            fresh = conn.execute(
                "SELECT * FROM accounts WHERE app_id = ? AND user_id = ?",
                (app_id, user_id),
            ).fetchone()
            return self._format_account(fresh)

    def create_redeem_code(
        self,
        app_id: str,
        grant_tier: Optional[str] = None,
        grant_topup_credits: int = 0,
        prefix: str = "AGY",
    ) -> str:
        code = f"{prefix}-{secrets.token_hex(4).upper()}-{secrets.token_hex(4).upper()}"
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO redeem_codes (code, app_id, grant_tier, grant_topup_credits, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (code, app_id, grant_tier.lower() if grant_tier else None, int(grant_topup_credits), _now_iso()),
            )
        return code

    def redeem_code(self, app_id: str, user_id: str, code: str) -> Dict[str, Any]:
        clean = (code or "").strip().upper()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM redeem_codes WHERE code = ? AND app_id = ?",
                (clean, app_id),
            ).fetchone()
            if row is None:
                raise RedeemError("序號無效或不適用於此產品")
            if row["used_by_user_id"]:
                raise RedeemError("此序號已被兌換")
            conn.execute(
                "UPDATE redeem_codes SET used_by_user_id = ?, used_at = ? WHERE code = ?",
                (user_id, _now_iso(), clean),
            )
            grant_tier = row["grant_tier"]
            grant_topup = int(row["grant_topup_credits"])

        if grant_tier:
            self.set_tier(app_id, user_id, grant_tier, reason="redeem_code", external_ref=f"code-tier:{clean}")
        if grant_topup > 0:
            self.grant_topup_credits(app_id, user_id, grant_topup, reason="redeem_code", external_ref=f"code-topup:{clean}")
        return self.ensure_account(app_id, user_id)

    def apply_gumroad_ping(
        self,
        app_id: str,
        payload: Dict[str, Any],
        product_map: Dict[str, Dict[str, Any]],
    ) -> Dict[str, Any]:
        """處理 Gumroad Ping Webhook（支援月訂升級與單次加購包，依 sale_id 冪等防重）。"""
        sale_id = str(payload.get("sale_id") or "").strip()
        email = str(payload.get("email") or "").strip().lower()
        permalink = str(payload.get("product_permalink") or payload.get("short_product_id") or "").strip()
        if not sale_id or not email:
            raise ValueError("Missing sale_id or email in Gumroad ping")
        rule = product_map.get(permalink)
        if not rule:
            raise KeyError(f"Unmapped Gumroad product: {permalink}")

        user_id = email
        self.ensure_account(app_id, user_id, email=email, display_name=email.split("@")[0], provider="gumroad")
        if rule.get("tier"):
            self.set_tier(app_id, user_id, rule["tier"], reason="gumroad_subscription", external_ref=f"gumroad-tier:{sale_id}")
        if int(rule.get("topup_credits", 0)) > 0:
            self.grant_topup_credits(
                app_id,
                user_id,
                int(rule["topup_credits"]),
                reason="gumroad_topup",
                external_ref=f"gumroad-topup:{sale_id}",
                meta={"sale_id": sale_id, "permalink": permalink},
            )
        return self.ensure_account(app_id, user_id)

    def list_ledger(self, app_id: str, user_id: str, limit: int = 20) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, delta_monthly, delta_topup, reason, external_ref, meta_json, created_at
                FROM ledger_entries
                WHERE app_id = ? AND user_id = ?
                ORDER BY id DESC LIMIT ?
                """,
                (app_id, user_id, int(limit)),
            ).fetchall()
            return [dict(r) for r in rows]

    def list_accounts(self, app_id: str, query: str = "", limit: int = 100) -> List[Dict[str, Any]]:
        q = f"%{(query or '').strip()}%"
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM accounts
                WHERE app_id = ? AND (user_id LIKE ? OR email LIKE ? OR display_name LIKE ?)
                ORDER BY updated_at DESC LIMIT ?
                """,
                (app_id, q, q, q, int(limit)),
            ).fetchall()
            return [self._format_account(r) for r in rows]
