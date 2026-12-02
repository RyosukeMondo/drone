"""UDP relay between PX4's offboard MAVLink link and the companion app.

PX4 SITL sends the offboard link to 127.0.0.1:<px4_side_port>. The relay binds
that port and forwards to the companion on <app_side_port>, so the harness can
sever the radio/serial link (both directions) without touching either end.
"""

import asyncio
import logging

log = logging.getLogger(__name__)


class _Side(asyncio.DatagramProtocol):
    def __init__(self, relay: "UdpRelay", name: str):
        self.relay, self.name = relay, name
        self.transport: asyncio.DatagramTransport | None = None
        self.peer: tuple[str, int] | None = None

    def connection_made(self, transport):  # type: ignore[override]
        self.transport = transport

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        self.peer = addr
        self.relay._forward(self.name, data)


class UdpRelay:
    def __init__(self, px4_side_port: int, app_side_port: int, host: str = "127.0.0.1"):
        self.px4_side_port, self.app_side_port, self.host = px4_side_port, app_side_port, host
        self.connected = True
        self.dropped = 0
        self.forwarded = 0
        self._px4: _Side | None = None
        self._app: _Side | None = None

    async def start(self) -> None:
        loop = asyncio.get_running_loop()
        _, self._px4 = await loop.create_datagram_endpoint(
            lambda: _Side(self, "px4"), local_addr=(self.host, self.px4_side_port)
        )
        # The app side sends from an ephemeral port to the companion's listen port.
        _, self._app = await loop.create_datagram_endpoint(
            lambda: _Side(self, "app"), local_addr=(self.host, 0)
        )
        self._app.peer = (self.host, self.app_side_port)

    def cut(self) -> None:
        log.info("relay: link cut")
        self.connected = False

    def restore(self) -> None:
        log.info("relay: link restored")
        self.connected = True

    def close(self) -> None:
        for side in (self._px4, self._app):
            if side and side.transport:
                side.transport.close()

    def _forward(self, source: str, data: bytes) -> None:
        if not self.connected:
            self.dropped += 1
            return
        dest = self._app if source == "px4" else self._px4
        if dest is None or dest.transport is None or dest.peer is None:
            self.dropped += 1
            return
        dest.transport.sendto(data, dest.peer)
        self.forwarded += 1
