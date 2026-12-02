"""The onboard companion app: take off, fly a square with offboard velocity
setpoints, land.

Fault hooks (driven by the harness through signals):
  SIGTERM  clean exit: stop offboard, command Hold, exit 0.
  SIGUSR1  hang that releases the GIL (blocking sleep in the event loop).
  SIGUSR2  hang that holds the GIL (a stuck C call): no Python thread runs.
  In both hangs MAVSDK's C++ thread keeps re-sending the last setpoint at
  20 Hz, so PX4's offboard-loss detection never fires.

--hardened adds two behaviours:
  * liveness kicks to an external supervisor (dronectl.supervisor) once per
    decision-loop iteration; the supervisor SIGKILLs the companion when they
    stop, turning a frozen-but-streaming companion into a silent one.
  * yield on takeover: if PX4 leaves OFFBOARD, or its telemetry goes stale
    (a severed link hides the mode change), the companion goes silent and
    exits. It requests no mode of its own: whoever took over keeps control,
    and PX4 cannot fall back into OFFBOARD when the link returns.
"""

import argparse
import asyncio
import contextlib
import ctypes
import json
import logging
import os
import signal
import sys
import time

from mavsdk.asyncio import ComponentType, Configuration, Mavsdk
from mavsdk.asyncio.plugins.action import ActionAsync
from mavsdk.asyncio.plugins.offboard import OffboardAsync, VelocityNedYaw
from mavsdk.asyncio.plugins.telemetry import FlightMode, TelemetryAsync

from dronectl.mission import SquarePlan
from dronectl.supervisor import KICK_FD_ENV
from dronectl.watchdog import Watchdog

log = logging.getLogger("companion")
SETPOINT_HZ = 20

PLAN_ALTITUDE_M = 5.0  # the square's altitude above home
PLAN_SIDE_M = 10.0


def event(name: str, **fields) -> None:
    """One JSON line per milestone on stdout; the harness parses these."""
    print(json.dumps({"event": name, "t": time.time(), **fields}), flush=True)


class Kicker:
    """Liveness signal to the supervisor; a no-op when not supervised."""

    def __init__(self, fd: int | None):
        self._fd = fd
        if fd is not None:
            os.set_blocking(fd, False)  # never let the safety signal block the loop

    @classmethod
    def from_env(cls) -> "Kicker":
        raw = os.environ.get(KICK_FD_ENV)
        return cls(int(raw) if raw else None)

    def _send(self, b: bytes) -> None:
        if self._fd is not None:
            # pipe full: the supervisor is behind, not us
            with contextlib.suppress(BlockingIOError):
                os.write(self._fd, b)

    def kick(self) -> None:
        self._send(b"K")

    def stop(self) -> None:
        self._send(b"S")


async def first(gen, predicate, timeout_s: float):
    async def _wait():
        async for item in gen:
            if predicate(item):
                return item

    return await asyncio.wait_for(_wait(), timeout_s)


async def watch_takeover(telem: TelemetryAsync, link_timeout_s: float) -> str:
    """Return a reason as soon as PX4 leaves OFFBOARD or its telemetry goes stale."""
    link = Watchdog(link_timeout_s)

    async def feed():
        async for _ in telem.subscribe_position_velocity_ned():
            link.kick()

    async def modes():
        async for mode in telem.subscribe_flight_mode():
            if mode != FlightMode.OFFBOARD:
                return f"mode {mode.name}"

    async def silence():
        while not link.check():
            await asyncio.sleep(0.02)
        return f"no telemetry for {link.stale_for_s:.2f} s"

    feeder = asyncio.create_task(feed())
    watchers = [asyncio.create_task(modes()), asyncio.create_task(silence())]
    done, pending = await asyncio.wait(watchers, return_when=asyncio.FIRST_COMPLETED)
    for task in [*pending, feeder]:
        task.cancel()
    return done.pop().result()


