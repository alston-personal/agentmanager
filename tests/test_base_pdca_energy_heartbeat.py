import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent_core.base_pdca import BasePDCAWorker, PDCAResult


class CustomHeavyRoleWorker(BasePDCAWorker):
    """模擬繼承 Base Role 並自訂心跳間隔與精力耗損表的子角色。"""

    DEFAULT_HEARTBEAT_MINUTES = 30
    ENERGY_MAX = 50.0
    ENERGY_REGEN_PER_HOUR = 20.0
    ENERGY_COST_TABLE = {
        "deterministic_tick": 5.0,
        "video_render": 25.0,
    }


class TestBasePDCAEnergyAndHeartbeat(unittest.TestCase):
    def test_subclass_overrides_cost_table_and_preserves_base_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            worker = CustomHeavyRoleWorker("custom-heavy", data_root=Path(tmp))
            table = worker.get_energy_cost_table()
            self.assertEqual(table["deterministic_tick"], 5.0)
            self.assertEqual(table["video_render"], 25.0)
            # 仍保留 Base Role 的其他預設項目
            self.assertEqual(table["llm_reasoning"], 8.0)

    def test_heartbeat_interval_respects_role_cooldown(self):
        with tempfile.TemporaryDirectory() as tmp:
            worker = CustomHeavyRoleWorker("custom-hb", data_root=Path(tmp))
            # 覆寫 config.json 讓 heartbeat_minutes 對齊子類 30 分鐘
            cfg = worker.load_config()
            cfg["heartbeat_minutes"] = 30
            worker.config_file.write_text(json.dumps(cfg), encoding="utf-8")

            fake_result = PDCAResult("custom-hb", 1, "w1", "PASS", {}, {}, {}, {})
            with patch.object(worker, "run_cycle", return_value=fake_result) as mock_run:
                # 第一次執行應立即放行
                first = worker.tick(now_ts=1_700_000_000.0)
                self.assertEqual(first["status"], "EXECUTED")
                self.assertEqual(first["energy_before"], 50.0)
                self.assertEqual(first["energy_after"], 45.0)
                self.assertEqual(mock_run.call_count, 1)

                # 將 last_executed_at 對齊測試時間基準後，10 分鐘後呼叫應被冷卻跳過
                st = worker.load_state()
                st["last_executed_at"] = "2023-11-14T22:13:20Z"
                worker.state_file.write_text(json.dumps(st), encoding="utf-8")

                skipped = worker.tick(now_ts=1_700_000_000.0 + 600.0)
                self.assertEqual(skipped["status"], "SKIPPED_HEARTBEAT")
                self.assertEqual(mock_run.call_count, 1)

                # 30 分鐘後應再次放行
                second = worker.tick(now_ts=1_700_000_000.0 + 1800.0)
                self.assertEqual(second["status"], "EXECUTED")
                self.assertEqual(mock_run.call_count, 2)

    def test_low_energy_triggers_sleep_and_recharges_over_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            worker = CustomHeavyRoleWorker("custom-sleep", data_root=Path(tmp))
            st = worker.load_state()
            st["energy_current"] = 2.0
            st["energy_updated_at"] = "2023-11-14T22:13:20Z"
            worker.state_file.write_text(json.dumps(st), encoding="utf-8")

            # 精力 2.0 < deterministic_tick (5.0)，應進入休眠
            res = worker.tick(now_ts=1_700_000_000.0, force=True)
            self.assertEqual(res["status"], "SLEEPING_LOW_ENERGY")

            # 經過 1 小時回復 +20.0 -> 精力變為 22.0，應可順利喚醒執行並扣 5.0 剩 17.0
            fake_result = PDCAResult("custom-sleep", 1, "w2", "PASS", {}, {}, {}, {})
            with patch.object(worker, "run_cycle", return_value=fake_result):
                woke = worker.tick(now_ts=1_700_000_000.0 + 3600.0, force=True)
                self.assertEqual(woke["status"], "EXECUTED")
                self.assertEqual(woke["energy_before"], 22.0)
                self.assertEqual(woke["energy_after"], 17.0)


if __name__ == "__main__":
    unittest.main()
