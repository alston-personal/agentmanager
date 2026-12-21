#!/usr/bin/env python3
import os
import stat
import tempfile
import unittest
from unittest.mock import patch
from io import StringIO
from contextlib import redirect_stdout
from pathlib import Path

from agent_core import env_store


class TestEnvStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env_file = Path(self.tmp.name) / ".env"

    def tearDown(self):
        self.tmp.cleanup()
        for k in ("TEST_ALPHA", "TEST_BETA", "TEST_QUOTED"):
            os.environ.pop(k, None)

    def test_set_get_list_delete_atomic(self):
        self.env_file.write_text("# Header comment\nEXISTING_KEY=keep_me\n", encoding="utf-8")

        env_store.set_env("TEST_ALPHA", "value123", env_file=self.env_file, sync_process_env=False)
        env_store.set_env("TEST_QUOTED", "hello world #notcomment", env_file=self.env_file, sync_process_env=False)

        mode = stat.S_IMODE(self.env_file.stat().st_mode)
        self.assertEqual(mode, 0o600)

        self.assertEqual(
            env_store.get_env("TEST_ALPHA", env_file=self.env_file, prefer_process_env=False),
            "value123",
        )
        self.assertEqual(
            env_store.get_env("TEST_QUOTED", env_file=self.env_file, prefer_process_env=False),
            "hello world #notcomment",
        )
        self.assertEqual(
            env_store.list_env_keys(env_file=self.env_file),
            ["EXISTING_KEY", "TEST_ALPHA", "TEST_QUOTED"],
        )

        # Update existing key and preserve comment
        env_store.set_env("TEST_ALPHA", "updated456", env_file=self.env_file, sync_process_env=False)
        text = self.env_file.read_text(encoding="utf-8")
        self.assertIn("# Header comment", text)
        self.assertEqual(
            env_store.get_env("TEST_ALPHA", env_file=self.env_file, prefer_process_env=False),
            "updated456",
        )

        # Delete key
        self.assertTrue(env_store.delete_env("TEST_ALPHA", env_file=self.env_file, sync_process_env=False))
        self.assertIsNone(env_store.get_env("TEST_ALPHA", env_file=self.env_file, prefer_process_env=False))
        self.assertFalse(env_store.delete_env("TEST_ALPHA", env_file=self.env_file, sync_process_env=False))

    def test_reject_invalid_key_and_multiline_value(self):
        with self.assertRaises(ValueError):
            env_store.set_env("123BAD", "val", env_file=self.env_file)
        with self.assertRaises(ValueError):
            env_store.set_env("GOOD_KEY", "line1\nline2", env_file=self.env_file)

    def test_cli_hidden_prompt_updates_through_env_store(self):
        from scripts import agentos_env

        args = ["agentos_env.py", "--env-file", str(self.env_file), "set", "TEST_ALPHA", "--prompt"]
        output = StringIO()
        with patch("sys.argv", args), patch("sys.stdin.isatty", return_value=True), \
                patch("getpass.getpass", return_value="sample-hidden-value"), redirect_stdout(output):
            self.assertEqual(agentos_env.main(), 0)
        self.assertEqual(env_store.get_env("TEST_ALPHA", env_file=self.env_file,
                                           prefer_process_env=False), "sample-hidden-value")
        self.assertNotIn("sample-hidden-value", output.getvalue())


if __name__ == "__main__":
    unittest.main()