def hang_holding_gil() -> None:
    # PyDLL keeps the GIL held across the call, like a stuck C extension.
    ctypes.PyDLL(None).sleep(3600)


async def fly(args) -> int:
    plan = SquarePlan(side_m=args.side, speed_m_s=args.speed)
    loop = asyncio.get_running_loop()
    hang, hang_gil, stop = asyncio.Event(), asyncio.Event(), asyncio.Event()
    loop.add_signal_handler(signal.SIGUSR1, hang.set)
    loop.add_signal_handler(signal.SIGUSR2, hang_gil.set)
    loop.add_signal_handler(signal.SIGTERM, stop.set)
    kicker = Kicker.from_env()

    config = Configuration.create_with_component_type(ComponentType.COMPANION_COMPUTER)
    async with Mavsdk(config) as sdk:
        await sdk.add_any_connection(args.address)
        system = await sdk.first_autopilot(timeout_s=30.0)
        if system is None:
            raise TimeoutError(f"no autopilot on {args.address} within 30 s")
        action, offboard = ActionAsync(system), OffboardAsync(system)
        telem = TelemetryAsync(system)
        event("connected", hardened=args.hardened)

        await first(
            telem.subscribe_health(),
            lambda h: h.is_global_position_ok and h.is_home_position_ok and h.is_armable,
            timeout_s=90,
        )
        await action.set_takeoff_altitude(args.altitude)
        await action.arm()
        event("armed")
        await action.takeoff()
        await first(
            telem.subscribe_position(),
            lambda p: p.relative_altitude_m >= args.altitude * 0.9,
            timeout_s=30,
        )
        event("takeoff_done")

        await offboard.set_velocity_ned(VelocityNedYaw(0, 0, 0, 0))
        # Clock anchor: PX4 logs this command (vehicle_command 176, OFFBOARD), so
        # the harness can map wall-clock fault times into ULog time over one
        # localhost hop instead of an ack round trip.
        event("offboard_requested")
        await offboard.start()
        event("offboard_started")

        takeover = None
        if args.hardened:
            takeover = asyncio.create_task(watch_takeover(telem, args.link_timeout_s))

        t0 = loop.time()
        while loop.time() - t0 < plan.duration_s + 2:
            if takeover is not None and takeover.done():
                kicker.stop()
                event("yielded", reason=takeover.result())
                return 0  # leaving the Mavsdk context ends all traffic: silent
            if hang.is_set():
                event("hang_injected", gil_held=False)
                time.sleep(3600)  # deliberately blocks the event loop
            if hang_gil.is_set():
                event("hang_injected", gil_held=True)
                hang_holding_gil()
            if stop.is_set():
                kicker.stop()
                event("clean_exit")
                await offboard.stop()
                await action.hold()
                return 0
            sp = plan.at(loop.time() - t0)
            await offboard.set_velocity_ned(
                VelocityNedYaw(sp.north_m_s, sp.east_m_s, sp.down_m_s, sp.yaw_deg)
            )
            kicker.kick()
            await asyncio.sleep(1 / SETPOINT_HZ)

        kicker.stop()
        if takeover is not None:
            takeover.cancel()
        await offboard.set_velocity_ned(VelocityNedYaw(0, 0, 0, 0))
        await offboard.stop()
        await action.land()
        event("landing")
        await first(telem.subscribe_in_air(), lambda in_air: not in_air, timeout_s=60)
        event("landed")
        return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--address", default="udpin://0.0.0.0:14541")
    p.add_argument("--altitude", type=float, default=PLAN_ALTITUDE_M)
    p.add_argument("--side", type=float, default=PLAN_SIDE_M)
    p.add_argument("--speed", type=float, default=2.0)
    p.add_argument("--hardened", action="store_true")
    p.add_argument("--link-timeout-s", type=float, default=0.5)
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, stream=sys.stderr)
    return asyncio.run(fly(args))


if __name__ == "__main__":
    sys.exit(main())
