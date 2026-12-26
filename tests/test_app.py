"""HTTP surface of the bridge, without touching Blink's servers."""

from __future__ import annotations

import os
import tempfile
import unittest
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

from backend import app as bridge_app


class AppTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(
            os.environ,
            {
                "BLINK_DATA_DIR": self.temp.name,
                "BRIDGE_TOKEN": "",
            },
            clear=False,
        )
        self.env.start()
        bridge_app.BRIDGE = None
        self.server = TestServer(bridge_app.create_app())
        self.client = TestClient(self.server)
        await self.client.start_server()

    async def asyncTearDown(self) -> None:
        await self.client.close()
        self.env.stop()
        self.temp.cleanup()

    async def test_health_is_public(self) -> None:
        response = await self.client.get("/api/health")
        self.assertEqual(response.status, 200)
        data = await response.json()
        self.assertTrue(data["ok"])
        self.assertFalse(data["blink"]["ready"])
        self.assertEqual(data["bridge"]["lan_only"], True)

    async def test_health_does_not_expose_stream_session_ids(self) -> None:
        bridge = bridge_app.BRIDGE
        bridge.hls._sessions["secret-hls-session"] = object()
        bridge.ts._sessions["secret-ts-session"] = object()
        try:
            response = await self.client.get("/api/health")
            body = await response.text()
            data = await response.json()
            doctor = await self.client.get("/api/doctor")
            doctor_body = await doctor.text()
        finally:
            bridge.hls._sessions.clear()
            bridge.ts._sessions.clear()
        self.assertNotIn("secret-hls-session", body)
        self.assertNotIn("secret-ts-session", body)
        self.assertEqual(list(data["live"]), ["stream-1", "stream-2"])
        self.assertIn("secret-hls-session", doctor_body)
        self.assertIn("secret-ts-session", doctor_body)

    async def test_setup_page_and_embedded_app_are_served(self) -> None:
        setup = await self.client.get("/setup")
        self.assertEqual(setup.status, 200)
        self.assertIn("Link your Blink account", await setup.text())
        app_page = await self.client.get("/app/")
        self.assertEqual(app_page.status, 200)
        self.assertIn("BLINK / LIVE", await app_page.text())

    async def test_cameras_requires_account(self) -> None:
        response = await self.client.get("/api/cameras")
        self.assertEqual(response.status, 409)
        data = await response.json()
        self.assertFalse(data["ok"])

    async def test_blank_login_is_rejected_without_network(self) -> None:
        response = await self.client.post(
            "/api/auth/start", json={"email": "", "password": ""}
        )
        self.assertEqual(response.status, 400)
        data = await response.json()
        self.assertEqual(data["status"], "error")

    async def test_foreign_websocket_origin_is_rejected(self) -> None:
        with self.assertRaises(Exception):
            await self.client.ws_connect(
                "/api/live/1", headers={"Origin": "https://evil.example"}
            )

    async def test_other_websites_cannot_unlink_the_account(self) -> None:
        for origin in ("https://evil.example", "null", "http://localhost:3000"):
            response = await self.client.post(
                "/api/auth/reset", data="{}", headers={"Origin": origin}
            )
            self.assertEqual(response.status, 403, origin)
        response = await self.client.post(
            "/api/live/1/stop", headers={"Origin": "https://evil.example"}
        )
        self.assertEqual(response.status, 403)

    async def test_pairing_page_and_tv_are_still_allowed(self) -> None:
        own = f"http://{self.server.host}:{self.server.port}"
        for headers in (
            {"Origin": own},
            {},
            # A TLS proxy that rewrites Host. Only a browser can set this pair.
            {"Origin": "https://blink.home", "Sec-Fetch-Site": "same-origin"},
        ):
            response = await self.client.post("/api/auth/reset", data="{}", headers=headers)
            self.assertEqual(response.status, 200, headers)
        response = await self.client.post("/api/live/1/stop", headers={"Origin": "file://"})
        self.assertEqual(response.status, 200)

    async def test_non_object_json_is_a_client_error(self) -> None:
        response = await self.client.post("/api/auth/start", data="[]")
        self.assertEqual(response.status, 400)

    async def test_non_ascii_token_is_refused_not_a_crash(self) -> None:
        bridge_app.BRIDGE.token = "secret"
        response = await self.client.get("/api/cameras", params={"token": "hemmeligtæøå"})
        self.assertEqual(response.status, 401)

    async def test_pairing_qr_code(self) -> None:
        response = await self.client.get(
            "/api/setup-qr.svg", params={"base": "http://192.168.1.20:8099"}
        )
        self.assertEqual(response.status, 200)
        self.assertEqual(response.content_type, "image/svg+xml")
        self.assertIn("<svg", await response.text())
        bad = await self.client.get("/api/setup-qr.svg", params={"base": "javascript:1"})
        self.assertEqual(bad.status, 400)

    async def test_unchanged_thumbnail_is_not_sent_twice(self) -> None:
        async def picture(camera_id):
            return b"jpeg"

        bridge_app.BRIDGE.manager.thumbnail = picture
        first = await self.client.get("/api/cameras/1/thumbnail")
        self.assertEqual(await first.read(), b"jpeg")
        second = await self.client.get(
            "/api/cameras/1/thumbnail", headers={"If-None-Match": first.headers["ETag"]}
        )
        self.assertEqual(second.status, 304)

    async def test_raw_ts_is_refused_when_audio_is_off(self) -> None:
        bridge_app.BRIDGE.manager.camera_lookup = lambda camera_id: object()
        with patch.dict(os.environ, {"BLINK_AUDIO": "0"}):
            response = await self.client.post("/api/live/1/ts")
        self.assertEqual(response.status, 503)


if __name__ == "__main__":
    unittest.main()
