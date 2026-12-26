"""What the raw TS and HLS relays share: one live view at a time, newest wins."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from typing import Any

LOGGER = logging.getLogger(__name__)


class SessionSuperseded(RuntimeError):
    """A newer request took the single live-view slot while this one was opening."""

    def __init__(self, message: str = "A newer request replaced this live view.") -> None:
        super().__init__(message)


class RelaySession:
    """Opening and stopping, for a session that owns one Blink relay."""

    camera: Any
    last_error: str | None

    def __init__(self) -> None:
        self.finished = False
        self._stopping = False
        self._stopped = asyncio.Event()
        self._opening: asyncio.Task | None = None
        self._created = time.monotonic()
        self.marks: dict[str, int] = {}

    def mark(self, step: str) -> None:
        """Remember when a start-up step first happened, in ms since the request."""

        self.marks.setdefault(step, round((time.monotonic() - self._created) * 1000))

    async def _open(self) -> None:
        raise NotImplementedError

    async def _cleanup(self) -> None:
        raise NotImplementedError

    async def start(self) -> None:
        self._opening = asyncio.create_task(self._open(), name="blink-relay-open")
        try:
            await self._opening
        except asyncio.CancelledError:
            if self._stopping:
                # stop() cancelled the opening, not whoever is awaiting start().
                if self.last_error:
                    raise RuntimeError(self.last_error) from None
                raise SessionSuperseded() from None
            await self.stop("The request was cancelled.")
            raise
        except Exception:
            await self.stop("The live view failed to start.")
            raise

    async def stop(self, reason: str = "Stopped.") -> None:
        if self._stopping:
            # Blink allows one live view. A caller about to open the next one
            # has to wait until this one has really hung up.
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self._stopped.wait(), timeout=10.0)
            return
        self._stopping = True
        try:
            if self._opening is not None and not self._opening.done():
                self._opening.cancel()
                await asyncio.wait({self._opening}, timeout=2.0)
            await self._cleanup()
        finally:
            self.finished = True
            self.manager.forget(self)
            self._stopped.set()
            LOGGER.info("%s stopped for %s: %s", type(self).__name__, self.camera.name, reason)


class RelayManager:
    """Keeps at most one session, and lets a new camera interrupt a slow wake-up."""

    def __init__(self, camera_lookup, max_seconds: int = 285) -> None:
        self._camera_lookup = camera_lookup
        self._max_seconds = max_seconds
        self._sessions: dict[str, Any] = {}
        self._lock = asyncio.Lock()
        self._wanted: tuple | None = None

    @staticmethod
    def _key(session) -> tuple:
        raise NotImplementedError

    async def _acquire(self, key: tuple, create):
        """Return the running session for *key*, or open one.

        Waking a battery camera takes many seconds. Without the early stop,
        pressing Right three times woke three cameras one after another.
        """

        self._wanted = key
        for session in list(self._sessions.values()):
            if self._key(session) != key:
                await session.stop("Switched to another camera.")
        async with self._lock:
            if self._wanted != key:
                raise SessionSuperseded()
            for session in list(self._sessions.values()):
                if (
                    self._key(session) == key
                    and not session.finished
                    and not session._stopping
                    and not session.last_error
                ):
                    session.touch()
                    return session
                await session.stop("Switched to another camera.")
            camera = self._camera_lookup(key[0])
            if camera is None:
                raise KeyError("Unknown camera")
            session = create(camera)
            self._sessions[session.id] = session
            try:
                await session.start()
            except BaseException:
                self._sessions.pop(session.id, None)
                raise
            return session

    def get(self, session_id: str):
        session = self._sessions.get(session_id)
        if session is None or session.finished:
            return None
        return session

    def forget(self, session) -> None:
        self._sessions.pop(session.id, None)

    async def stop_camera(self, camera_id: str) -> bool:
        if self._wanted is not None and self._wanted[0] == str(camera_id):
            self._wanted = None
        for session in list(self._sessions.values()):
            if str(session.camera.camera_id) == str(camera_id):
                await session.stop("Stopped from the app.")
                return True
        return False

    async def close(self) -> None:
        self._wanted = None
        for session in list(self._sessions.values()):
            await session.stop("Closed by the bridge.")
        self._sessions.clear()
