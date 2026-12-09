from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from agent_core.proactive_event_router import (
    ProactiveEvent,
    ProactiveEventRouter,
    classify_tier,
)


class ProactiveEventRouterTests(unittest.TestCase):
    def test_classify_tier_rules(self) -> None:
        t3 = ProactiveEvent(
            source_guard="antigravity_one_hook",
            event_type="ir_selector_stale",
            severity="critical",
            dedupe_key="ir:stale",
            summary="stale",
            recommended_action="align",
        )
        t2 = ProactiveEvent(
            source_guard="unmerged_branch_guard",
            event_type="unmerged_branch_stale",
            severity="warn",
            dedupe_key="branch:stale",
            summary="branch",
            recommended_action="review",
        )
        t1 = ProactiveEvent(
            source_guard="cdp_cleaner",
            event_type="idle_cdp_tabs",
            severity="info",
            dedupe_key="cdp:idle",
            summary="idle tabs",
            recommended_action="cleanup",
        )
        self.assertEqual(classify_tier(t3), "tier3_human_escalation")
        self.assertEqual(classify_tier(t2), "tier2_role_dispatch")
        self.assertEqual(classify_tier(t1), "tier1_auto_remediate")

    def test_dry_run_has_zero_side_effects(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            router = ProactiveEventRouter(data_root=tmp)
            event = ProactiveEvent(
                source_guard="deploy_parity_guard",
                event_type="deploy_parity_drift",
                severity="critical",
                dedupe_key="deploy:drift",
                summary="drift",
                recommended_action="redeploy",
            )
            receipt = router.route([event], dry_run=True)
            self.assertTrue(receipt["dry_run"])
            self.assertEqual(receipt["counts"]["tier3_human_escalation"], 1)
            self.assertEqual(receipt["decisions"][0]["action"], "would_escalate_to_human")
            self.assertFalse(router.ledger_path.exists())
            self.assertFalse(router.atlas_inbox_dir.exists())

    def test_cooldown_dedupe_and_expiry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            router = ProactiveEventRouter(data_root=tmp, cooldown_seconds=3600)
            t0 = datetime(2026, 12, 9, 10, 0, 0, tzinfo=timezone.utc)
            event = ProactiveEvent(
                source_guard="unmerged_branch_guard",
                event_type="unmerged_branch_stale",
                severity="warn",
                dedupe_key="branch:stale",
                summary="stale branch",
                recommended_action="clean up",
            )

            r1 = router.route([event], dry_run=False, now=t0)
            self.assertEqual(r1["counts"]["routed"], 1)
            self.assertEqual(r1["counts"]["tier2_role_dispatch"], 1)
            card_path = Path(r1["decisions"][0]["inbox_card_path"])
            self.assertTrue(card_path.is_file())
            card = json.loads(card_path.read_text(encoding="utf-8"))
            self.assertFalse(card["requires_human_decision"])

            # Within 1h cooldown -> suppressed
            r2 = router.route([event], dry_run=False, now=t0 + timedelta(minutes=30))
            self.assertEqual(r2["counts"]["routed"], 0)
            self.assertEqual(r2["counts"]["suppressed_cooldown"], 1)

            # After 1h cooldown -> routed again
            r3 = router.route([event], dry_run=False, now=t0 + timedelta(hours=2))
            self.assertEqual(r3["counts"]["routed"], 1)
            self.assertEqual(r3["counts"]["suppressed_cooldown"], 0)

    def test_tier1_handler_and_error_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            called: list[str] = []

            def ok_handler(evt: ProactiveEvent) -> dict[str, str]:
                called.append(evt.event_id)
                return {"cleaned": "ok"}

            def bad_handler(_evt: ProactiveEvent) -> dict[str, str]:
                raise RuntimeError("boom")

            router = ProactiveEventRouter(
                data_root=tmp,
                tier1_handlers={"idle_cdp_tabs": ok_handler, "broken_task": bad_handler},
            )
            e_ok = ProactiveEvent(
                source_guard="cdp_cleaner",
                event_type="idle_cdp_tabs",
                severity="info",
                dedupe_key="cdp:1",
                summary="clean",
                recommended_action="clean",
            )
            e_bad = ProactiveEvent(
                source_guard="broken_guard",
                event_type="broken_task",
                severity="info",
                dedupe_key="broken:1",
                summary="broken",
                recommended_action="fix",
            )
            receipt = router.route([e_bad, e_ok], dry_run=False)
            self.assertEqual(receipt["counts"]["errors"], 1)
            self.assertEqual(receipt["counts"]["routed"], 1)
            self.assertEqual(called, [e_ok.event_id])

    def test_telegram_notification_respects_dry_run(self) -> None:
        from scripts.proactive_sentinel_tick import notify_telegram_escalations

        fake_receipt = {
            "decisions": [
                {
                    "tier": "tier3_human_escalation",
                    "action": "would_escalate_to_human",
                    "source_guard": "deploy_parity_guard",
                    "dedupe_key": "deploy:drift",
                    "recommended_action": "redeploy",
                }
            ]
        }
        res = notify_telegram_escalations(fake_receipt, dry_run=True)
        self.assertFalse(res["sent"])
        self.assertEqual(res["reason"], "dry_run")
        self.assertEqual(res["count"], 1)


if __name__ == "__main__":
    unittest.main()
