"""Start-up timing: what the bridge measures and what the TV reports back."""

from __future__ import annotations

import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

from backend import app as bridge_app
from backend.sessions import RelaySession
from backend.timing import KEEP, StartLog


def fake_session(session_id: str) -> SimpleNamespace:
    return SimpleNamespace(
        id=session_id, camera=SimpleNamespace(name="Front Door"), marks={}
    )


class StartLogTests(unittest.TestCase):
    def test_a_step_keeps_its_first_time(self) -> None:
        session = RelaySession()
        with patch("backend.sessions.time.monotonic", return_value=session._created + 2):
            session.mark("keyframe_ms")
        session.mark("keyframe_ms")
        self.assertEqual(session.marks, {"keyframe_ms": 2000})

    def test_later_bridge_steps_show_up(self) -> None:
        log, session = StartLog(), fake_session("a")
        log.begin(session, "ts")
        session.marks["keyframe_ms"] = 3000
        self.assertEqual(log.latest()["bridge"], {"keyframe_ms": 3000})

    def test_reopening_is_marked_as_warm(self) -> None:
        log, session = StartLog(), fake_session("a")
        log.begin(session, "ts")
        self.assertFalse(log.latest()["warm"])
        log.begin(session, "ts")
        self.assertTrue(log.latest()["warm"])

    def test_nonsense_from_a_client_is_dropped(self) -> None:
        log = StartLog()
        log.begin(fake_session("a"), "ts")
        bad = {"bridge_ms": "1\nfake log line", "ready_ms": -1, "playing_ms": 1e99}
        self.assertTrue(log.report("a", {**bad, "buffer_s": True, "stutters": float("nan")}))
        self.assertEqual(set(log.latest()["tv"].values()), {None})
        self.assertFalse(log.report(["a"], {}))

    def test_old_starts_are_forgotten(self) -> None:
        log = StartLog()
        for number in range(KEEP + 1):
            log.begin(fake_session(str(number)), "ts")
        self.assertFalse(log.report("0", {}))
        self.assertTrue(log.report("1", {}))


class TimingEndpointTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"BLINK_DATA_DIR": temp.name, "BRIDGE_TOKEN": ""})
        env.start()
        self.addCleanup(env.stop)
        bridge_app.BRIDGE = None
        self.client = TestClient(TestServer(bridge_app.create_app()))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)

    async def test_the_tv_report_reaches_the_log_and_doctor(self) -> None:
        bridge_app.BRIDGE.starts.begin(fake_session("secret-id"), "ts")
        report = {
            "session_id": "secret-id", "bridge_ms": 2100, "ready_ms": 5000,
            "playing_ms": 5300, "buffer_s": 4, "stutters": 0,
        }
        with self.assertLogs("backend.timing", "INFO") as logs:
            response = await self.client.post("/api/live/1/timing", json=report)
        self.assertEqual(response.status, 200)
        self.assertIn(
            "bridge answered 2.1 s, player ready 5.0 s, playing 5.3 s; buffer 4 s",
            logs.output[0],
        )
        text = await (await self.client.get("/api/doctor")).text()
        self.assertIn('"playing_ms": 5300', text)
        self.assertNotIn("secret-id", text)

    async def test_an_unknown_view_is_refused(self) -> None:
        response = await self.client.post("/api/live/1/timing", json={"session_id": "x"})
        self.assertEqual(response.status, 404)


if __name__ == "__main__":
    unittest.main()
