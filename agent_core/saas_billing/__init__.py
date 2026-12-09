"""AgentOS 共用 SaaS Credits、月度 Renew、加購包、金流與使用者管理引擎。

設計原則：
- 不重寫登入：直接接收既有 OAuth（GitHub / Google / FB / LINE）或 Email 驗證後的 user_id / email。
- 多產品隔離：以 app_id 區分不同產品（如 youtube-ai-manager、if-tv-station），單一 SQLite 即可管理全站。
- 帳本安全：所有 SQL 嚴格參數化、交易採原子鎖與冪等 external_ref，杜絕重複入帳或競態覆寫。
"""

from .store import (
    DEFAULT_TIERS,
    SaaSBillingStore,
    InsufficientCreditsError,
    RedeemError,
)

__all__ = [
    "DEFAULT_TIERS",
    "SaaSBillingStore",
    "InsufficientCreditsError",
    "RedeemError",
]
