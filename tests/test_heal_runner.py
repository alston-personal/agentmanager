import json
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.heal_runner import heal_on_error, run_command_with_heal


class TestHealRunner(unittest.TestCase):
    def test_zero_token_on_success(self):
        called = []

        def fake_llm(prompt: str):
            called.append(prompt)
            return {"status": "DIAGNOSED", "provider": "mock", "diagnosis": "should not run"}

        with tempfile.TemporaryDirectory() as tmp:
            receipt = run_command_with_heal(
                [sys.executable, "-c", "print('hello_ok')"],
                task_name="ok_task",
                llm_caller=fake_llm,
                data_root=Path(tmp),
            )
            self.assertEqual(receipt["status"], "OK")
            self.assertEqual(receipt["returncode"], 0)
            self.assertFalse(receipt["llm_invoked"])
            self.assertEqual(len(called), 0)
            self.assertIn("hello_ok", receipt["stdout"])

    def test_invokes_llm_and_writes_audit_on_failure(self):
        called = []

        def fake_llm(prompt: str):
            called.append(prompt)
            return {
                "status": "DIAGNOSED",
                "provider": "mock-llm",
                "diagnosis": "請檢查除以零錯誤並加上分母為零判斷。",
            }

        with tempfile.TemporaryDirectory() as tmp:
            receipt = run_command_with_heal(
                [sys.executable, "-c", "1 / 0"],
                task_name="div_zero_task",
                llm_caller=fake_llm,
                data_root=Path(tmp),
            )
            self.assertEqual(receipt["status"], "FAILED_WITH_DIAGNOSIS")
            self.assertNotEqual(receipt["returncode"], 0)
            self.assertTrue(receipt["llm_invoked"])
            self.assertEqual(receipt["llm_provider"], "mock-llm")
            self.assertEqual(len(called), 1)
            self.assertIn("ZeroDivisionError", called[0])

            audit_file = Path(receipt["audit_file"])
            self.assertTrue(audit_file.is_file())
            lines = audit_file.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 1)
            saved = json.loads(lines[0])
            self.assertEqual(saved["task_name"], "div_zero_task")
            self.assertEqual(saved["llm_provider"], "mock-llm")

    def test_decorator_zero_token_on_success_and_heals_on_exception(self):
        calls = []

        def fake_llm(prompt: str):
            calls.append(prompt)
            return {
                "status": "DIAGNOSED",
                "provider": "mock-decorator-llm",
                "diagnosis": "補上 KeyError 預設值即可。",
            }

        with tempfile.TemporaryDirectory() as tmp:
            @heal_on_error("demo_func", llm_caller=fake_llm, data_root=Path(tmp), reraise=False)
            def unstable(flag: bool):
                if flag:
                    return "fine"
                raise KeyError("missing_key")

            self.assertEqual(unstable(True), "fine")
            self.assertEqual(len(calls), 0)

            res = unstable(False)
            self.assertEqual(res["status"], "EXCEPTION_WITH_DIAGNOSIS")
            self.assertEqual(res["exception_type"], "KeyError")
            self.assertEqual(len(calls), 1)
            self.assertTrue(Path(res["audit_file"]).is_file())


if __name__ == "__main__":
    unittest.main()
