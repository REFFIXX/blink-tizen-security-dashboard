"""Low-latency raw MPEG-TS relay for Samsung AVPlay.

HLS is robust, but its live edge is one camera GOP behind (about four seconds
for Blink).  AVPlay can also consume a chunked MPEG-TS HTTP stream, so this
module exposes the relay's original TS directly.  The TV app tries this path
first and transparently falls back to HLS if the firmware rejects it.

A player that joins a relay that is already running gets the current GOP first,
so reopening a camera shows a picture at once instead of after the next keyframe.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import secrets
import urllib.parse

from aiohttp import web

from .mpegts import TsReplay
from .sessions import RelayManager, RelaySession

LOGGER = logging.getLogger(__name__)
IDLE_STOP_SECONDS = 30.0


class TsSession(RelaySession):
    def __init__(self, camera, manager: "TsManager", max_seconds: int):
        super().__init__()
        self.camera = camera
        self.manager = manager
        self.max_seconds = max_seconds
        self.id = secrets.token_urlsafe(18)
        self.stream = None
        self.feed_task: asyncio.Task | None = None
        self.reader_task: asyncio.Task | None = None
        self.liveness_task: asyncio.Task | None = None
        self.watchdog_task: asyncio.Task | None = None
        self.clients: set[asyncio.Queue] = set()
        self.last_error: str | None = None
        self.last_touch = 0.0
        self._replay = TsReplay()
        self._ending: asyncio.Task | None = None

    @property
    def stream_url(self) -> str:
        return f"/api/ts/{self.id}/stream.ts"

    def touch(self) -> None:
        self.last_touch = asyncio.get_running_loop().time()

    async def _open(self) -> None:
        self.stream = await asyncio.wait_for(
            self.camera.init_livestream(), timeout=45.0
        )
        self.mark("blink_answer_ms")
        await self.stream.start("127.0.0.1", 0)
        self.feed_task = asyncio.create_task(
            self.stream.feed(), name="blink-ts-relay"
        )
        self.feed_task.add_done_callback(self._feed_finished)
        # Read from the first byte. Blink's opening keyframe can arrive before the
        # TV has opened the stream URL, and the next one is seconds away.
        self.reader_task = asyncio.create_task(
            self._read_relay(), name="blink-ts-reader"
        )
        self.touch()
        self.liveness_task = asyncio.create_task(
            self._liveness_loop(), name="blink-ts-liveness"
        )
        self.watchdog_task = asyncio.create_task(
            self._watchdog(), name="blink-ts-watchdog"
        )
        LOGGER.info("Raw TS live ready for %s", self.camera.name)

    def _feed_finished(self, task: asyncio.Task) -> None:
        """End the session when Blink refuses the relay, so the TV is not left waiting."""

        if task.cancelled() or self._stopping:
            return
        error = task.exception()
        if error is None:
            return  # the reader drains what is left and then stops the session
        self.last_error = str(error) or "Blink refused the live view."
        LOGGER.warning("Blink relay failed for %s: %s", self.camera.name, self.last_error)
        self._ending = asyncio.create_task(self.stop(self.last_error))

    async def attach(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=192)
        replay = self._replay.snapshot()
        if replay:
            queue.put_nowait(replay)
        self.clients.add(queue)
        self.touch()
        return queue

    @staticmethod
    def _end_queue(queue: asyncio.Queue) -> None:
        """Make serve() return. A full queue has no room for the end marker."""

        while not queue.empty():
            queue.get_nowait()
        queue.put_nowait(None)

    def detach(self, queue: asyncio.Queue) -> None:
        self.clients.discard(queue)
        self.touch()

    async def _read_relay(self) -> None:
        if self.stream is None:
            return
        parsed = urllib.parse.urlparse(self.stream.url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port
        if not port:
            self.last_error = "The Blink relay did not expose a TCP port."
            await self.stop(self.last_error)
            return
        writer = None
        try:
            reader, writer = await asyncio.open_connection(host, port)
            while True:
                chunk = await reader.read(65536)
                if not chunk:
                    break
                packets = self._replay.feed(chunk)
                self._note_progress()
                if not self.clients or not packets:
                    continue
                self.touch()
                for queue in list(self.clients):
                    try:
                        queue.put_nowait(packets)
                    except asyncio.QueueFull:
                        LOGGER.warning(
                            "A player fell behind on %s; closing it so it reconnects",
                            self.camera.name,
                        )
                        self.clients.discard(queue)
                        self._end_queue(queue)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            self.last_error = str(exc) or exc.__class__.__name__
            LOGGER.warning("TS relay read failed for %s: %s", self.camera.name, exc)
        finally:
            if writer is not None:
                writer.close()
                with contextlib.suppress(Exception):
                    await writer.wait_closed()
            if not self._stopping and not self.finished:
                await self.stop("The raw TS relay ended.")

    def _note_progress(self) -> None:
        self.mark("first_video_ms")
        if "keyframe_ms" in self.marks or not self._replay.ready:
            return
        self.mark("keyframe_ms")
        LOGGER.info(
            "Bridge start-up for %s: Blink answered %.1f s, first video %.1f s, keyframe %.1f s",
            self.camera.name,
            *(
                self.marks[step] / 1000
                for step in ("blink_answer_ms", "first_video_ms", "keyframe_ms")
            ),
        )

    async def _liveness_loop(self) -> None:
        try:
            while not self.finished:
                await asyncio.sleep(5.0)
                now = asyncio.get_running_loop().time()
                if now - self.last_touch > IDLE_STOP_SECONDS:
                    await self.stop("No raw TS client.")
                    return
        except asyncio.CancelledError:
            pass

    async def _watchdog(self) -> None:
        try:
            await asyncio.sleep(self.max_seconds)
            await self.stop("Blink's live-view limit was reached.")
        except asyncio.CancelledError:
            pass

    async def serve(self, request: web.Request) -> web.StreamResponse:
        if self.finished:
            raise web.HTTPNotFound()
        queue = await self.attach()
        response = web.StreamResponse(
            status=200,
            headers={
                "Content-Type": "video/mp2t",
                "Cache-Control": "no-store",
                "Connection": "keep-alive",
            },
        )
        response.enable_chunked_encoding()
        await response.prepare(request)
        try:
            while True:
                chunk = await queue.get()
                if chunk is None:
                    break
                await response.write(chunk)
                self.touch()
        except (ConnectionResetError, asyncio.CancelledError):
            pass
        except Exception as exc:  # noqa: BLE001
            LOGGER.debug("TS HTTP client ended for %s: %s", self.camera.name, exc)
        finally:
            self.detach(queue)
            with contextlib.suppress(Exception):
                await response.write_eof()
        return response

    async def _cleanup(self) -> None:
        for task in (self.liveness_task, self.watchdog_task):
            if task and not task.done() and task is not asyncio.current_task():
                task.cancel()
        for task in (self.feed_task, self.reader_task):
            if task and not task.done() and task is not asyncio.current_task():
                task.cancel()
                await asyncio.wait({task}, timeout=2.0)
        if self.stream is not None:
            with contextlib.suppress(Exception):
                self.stream.stop()
        for queue in list(self.clients):
            self._end_queue(queue)
        self.clients.clear()


class TsManager(RelayManager):
    @staticmethod
    def _key(session: TsSession) -> tuple:
        return (str(session.camera.camera_id),)

    async def get_or_create(self, camera_id: str) -> TsSession:
        return await self._acquire(
            (str(camera_id),),
            lambda camera: TsSession(camera, self, self._max_seconds),
        )

    def active(self) -> dict[str, str]:
        return {"ts:" + key: "running" for key in self._sessions}
