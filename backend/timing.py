"""How long each step of opening a camera took, for the log and /api/doctor."""

from __future__ import annotations

import logging
from collections import OrderedDict

LOGGER = logging.getLogger(__name__)
KEEP = 16
MAX_MS = 600_000
TV_STEPS = {
    "bridge_ms": "bridge answered",
    "ready_ms": "player ready",
    "playing_ms": "playing",
}


def _whole(value, highest: int) -> int | None:
    """A sane whole number from the TV, or nothing."""

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value) if 0 <= value <= highest else None


class StartLog:
    """The latest live-view starts, each with the bridge's and the TV's timings."""

    def __init__(self) -> None:
        self._starts: OrderedDict[str, dict] = OrderedDict()

    def begin(self, session, transport: str) -> None:
        """Note that a player was given *session*. A second time means it was warm."""

        warm = self._starts.pop(session.id, None) is not None
        self._starts[session.id] = {
            "camera": session.camera.name,
            "transport": transport,
            "warm": warm,
            # The live dict: later marks, such as the keyframe, still show up.
            "bridge": session.marks,
            "tv": None,
        }
        while len(self._starts) > KEEP:
            self._starts.popitem(last=False)

    def report(self, session_id, payload: dict) -> bool:
        """Add what the TV measured. All its times count from the key press."""

        start = self._starts.get(session_id) if isinstance(session_id, str) else None
        if start is None:
            return False
        tv = {key: _whole(payload.get(key), MAX_MS) for key in TV_STEPS}
        tv["buffer_s"] = _whole(payload.get("buffer_s"), 60)
        tv["stutters"] = _whole(payload.get("stutters"), 1000)
        start["tv"] = tv
        steps = ", ".join(
            f"{label} {tv[key] / 1000:.1f} s"
            for key, label in TV_STEPS.items()
            if tv[key] is not None
        )
        LOGGER.info(
            "TV start-up for %s (%s, %s): %s; buffer %s, stutters %s",
            start["camera"],
            start["transport"],
            "already running" if start["warm"] else "new",
            steps or "no times",
            "TV default" if tv["buffer_s"] is None else f"{tv['buffer_s']} s",
            tv["stutters"],
        )
        return True

    def latest(self) -> dict | None:
        return next(reversed(self._starts.values()), None)
