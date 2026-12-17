"""The TV must be able to reach /api/health while Blink is still signing in."""

from __future__ import annotations

import asyncio
import os
import tempfile
import unittest
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

from pathlib import Path

from backend import app as bridge_app
from backend.blink_service import BlinkManager


class StartupTests(unittest.IsolatedAsyncioTestCase):
    async def test_health_answers_while_blink_restore_is_still_running(self) -> None:
        gate = asyncio.Event()

        async def blocked(self) -> None:
            self.state = "starting"
            await gate.wait()

        temp = tempfile.TemporaryDirectory()
        env = patch.dict(os.environ, {"BLINK_DATA_DIR": temp.name, "BRIDGE_TOKEN": ""})
        env.start()
        bridge_app.BRIDGE = None
        client = TestClient(TestServer(bridge_app.create_app()))
        try:
            with patch.object(BlinkManager, "initialize", blocked):
                try:
                    await asyncio.wait_for(client.start_server(), timeout=2)
                except asyncio.TimeoutError:
                    self.fail(
                        "HTTP server did not start while Blink restore was still running"
                    )
                response = await client.get("/api/health")
                self.assertEqual(response.status, 200)
                data = await response.json()
                self.assertEqual(data["blink"]["state"], "starting")
                self.assertFalse(data["blink"]["ready"])
        finally:
            gate.set()
            await client.close()
            env.stop()
            temp.cleanup()
            bridge_app.BRIDGE = None


class ReloginTests(unittest.IsolatedAsyncioTestCase):
    async def test_failed_sign_in_keeps_an_already_linked_session(self) -> None:
        temp = tempfile.TemporaryDirectory()
        manager = BlinkManager(Path(temp.name))
        sentinel = object()
        manager.state = "ready"
        manager.blink = sentinel

        def explode(self, login_data):
            raise RuntimeError("dns down")

        try:
            with patch.object(BlinkManager, "_new_blink", explode):
                result = await manager.begin_login("a@example.com", "secret")
            self.assertEqual(result["status"], "error")
            self.assertEqual(manager.state, "ready")
            self.assertIs(manager.blink, sentinel)
        finally:
            await manager.close()
            temp.cleanup()


if __name__ == "__main__":
    unittest.main()
