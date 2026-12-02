"""UDP relay between PX4's offboard MAVLink link and the companion app.

PX4 SITL sends the offboard link to 127.0.0.1:<px4_side_port>. The relay binds
that port and forwards to the companion on <app_side_port>, so the harness can
sever the radio/serial link (both directions) without touching either end.

Both peers are pinned: on the host network anything local could send to these
ports, and a relay that adopts every sender as its peer could be hijacked or
cross-wired between runs. Datagrams from anyone else are dropped and counted.
"""

import asyncio
import logging

log = logging.getLogger(__name__)


class _Side(asyncio.DatagramProtocol):
    def __init__(self, relay: "UdpRelay", name: str, peer: tuple[str, int] | None):
        self.relay, self.name, self.peer = relay, name, peer
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport):  # type: ignore[override]
        self.transport = transport

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        if self.peer is None:  # no port pinned: accept the first sender, then only it
            self.peer = addr
        if addr != self.peer:
            self.relay.foreign += 1
            return
        self.relay._forward(self.name, data)


class UdpRelay:
    def __init__(self, px4_side_port: int, app_side_port: int, host: str = "127.0.0.1",
                 px4_peer_port: int | None = None):  # fmt: skip
        self.px4_side_port, self.app_side_port, self.host = px4_side_port, app_side_port, host
        self.px4_peer = (host, px4_peer_port) if px4_peer_port else None
        self.connected = True
        self.dropped = 0  # dropped while the link was cut
        self.forwarded = 0
        self.foreign = 0  # from an unexpected sender
        self._px4: _Side | None = None
        self._app: _Side | None = None

    async def start(self) -> None:
        loop = asyncio.get_running_loop()
        _, self._px4 = await loop.create_datagram_endpoint(
            lambda: _Side(self, "px4", self.px4_peer), local_addr=(self.host, self.px4_side_port)
        )
        # The app side sends from an ephemeral port to the companion's listen port,
        # and accepts replies only from that port.
        _, self._app = await loop.create_datagram_endpoint(
            lambda: _Side(self, "app", (self.host, self.app_side_port)),
            local_addr=(self.host, 0),
        )

    def cut(self) -> None:
        log.info("relay: link cut")
        self.connected = False

    def restore(self) -> None:
        log.info("relay: link restored")
        self.connected = True

    def counters(self) -> dict[str, int]:
        return {"forwarded": self.forwarded, "dropped_while_cut": self.dropped,
                "foreign": self.foreign}  # fmt: skip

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
