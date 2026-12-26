"""HLS live view for Tizen AVPlay.

MSE fails on some Tizen TV decoders even when the browser advertises support.
AVPlay is the TV's native pipeline, so the bridge also exposes a short-segment
HLS rendition (H.264/AAC copy, no re-encoding) that AVPlay can open directly.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import re
import secrets
import shutil
import tempfile
import time
from pathlib import Path

from aiohttp import web

from .sessions import RelayManager, RelaySession

LOGGER = logging.getLogger(__name__)

FIRST_SEGMENT_TIMEOUT = 45.0
IDLE_STOP_SECONDS = 30.0
MAX_SEGMENT_FILES = 6
SEGMENT_RE = re.compile(r"seg\d{5}\.ts\Z")


class HlsSession(RelaySession):
    def __init__(self, camera, manager: "HlsManager", audio_track: int, max_seconds: int):
        super().__init__()
        self.camera = camera
        self.manager = manager
        self.audio_track = 1 if audio_track else 0
        self.max_seconds = max_seconds
        self.id = secrets.token_urlsafe(18)
        self.dir = Path(tempfile.mkdtemp(prefix="blink-hls-"))
        self.playlist = self.dir / "index.m3u8"
        self.stream = None
        self.ffmpeg = None
        self.feed_task: asyncio.Task | None = None
        self.monitor_task: asyncio.Task | None = None
        self.liveness_task: asyncio.Task | None = None
        self.watchdog_task: asyncio.Task | None = None
        self.last_error: str | None = None
        self.last_touch = time.monotonic()
        self._stderr_task: asyncio.Task | None = None
        self._stderr_tail: list[str] = []

    @property
    def playlist_url(self) -> str:
        return f"/api/hls/{self.id}/index.m3u8"

    def touch(self) -> None:
        self.last_touch = time.monotonic()

    async def _open(self) -> None:
        self.stream = await asyncio.wait_for(
            self.camera.init_livestream(), timeout=45.0
        )
        self.mark("blink_answer_ms")
        await self.stream.start("127.0.0.1", 0)
        self.feed_task = asyncio.create_task(
            self.stream.feed(), name="blink-hls-relay"
        )
        self.feed_task.add_done_callback(self._feed_finished)
        await self._start_ffmpeg()
        await self._wait_first_segment()
        self.mark("first_segment_ms")
        self.touch()
        self.liveness_task = asyncio.create_task(
            self._liveness_loop(), name="blink-hls-liveness"
        )
        self.watchdog_task = asyncio.create_task(
            self._watchdog(), name="blink-hls-watchdog"
        )
        LOGGER.info(
            "HLS live ready for %s: Blink answered %.1f s, first segment %.1f s",
            self.camera.name,
            self.marks["blink_answer_ms"] / 1000,
            self.marks["first_segment_ms"] / 1000,
        )

    def _feed_finished(self, task: asyncio.Task) -> None:
        """Fail the start at once when Blink refuses the relay."""

        if not task.cancelled() and task.exception() is not None:
            self.last_error = str(task.exception()) or "Blink refused the live view."

    async def _start_ffmpeg(self) -> None:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("ffmpeg is not installed in the bridge container.")
        args = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "warning",
            "-fflags",
            "nobuffer",
            "-flags",
            "low_delay",
            "-analyzeduration",
            "1500000",
            "-probesize",
            "1500000",
            "-i",
            self.stream.url,
            "-map",
            "0:v:0",
            "-c:v",
            "copy",
        ]
        audio_enabled = os.environ.get("BLINK_AUDIO", "1").strip().lower() not in {
            "0",
            "false",
            "off",
            "no",
        }
        if audio_enabled:
            args += ["-map", f"0:a:{self.audio_track}?", "-c:a", "copy"]
        else:
            args += ["-an"]
        args += [
            "-max_muxing_queue_size",
            "2048",
            "-f",
            "hls",
            "-hls_time",
            "1",
            "-hls_list_size",
            str(MAX_SEGMENT_FILES),
            "-hls_flags",
            "delete_segments+independent_segments+omit_endlist+temp_file",
            "-hls_segment_filename",
            str(self.dir / "seg%05d.ts"),
            str(self.playlist),
        ]
        self.ffmpeg = await asyncio.create_subprocess_exec(
            *args,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        assert self.ffmpeg.stderr is not None
        self._stderr_task = asyncio.create_task(self._drain_stderr(self.ffmpeg.stderr))
        self.monitor_task = asyncio.create_task(
            self._monitor(), name="blink-hls-ffmpeg-monitor"
        )

    async def _drain_stderr(self, reader: asyncio.StreamReader) -> None:
        try:
            while True:
                line = await reader.readline()
                if not line:
                    return
                text = line.decode("utf-8", "replace").strip()
                if text:
                    self._stderr_tail.append(text)
                    self._stderr_tail = self._stderr_tail[-20:]
                    LOGGER.debug("hls ffmpeg: %s", text)
        except asyncio.CancelledError:
            pass
        except Exception:  # noqa: BLE001
            LOGGER.debug("hls stderr stopped", exc_info=True)

    async def _monitor(self) -> None:
        assert self.ffmpeg is not None
        code = await self.ffmpeg.wait()
        if self._stopping:
            return
        self.last_error = (
            "The HLS remuxer stopped."
            + (" " + " | ".join(self._stderr_tail[-4:]) if self._stderr_tail else "")
        )
        LOGGER.warning("HLS ffmpeg exited for %s: %s", self.camera.name, code)
        if not self._stopping and not self.finished:
            await self.stop("The HLS stream ended.")

    async def _wait_first_segment(self) -> None:
        deadline = time.monotonic() + FIRST_SEGMENT_TIMEOUT
        while time.monotonic() < deadline:
            if self.last_error:
                raise RuntimeError(self.last_error)
            if self.playlist.is_file() and self.playlist.stat().st_size > 0:
                segments = list(self.dir.glob("seg*.ts"))
                if segments and all(s.stat().st_size > 0 for s in segments):
                    text = self.playlist.read_text(encoding="utf-8", errors="replace")
                    if "#EXTINF" in text:
                        return
            await asyncio.sleep(0.1)
        if self.last_error:
            raise RuntimeError(self.last_error)
        raise RuntimeError("The camera woke up but did not produce an HLS segment.")

    async def _liveness_loop(self) -> None:
        try:
            while not self.finished:
                await asyncio.sleep(5.0)
                if time.monotonic() - self.last_touch > IDLE_STOP_SECONDS:
                    await self.stop("No HLS client requests.")
                    return
        except asyncio.CancelledError:
            pass

    async def _watchdog(self) -> None:
        try:
            await asyncio.sleep(self.max_seconds)
            await self.stop("Blink's live-view limit was reached.")
        except asyncio.CancelledError:
            pass

    async def _cleanup(self) -> None:
        for task in (self.liveness_task, self.watchdog_task):
            if task and not task.done() and task is not asyncio.current_task():
                task.cancel()
        if self.feed_task and not self.feed_task.done():
            self.feed_task.cancel()
            await asyncio.wait({self.feed_task}, timeout=2.0)
        if self.stream is not None:
            with contextlib.suppress(Exception):
                self.stream.stop()
        proc = self.ffmpeg
        if proc is not None and proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), timeout=3.0)
            except asyncio.TimeoutError:
                with contextlib.suppress(ProcessLookupError):
                    proc.kill()
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(proc.wait(), timeout=2.0)
        shutil.rmtree(self.dir, ignore_errors=True)


class HlsManager(RelayManager):
    @staticmethod
    def _key(session: HlsSession) -> tuple:
        return (str(session.camera.camera_id), session.audio_track)

    async def get_or_create(self, camera_id: str, audio_track: int = 0) -> HlsSession:
        track = 1 if audio_track else 0
        return await self._acquire(
            (str(camera_id), track),
            lambda camera: HlsSession(camera, self, track, self._max_seconds),
        )

    def active(self) -> dict[str, str]:
        return {"hls:" + key: "running" for key in self._sessions}


async def serve_hls(request: web.Request, session: HlsSession) -> web.StreamResponse:
    filename = request.match_info["filename"]
    if filename != "index.m3u8" and not SEGMENT_RE.fullmatch(filename):
        raise web.HTTPNotFound()
    path = (session.dir / filename).resolve()
    if session.dir.resolve() not in path.parents or not path.is_file():
        raise web.HTTPNotFound()
    session.touch()
    try:
        body = path.read_bytes()
    except FileNotFoundError:  # ffmpeg rotated the segment away
        raise web.HTTPNotFound() from None
    return web.Response(
        body=body,
        content_type="application/vnd.apple.mpegurl"
        if filename.endswith(".m3u8")
        else "video/mp2t",
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )
