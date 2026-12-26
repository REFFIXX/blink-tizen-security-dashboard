"""Reopening the same camera must reuse the warm TS/HLS session.

AVPlay is the TV path. Those managers used to store sessions by an unguessable
id and then look them up by camera id, so the lookup always missed and the
bridge tore the warm relay down.
"""

from __future__ import annotations

import asyncio
import unittest
from unittest.mock import patch

from backend.hls import HlsManager, HlsSession
from backend.ts import TsManager


class IdleStream:
    """A relay that accepts players and never sends anything."""

    async def start(self, host: str, port: int) -> None:
        self.server = await asyncio.start_server(self._hold, host, port)

    async def _hold(self, reader, writer) -> None:
        await reader.read()
        writer.close()

    @property
    def url(self) -> str:
        return "tcp://127.0.0.1:%d" % self.server.sockets[0].getsockname()[1]

    async def feed(self) -> None:
        await asyncio.Future()

    def stop(self) -> None:
        self.server.close()


class FakeCamera:
    def __init__(self, camera_id: str) -> None:
        self.camera_id = camera_id
        self.name = camera_id
        self.calls = 0

    async def init_livestream(self) -> IdleStream:
        self.calls += 1
        return IdleStream()


class TsWarmSessionTests(unittest.IsolatedAsyncioTestCase):
    async def test_same_camera_reuses_the_running_ts_session(self) -> None:
        camera = FakeCamera("7")
        manager = TsManager(lambda camera_id: camera if camera_id == "7" else None)
        try:
            first = await manager.get_or_create("7")
            second = await manager.get_or_create("7")
            self.assertIs(first, second)
            self.assertEqual(camera.calls, 1)
            self.assertIs(manager.get(first.id), first)
        finally:
            await manager.close()

    async def test_switching_cameras_stops_the_previous_ts_session(self) -> None:
        cameras = {"a": FakeCamera("a"), "b": FakeCamera("b")}
        manager = TsManager(lambda camera_id: cameras.get(camera_id))
        try:
            first = await manager.get_or_create("a")
            second = await manager.get_or_create("b")
            self.assertTrue(first.finished)
            self.assertFalse(second.finished)
            self.assertNotEqual(first.id, second.id)
            self.assertIsNone(manager.get(first.id))
            self.assertIs(manager.get(second.id), second)
        finally:
            await manager.close()


class HlsWarmSessionTests(unittest.IsolatedAsyncioTestCase):
    async def test_same_camera_and_track_reuses_hls_and_other_track_does_not(self) -> None:
        camera = FakeCamera("7")
        manager = HlsManager(lambda camera_id: camera if camera_id == "7" else None)
        starts = 0

        async def fast_start(session: HlsSession) -> None:
            nonlocal starts
            starts += 1
            session.touch()

        try:
            with patch.object(HlsSession, "start", fast_start):
                first = await manager.get_or_create("7", 0)
                second = await manager.get_or_create("7", 0)
                other_track = await manager.get_or_create("7", 1)
            self.assertEqual(first.id, second.id)
            self.assertEqual(starts, 2)
            self.assertNotEqual(first.id, other_track.id)
            self.assertTrue(first.finished)
            self.assertIs(manager.get(other_track.id), other_track)
        finally:
            await manager.close()


if __name__ == "__main__":
    unittest.main()
