import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.script_crystallizer import crystallize


class TestScriptCrystallizer(unittest.TestCase):
    def test_crystallize_generates_runnable_zero_token_script_and_test(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "scripts_out"
            tst_dir = Path(tmp) / "tests_out"

            result = crystallize(
                name="demo_echo_flow",
                description="測試結晶流程",
                steps=[
                    {"name": "say_hi", "command": [sys.executable, "-c", "print('hi')"]},
                    {"name": "say_bye", "command": [sys.executable, "-c", "print('bye')"]},
                ],
                output_dir=out_dir,
                tests_dir=tst_dir,
            )

            script_path = Path(result["script_path"])
            test_path = Path(result["test_path"])
            self.assertTrue(script_path.is_file())
            self.assertTrue(test_path.is_file())

            # 驗證 --dry-run
            dry = subprocess.run(
                [sys.executable, str(script_path), "--dry-run", "--json"],
                text=True,
                capture_output=True,
                check=True,
            )
            dry_data = json.loads(dry.stdout)
            self.assertEqual(len(dry_data), 2)
            self.assertEqual(dry_data[0]["status"], "DRY_RUN")

            # 驗證實際 0-token 執行成功
            live = subprocess.run(
                [sys.executable, str(script_path), "--json"],
                text=True,
                capture_output=True,
                check=True,
            )
            live_data = json.loads(live.stdout)
            self.assertEqual(len(live_data), 2)
            self.assertTrue(all(r["status"] == "OK" and not r["llm_invoked"] for r in live_data))


if __name__ == "__main__":
    unittest.main()
