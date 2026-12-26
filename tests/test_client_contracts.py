"""Locks for the bugs a new user actually hits."""

from __future__ import annotations

import unittest
from pathlib import Path

from backend.app import VERSION, redact_log_text
from backend.setup_page import render_setup_page

ROOT = Path(__file__).resolve().parent.parent


class ClientContractTests(unittest.TestCase):
    def test_setup_page_shows_the_bridge_message_not_only_the_status(self) -> None:
        html = render_setup_page()
        self.assertIn("data.message || data.error", html)

    def test_access_logs_do_not_keep_bridge_tokens(self) -> None:
        line = (
            '127.0.0.1 "GET /api/live/1?audio_track=0&token=supersecret HTTP/1.1" 101'
        )
        self.assertEqual(
            redact_log_text(line),
            '127.0.0.1 "GET /api/live/1?audio_track=0&token=*** HTTP/1.1" 101',
        )
        self.assertNotIn("supersecret", redact_log_text("GET /setup?token=supersecret"))

    def test_remote_can_toggle_the_audio_channel_back(self) -> None:
        source = (ROOT / "tizen" / "js" / "app.js").read_text(encoding="utf-8")
        self.assertNotIn("settings.audioTrack === 0 ? 1 : 0", source)
        self.assertIn("state.settingsAudio === 1 ? 0 : 1", source)

    def test_placeholder_bridge_is_rejected(self) -> None:
        source = (ROOT / "tizen" / "js" / "app.js").read_text(encoding="utf-8")
        self.assertIn("function isPlaceholderBridge", source)
        self.assertIn("your_bridge_ip", source)

    def test_avplay_waits_longer_than_the_hls_startup_budget(self) -> None:
        source = (ROOT / "tizen" / "js" / "app.js").read_text(encoding="utf-8")
        # Relay open is 45s and the first HLS segment is another 45s.
        self.assertNotIn("timeout: 75000", source)
        self.assertIn("timeout: 100000", source)
        self.assertNotIn("native HLS decoder", source)

    def test_compose_forwards_dotenv_into_the_container(self) -> None:
        text = (ROOT / "compose.yaml").read_text(encoding="utf-8")
        self.assertIn("BRIDGE_TOKEN: ${BRIDGE_TOKEN:-}", text)
        self.assertIn("BLINK_AUDIO: ${BLINK_AUDIO:-1}", text)

    def test_every_version_string_matches_the_bridge(self) -> None:
        for name, expected in {
            "tizen/config.xml": f'version="{VERSION}"',
            "tizen/index.html": f'id="footVersion">v{VERSION}<',
            "compose.yaml": f"image: blink-live:{VERSION}",
            "CHANGELOG.md": f"## {VERSION}",
        }.items():
            self.assertIn(expected, (ROOT / name).read_text(encoding="utf-8"), name)


if __name__ == "__main__":
    unittest.main()
