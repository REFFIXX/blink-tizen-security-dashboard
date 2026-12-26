"""The single live-view slot: switching, slow players, late players, dead relays."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from backend.mpegts import PACKET, TsReplay
from backend.sessions import SessionSuperseded
from backend.ts import TsManager, TsSession
from tests.test_warm_sessions import FakeCamera, IdleStream


class SleepyCamera(FakeCamera):
    """A battery camera: opening the live view takes far longer than a key press."""

    async def init_livestream(self) -> IdleStream:
        self.calls += 1
        await asyncio.sleep(30)
        return IdleStream()


class SwitchingTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_new_camera_interrupts_a_slow_wake_up(self) -> None:
        cameras = {"a": SleepyCamera("a"), "b": SleepyCamera("b"), "c": FakeCamera("c")}
        manager = TsManager(cameras.get)
        started = time.monotonic()
        first = asyncio.create_task(manager.get_or_create("a"))
        await asyncio.sleep(0.05)
        second = asyncio.create_task(manager.get_or_create("b"))
        third = asyncio.create_task(manager.get_or_create("c"))
        try:
            results = await asyncio.gather(first, second, third, return_exceptions=True)
            self.assertLess(time.monotonic() - started, 5)
            self.assertIsInstance(results[0], SessionSuperseded)
            self.assertIsInstance(results[1], SessionSuperseded)
            self.assertEqual(results[2].camera.camera_id, "c")
            # Skipped over, so its battery was never touched.
            self.assertEqual(cameras["b"].calls, 0)
            self.assertEqual(len(manager.active()), 1)
        finally:
            await manager.close()

    async def test_close_releases_a_camera_that_is_still_waking(self) -> None:
        manager = TsManager({"a": SleepyCamera("a")}.get)
        opening = asyncio.create_task(manager.get_or_create("a"))
        await asyncio.sleep(0.05)
        await asyncio.wait_for(manager.close(), timeout=3)
        with self.assertRaises(SessionSuperseded):
            await opening
        self.assertEqual(manager.active(), {})

    async def test_a_refused_relay_ends_the_session(self) -> None:
        class Refused(IdleStream):
            async def feed(self) -> None:
                raise ConnectionRefusedError("relay said no")

        camera = FakeCamera("a")

        async def refused() -> IdleStream:
            return Refused()

        camera.init_livestream = refused
        manager = TsManager({"a": camera}.get)
        session = await manager.get_or_create("a")
        queue = await session.attach()
        self.assertIsNone(await asyncio.wait_for(queue.get(), timeout=3))
        await asyncio.wait_for(session._stopped.wait(), timeout=3)
        self.assertEqual(manager.active(), {})


class SlowPlayerTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_player_that_falls_behind_is_told_the_stream_ended(self) -> None:
        queue: asyncio.Queue = asyncio.Queue(maxsize=2)
        queue.put_nowait(b"old")
        queue.put_nowait(b"old")
        TsSession._end_queue(queue)
        self.assertIsNone(queue.get_nowait())


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is required")
class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.temp = tempfile.TemporaryDirectory()
        path = Path(cls.temp.name) / "sample.ts"
        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=15:duration=5",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=16000:duration=5",
                "-c:v", "libx264", "-preset", "ultrafast", "-g", "30", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-f", "mpegts", str(path),
            ],
            check=True,
        )
        cls.data = path.read_bytes()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.temp.cleanup()

    def _feed(self, data: bytes, size: int) -> tuple[TsReplay, bytes]:
        replay = TsReplay()
        out = b"".join(
            replay.feed(data[offset : offset + size])
            for offset in range(0, len(data), size)
        )
        return replay, out

    def test_uneven_reads_come_out_as_the_same_whole_packets(self) -> None:
        _, out = self._feed(self.data, 1000)
        self.assertEqual(out, self.data)

    def test_garbage_is_dropped_and_sync_recovers(self) -> None:
        half = 40 * PACKET
        _, out = self._feed(self.data[:half] + b"\x00" * 77 + self.data[half:], 4096)
        self.assertEqual(out, self.data)

    def test_a_late_player_starts_on_a_decodable_keyframe(self) -> None:
        replay, _ = self._feed(self.data[: len(self.data) * 3 // 4 // PACKET * PACKET], 1300)
        snapshot = replay.snapshot()
        self.assertTrue(snapshot)
        self.assertEqual(len(snapshot) % PACKET, 0)
        self.assertLess(len(snapshot), len(self.data) // 2)
        result = subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-xerror", "-i", "-",
                "-map", "0:v:0", "-frames:v", "1", "-f", "framecrc", "-",
            ],
            input=snapshot, capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"\n0, ", b"\n" + result.stdout)

    def test_no_replay_before_the_first_keyframe(self) -> None:
        self.assertEqual(TsReplay().snapshot(), b"")


if __name__ == "__main__":
    unittest.main()
