import tempfile
import unittest
from pathlib import Path

from agent_core.saas_billing import (
    InsufficientCreditsError,
    RedeemError,
    SaaSBillingStore,
)


class TestSaaSBillingStore(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.store = SaaSBillingStore(db_path=Path(self._td.name) / "billing.sqlite3")

    def tearDown(self) -> None:
        self._td.cleanup()

    def test_ensure_account_and_monthly_renew_preserves_topup(self) -> None:
        acc = self.store.ensure_account("yam", "u1@example.com", email="u1@example.com", now_ym="2026-12")
        self.assertEqual(acc["tier"], "free")
        self.assertEqual(acc["monthly_credits"], 20)
        self.assertEqual(acc["topup_credits"], 0)
        self.assertEqual(acc["total_credits"], 20)

        # 加購 50 點（永不過期）
        acc = self.store.grant_topup_credits("yam", "u1@example.com", 50, reason="topup")
        self.assertEqual(acc["total_credits"], 70)

        # 消費 25 點：應先扣光月度 20 點，再扣加購 5 點
        acc = self.store.consume_credits("yam", "u1@example.com", 25, reason="video_analysis")
        self.assertEqual(acc["monthly_credits"], 0)
        self.assertEqual(acc["topup_credits"], 45)
        self.assertEqual(acc["total_credits"], 45)

        # 跨月 Renew：月度自動補回 20 點，加購 45 點完整保留
        acc = self.store.ensure_account("yam", "u1@example.com", now_ym="2027-01")
        self.assertEqual(acc["monthly_credits"], 20)
        self.assertEqual(acc["topup_credits"], 45)
        self.assertEqual(acc["total_credits"], 65)

    def test_insufficient_credits_raises(self) -> None:
        self.store.ensure_account("yam", "u2@example.com")
        with self.assertRaises(InsufficientCreditsError):
            self.store.consume_credits("yam", "u2@example.com", 21)

    def test_redeem_code_and_idempotency(self) -> None:
        self.store.ensure_account("yam", "u3@example.com")
        code = self.store.create_redeem_code("yam", grant_tier="pro", grant_topup_credits=100)
        acc = self.store.redeem_code("yam", "u3@example.com", code)
        self.assertEqual(acc["tier"], "pro")
        self.assertEqual(acc["monthly_credits"], 350)
        self.assertEqual(acc["topup_credits"], 100)
        self.assertTrue(acc["is_paid"])
        self.assertEqual(acc["prompt_limit"], 5)

        with self.assertRaises(RedeemError):
            self.store.redeem_code("yam", "u3@example.com", code)

    def test_gumroad_ping_idempotent_and_app_isolation(self) -> None:
        pmap = {"mglsk": {"tier": "basic", "topup_credits": 50}}
        payload = {"sale_id": "SALE-999", "email": "buyer@example.com", "product_permalink": "mglsk"}
        a1 = self.store.apply_gumroad_ping("yam", payload, pmap)
        self.assertEqual(a1["tier"], "basic")
        self.assertEqual(a1["monthly_credits"], 100)
        self.assertEqual(a1["topup_credits"], 50)

        # 重複送同一個 sale_id 不得重複入帳
        a2 = self.store.apply_gumroad_ping("yam", payload, pmap)
        self.assertEqual(a2["topup_credits"], 50)

        # 不同 app_id 完全隔離
        other = self.store.ensure_account("iftv", "buyer@example.com")
        self.assertEqual(other["tier"], "free")
        self.assertEqual(other["total_credits"], 20)
        self.assertGreaterEqual(len(self.store.list_ledger("yam", "buyer@example.com")), 2)
        self.assertEqual(len(self.store.list_accounts("yam", query="buyer")), 1)


if __name__ == "__main__":
    unittest.main()
