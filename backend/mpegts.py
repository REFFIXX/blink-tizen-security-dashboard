"""Packet alignment and a one-GOP replay buffer for raw MPEG-TS.

A decoder shows nothing until it has the program tables and a keyframe, and
Blink sends a keyframe only every few seconds. Keeping the current GOP lets a
player that joins a warm relay start on a keyframe straight away.
"""

from __future__ import annotations

PACKET = 188
SYNC = 0x47
MAX_GOP_BYTES = 6 * 1024 * 1024
H264 = 0x1B
HEVC = 0x24


class TsReplay:
    def __init__(self) -> None:
        self._rest = b""
        self._pmt_pid: int | None = None
        self._video_pid: int | None = None
        self._video_type = 0
        self._pat = b""
        self._pmt = b""
        self._gop: bytearray | None = None

    def feed(self, data: bytes) -> bytes:
        """Return whole packets only, and remember everything since the last keyframe."""

        data = self._rest + data
        start = self._sync(data)
        if start is None:
            self._rest = data[-(PACKET - 1) :]
            return b""
        end = start + (len(data) - start) // PACKET * PACKET
        offset = start
        while offset < end and data[offset] == SYNC:
            offset += PACKET
        if offset < end:
            # Lost sync mid-buffer: hand over the good part, realign on the rest.
            self._rest = b""
            block = data[start:offset]
            self._remember(block)
            return block + self.feed(data[offset + 1 :])
        self._rest = data[end:]
        block = data[start:end]
        self._remember(block)
        return block

    @property
    def ready(self) -> bool:
        """True once a player could start on a keyframe."""

        return bool(self._gop and self._pat and self._pmt)

    def snapshot(self) -> bytes:
        """Bytes a new player should get before live data; empty if unknown."""

        if not self.ready:
            return b""
        return self._pat + self._pmt + bytes(self._gop)

    @staticmethod
    def _sync(data: bytes) -> int | None:
        position = data.find(b"\x47")
        while position != -1:
            following = position + PACKET
            if following >= len(data) or data[following] == SYNC:
                return position
            position = data.find(b"\x47", position + 1)
        return None

    def _remember(self, block: bytes) -> None:
        keyframe = None
        for offset in range(0, len(block), PACKET):
            pid = (block[offset + 1] & 0x1F) << 8 | block[offset + 2]
            if not block[offset + 1] & 0x40:  # not the start of a table or a frame
                continue
            if pid == self._video_pid:
                if self._is_keyframe(block[offset : offset + PACKET]):
                    keyframe = offset
            elif pid == 0:
                self._read_pat(block[offset : offset + PACKET])
            elif pid == self._pmt_pid:
                self._read_pmt(block[offset : offset + PACKET])
        if keyframe is not None:
            self._gop = bytearray(block[keyframe:])
        elif self._gop is not None:
            self._gop += block
            if len(self._gop) > MAX_GOP_BYTES:
                self._gop = None

    @staticmethod
    def _payload(packet: bytes) -> bytes:
        control = packet[3] >> 4 & 3
        if not control & 1:
            return b""
        return packet[5 + packet[4] :] if control & 2 else packet[4:]

    @classmethod
    def _section(cls, packet: bytes, table: int) -> bytes:
        """A complete PSI section without its CRC, or nothing."""

        payload = cls._payload(packet)
        if not payload:
            return b""
        section = payload[1 + payload[0] :]
        if len(section) < 12 or section[0] != table:
            return b""
        length = 3 + ((section[1] & 0x0F) << 8 | section[2])
        return section[: length - 4] if length <= len(section) else b""

    def _read_pat(self, packet: bytes) -> None:
        section = self._section(packet, 0x00)
        for offset in range(8, len(section) - 3, 4):
            if section[offset] or section[offset + 1]:  # program 0 is the network table
                self._pmt_pid = (section[offset + 2] & 0x1F) << 8 | section[offset + 3]
                self._pat = packet
                return

    def _read_pmt(self, packet: bytes) -> None:
        section = self._section(packet, 0x02)
        if not section:
            return
        offset = 12 + ((section[10] & 0x0F) << 8 | section[11])
        while offset + 5 <= len(section):
            if section[offset] in (H264, HEVC):
                self._video_type = section[offset]
                self._video_pid = (section[offset + 1] & 0x1F) << 8 | section[offset + 2]
                self._pmt = packet
                return
            offset += 5 + ((section[offset + 3] & 0x0F) << 8 | section[offset + 4])

    def _is_keyframe(self, packet: bytes) -> bool:
        if packet[3] & 0x20 and packet[4] and packet[5] & 0x40:
            return True  # random access indicator
        if self._video_type != H264:
            return False
        payload = self._payload(packet)
        position = payload.find(b"\x00\x00\x01")
        while position != -1 and position + 3 < len(payload):
            if payload[position + 3] & 0x9F in (5, 7):  # IDR slice or SPS
                return True
            position = payload.find(b"\x00\x00\x01", position + 3)
        return False
