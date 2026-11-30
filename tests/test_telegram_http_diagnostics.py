from __future__ import annotations

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from teramont_monitor.models import MonitorState
from teramont_monitor.storage import load_pending, load_state, save_pending, save_state
from teramont_monitor.telegram import TelegramError, _telegram_photo_transport, _telegram_transport, send_pending
from tests.test_telegram import sample_event


class TelegramHttpDiagnosticsTests(unittest.TestCase):
    def test_http_status_is_visible_without_sensitive_response_or_request(self):
        for status in (400, 401, 403, 429, 500):
            for transport, arguments, label in (
                (_telegram_transport, ("secret-token", "private-chat", "private-text"), "Telegram delivery"),
                (_telegram_photo_transport, ("secret-token", "private-chat", "private-photo", "private-caption"), "Telegram photo delivery"),
            ):
                with self.subTest(status=status, transport=transport.__name__):
                    body = BytesIO(b'{"description":"private server response"}')
                    error = HTTPError("https://api.telegram.org/botsecret-token", status, "private reason", {}, body)
                    with patch("teramont_monitor.telegram.urlopen", side_effect=error) as request:
                        with self.assertRaises(TelegramError) as caught:
                            transport(*arguments)
                    self.assertEqual(str(caught.exception), f"{label} failed: HTTP {status}")
                    self.assertTrue(caught.exception.__suppress_context__)
                    self.assertEqual(body.tell(), 0)
                    request.assert_called_once()

    def test_http_failure_preserves_queue_and_does_not_mark_delivery(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            event = sample_event()
            save_state(root / "state.json", MonitorState())
            save_pending(root / "pending-events.json", [event])
            error = HTTPError("https://api.telegram.org/botsecret-token", 403, "private reason", {}, BytesIO(b"private"))
            with patch("teramont_monitor.telegram.urlopen", side_effect=error) as request:
                with self.assertRaisesRegex(TelegramError, "HTTP 403"):
                    send_pending(root, "secret-token", "private-chat")
            self.assertEqual(load_pending(root / "pending-events.json"), [event])
            self.assertNotIn(event.id, load_state(root / "state.json").emitted_event_ids)
            request.assert_called_once()


if __name__ == "__main__":
    unittest.main()
