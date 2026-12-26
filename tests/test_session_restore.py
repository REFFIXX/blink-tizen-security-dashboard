"""A host that boots before the router must not look like a lost Blink login."""

from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import aiohttp

from backend import blink_service
from backend.blink_service import BlinkManager


class FakeBlink:
    def __init__(self, outcome, token: str = "old") -> None:
        self.outcome = outcome
        self.cameras = {}
        self.auth = SimpleNamespace(refresh_token="old", data={})
        self.token = token

    async def start(self) -> bool:
        self.auth.refresh_token = self.token
        self.auth.login_attributes = {"refresh_token": self.token, "password": "x"}
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


class RestoreTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.manager = BlinkManager(Path(self.temp.name))
        self.manager.session_file.write_text(json.dumps({"refresh_token": "old"}))

    async def asyncTearDown(self) -> None:
        await self.manager.close()
        self.temp.cleanup()

    async def _initialize(self, *attempts: FakeBlink) -> int:
        queue = list(attempts)
        with patch.object(blink_service, "RESTORE_DELAYS", (0.01,)), patch.object(
            self.manager, "_new_blink", lambda data: queue.pop(0)
        ):
            await asyncio.wait_for(self.manager.initialize(), timeout=3)
        return len(attempts) - len(queue)

    async def test_network_errors_are_retried_until_blink_answers(self) -> None:
        used = await self._initialize(
            FakeBlink(aiohttp.ClientConnectionError("no route")),
            FakeBlink(asyncio.TimeoutError()),
            FakeBlink(True),
        )
        self.assertEqual(used, 3)
        self.assertEqual(self.manager.state, "ready")

    async def test_a_refused_login_is_not_retried(self) -> None:
        used = await self._initialize(FakeBlink(False), FakeBlink(True))
        self.assertEqual(used, 1)
        self.assertEqual(self.manager.state, "login_required")

    async def test_a_rotated_refresh_token_survives_a_failed_restore(self) -> None:
        with patch.object(self.manager, "_new_blink", lambda data: FakeBlink(False, "new")):
            await self.manager._restore_saved_session()
        self.assertEqual(self.manager.state, "starting")
        saved = json.loads(self.manager.session_file.read_text())
        self.assertEqual(saved["refresh_token"], "new")
        self.assertNotIn("password", saved)


if __name__ == "__main__":
    unittest.main()
