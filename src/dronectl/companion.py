"""The onboard companion app: take off, fly a square with offboard velocity
setpoints, land.

Fault hooks (driven by the harness through signals):
  SIGTERM  clean exit: stop offboard, command Hold, exit 0.
  SIGUSR1  hang: block the event loop (a stuck perception call). MAVSDK's
           C++ thread keeps re-sending the last setpoint at 20 Hz, so PX4
           cannot tell the companion is dead.

--hardened adds two behaviours:
  * a watchdog thread: when the decision loop stops kicking it, the
    companion SIGKILLs itself. A frozen-but-streaming companion (which PX4
    cannot detect) becomes a silent one (which PX4's offboard-loss failsafe
    handles). Fail silent, let the autopilot own the safety decision.
  * yield on takeover: if PX4 leaves OFFBOARD while the companion believes
    it is in control (a failsafe, or a pilot), the companion stops its
    setpoint stream for good. Without this, PX4 returns to OFFBOARD when the
    failsafe clears and the companion silently resumes a stale plan.
"""

import argparse
import asyncio
import contextlib
import json
import logging
import os
import signal
import sys
import threading
import time

from mavsdk.asyncio import ComponentType, Configuration, Mavsdk
from mavsdk.asyncio.plugins.action import ActionAsync
from mavsdk.asyncio.plugins.offboard import OffboardAsync, VelocityNedYaw
from mavsdk.asyncio.plugins.telemetry import FlightMode, TelemetryAsync

from dronectl.mission import SquarePlan
from dronectl.watchdog import Watchdog

log = logging.getLogger("companion")
SETPOINT_HZ = 20


def event(name: str, **fields) -> None:
    """One JSON line per milestone on stdout; the harness parses these."""
    print(json.dumps({"event": name, "t": time.time(), **fields}), flush=True)


def start_watchdog_thread(wd: Watchdog, stopped: threading.Event) -> threading.Thread:
    def run():
        while not wd.check():
            if stopped.is_set():
                return
            time.sleep(0.02)
        event("watchdog_trip", stale_s=round(wd.stale_for_s, 3))
        os.kill(os.getpid(), signal.SIGKILL)

    t = threading.Thread(target=run, name="watchdog", daemon=True)
    t.start()
    return t


async def first(gen, predicate, timeout_s: float):
    async def _wait():
        async for item in gen:
            if predicate(item):
                return item

    return await asyncio.wait_for(_wait(), timeout_s)


async def watch_takeover(telem: TelemetryAsync, taken_over: asyncio.Event,
                         link_timeout_s: float) -> None:  # fmt: skip
    """Set taken_over when PX4 leaves OFFBOARD, or when its telemetry goes stale.

    A severed link hides the mode change, so silence itself must count as
    losing control: otherwise the setpoint stream resumes with the link and
    PX4 re-enters OFFBOARD as soon as its failsafe clears.
    """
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

    tasks = [asyncio.create_task(c) for c in (feed(), modes(), silence())]
    done, pending = await asyncio.wait(tasks[1:], return_when=asyncio.FIRST_COMPLETED)
    for task in [*pending, tasks[0]]:
        task.cancel()
    event("lost_control", reason=done.pop().result())
    taken_over.set()


async def fly(args) -> int:
    plan = SquarePlan(side_m=args.side, speed_m_s=args.speed)
    loop = asyncio.get_running_loop()
    hang = asyncio.Event()
    stop = asyncio.Event()
    loop.add_signal_handler(signal.SIGUSR1, hang.set)
    loop.add_signal_handler(signal.SIGTERM, stop.set)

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

        wd = Watchdog(args.watchdog_s)
        wd_stopped = threading.Event()
        if args.hardened:
            start_watchdog_thread(wd, wd_stopped)

        taken_over = asyncio.Event()
        if args.hardened:
            _yield_task = asyncio.create_task(  # noqa: RUF006 - reference kept on purpose
                watch_takeover(telem, taken_over, args.link_timeout_s)
            )

        t0 = loop.time()
        while loop.time() - t0 < plan.duration_s + 2:
            if taken_over.is_set():
                wd_stopped.set()
                # Stop streaming setpoints. Over a dead link the mode command
                # cannot be acknowledged, so do not wait for it.
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(offboard.stop(), timeout=1.0)
                event("yielded")
                await first(telem.subscribe_armed(), lambda armed: not armed, timeout_s=180)
                event("disarmed")
                return 0
            if hang.is_set():
                event("hang_injected")
                time.sleep(3600)  # deliberately blocks the event loop
            if stop.is_set():
                wd_stopped.set()
                event("clean_exit")
                await offboard.stop()
                await action.hold()
                return 0
            sp = plan.at(loop.time() - t0)
            await offboard.set_velocity_ned(
                VelocityNedYaw(sp.north_m_s, sp.east_m_s, sp.down_m_s, sp.yaw_deg)
            )
            wd.kick()
            await asyncio.sleep(1 / SETPOINT_HZ)

        wd_stopped.set()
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
    p.add_argument("--altitude", type=float, default=5.0)
    p.add_argument("--side", type=float, default=10.0)
    p.add_argument("--speed", type=float, default=2.0)
    p.add_argument("--hardened", action="store_true")
    p.add_argument("--watchdog-s", type=float, default=0.25)  # 5 missed 20 Hz periods
    p.add_argument("--link-timeout-s", type=float, default=0.5)
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, stream=sys.stderr)
    return asyncio.run(fly(args))


if __name__ == "__main__":
    sys.exit(main())
