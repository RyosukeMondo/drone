import asyncio

from dronectl.relay import UdpRelay


class Sink(asyncio.DatagramProtocol):
    def __init__(self):
        self.got: list[bytes] = []
        self.addr = None

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        self.got.append(data)
        self.addr = addr


async def test_forwards_both_ways_and_cut_drops():
    loop = asyncio.get_running_loop()
    app_t, app = await loop.create_datagram_endpoint(Sink, local_addr=("127.0.0.1", 0))
    app_port = app_t.get_extra_info("sockname")[1]
    relay = UdpRelay(px4_side_port=0, app_side_port=app_port)
    await relay.start()
    px4_port = relay._px4.transport.get_extra_info("sockname")[1]
    px4_t, px4 = await loop.create_datagram_endpoint(Sink, local_addr=("127.0.0.1", 0))

    px4_t.sendto(b"hb", ("127.0.0.1", px4_port))
    await asyncio.sleep(0.05)
    assert app.got == [b"hb"]
    app_t.sendto(b"sp", app.addr)
    await asyncio.sleep(0.05)
    assert px4.got == [b"sp"]

    relay.cut()
    px4_t.sendto(b"lost", ("127.0.0.1", px4_port))
    await asyncio.sleep(0.05)
    assert app.got == [b"hb"]
    assert relay.dropped == 1

    relay.restore()
    px4_t.sendto(b"back", ("127.0.0.1", px4_port))
    await asyncio.sleep(0.05)
    assert app.got[-1] == b"back"
    for t in (app_t, px4_t):
        t.close()
    relay.close()
