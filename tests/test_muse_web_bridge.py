import unittest
from unittest.mock import MagicMock, patch

from agentos_node import muse_web_bridge


class TestMuseWebBridge(unittest.TestCase):
    def test_classify_unexpected_destination(self) -> None:
        page = MagicMock()
        page.url = "https://example.com/home"
        res = muse_web_bridge.classify(page)
        self.assertEqual(res["state"], "UNEXPECTED_DESTINATION")
        self.assertFalse(res["composer_visible"])

    @patch("agentos_node.muse_web_bridge.title", return_value="Muse AI")
    @patch("agentos_node.muse_web_bridge.body_text", return_value="Welcome to Muse")
    @patch("agentos_node.muse_web_bridge.first_visible", return_value=MagicMock())
    def test_classify_ready(self, _mock_vis, _mock_body, _mock_title) -> None:
        page = MagicMock()
        page.url = "https://muse.ai/chat/session-123"
        res = muse_web_bridge.classify(page)
        self.assertEqual(res["state"], "READY")
        self.assertTrue(res["composer_visible"])
        self.assertIn("session-123", res["session_id"])

    @patch("agentos_node.muse_web_bridge.title", return_value="Meta Auth")
    @patch("agentos_node.muse_web_bridge.body_text", return_value="Continue with Meta")
    @patch("agentos_node.muse_web_bridge.first_visible", return_value=None)
    def test_classify_login_required(self, _mock_vis, _mock_body, _mock_title) -> None:
        page = MagicMock()
        page.url = "https://auth.meta.com/login"
        res = muse_web_bridge.classify(page)
        self.assertEqual(res["state"], "LOGIN_REQUIRED")
        self.assertFalse(res["composer_visible"])


if __name__ == "__main__":
    unittest.main()
