"""The fault matrix: what breaks, how it is injected, what a correct system does.

Each injector stamps the fault instant (ctx.mark) immediately before the
operation that causes it, so the verdict is timed from the fault itself,
not from when the harness scheduled it.
"""

import asyncio
import signal
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from dronectl.observer import Observer
from dronectl.relay import UdpRelay


@dataclass
class Ctx:
    proc: asyncio.subprocess.Process
    relay: UdpRelay
    observer: Observer
    fault_wall: float | None = None
    notes: dict = field(default_factory=dict)

    def mark(self) -> None:
        self.fault_wall = time.time()


Inject = Callable[[Ctx], Awaitable[None]]


async def _clean_exit(ctx: Ctx) -> None:
    ctx.mark()
    ctx.proc.send_signal(signal.SIGTERM)


async def _process_kill(ctx: Ctx) -> None:
    ctx.mark()
    ctx.proc.kill()


async def _link_cut(ctx: Ctx) -> None:
    ctx.mark()
    ctx.relay.cut()
    await asyncio.sleep(10)
    ctx.relay.restore()
    ctx.notes["restored_wall"] = time.time()


async def _power_loss(ctx: Ctx) -> None:
    ctx.mark()
    ctx.relay.cut()
    ctx.proc.kill()


async def _hang(ctx: Ctx) -> None:
    ctx.mark()
    ctx.proc.send_signal(signal.SIGUSR1)


async def _hang_holding_gil(ctx: Ctx) -> None:
    ctx.mark()
    ctx.proc.send_signal(signal.SIGUSR2)


async def _pilot_lands(ctx: Ctx) -> None:
    ctx.mark()
    ctx.observer.command_land()


@dataclass(frozen=True)
class Scenario:
    name: str
    summary: str
    inject: Inject | None
    hardened: bool = False
    expect: str = "safe"  # the outcome a correct system produces
    max_observe_s: float = 90.0  # after the fault; the run ends earlier once disarmed
    require_landed: bool = True
    companion_may_command: bool = False  # may it request a flight mode after the fault?


SCENARIOS: dict[str, Scenario] = {s.name: s for s in [
    Scenario("nominal", "fly the square and land", None),
    Scenario("clean_exit", "companion stops offboard, commands Hold, exits", _clean_exit,
             require_landed=False, companion_may_command=True),  # Hold is the intent
    Scenario("process_kill", "companion SIGKILLed mid-flight", _process_kill),
    Scenario("link_cut", "MAVLink link severed 10 s, then restored", _link_cut,
             expect="unsafe"),
    Scenario("link_cut_hardened", "same cut; companion yields when it loses PX4",
             _link_cut, hardened=True),
    Scenario("power_loss", "companion and link die together", _power_loss),
    Scenario("pilot_takeover", "ground station commands Land mid-offboard", _pilot_lands),
    Scenario("pilot_takeover_hardened", "same takeover; companion yields", _pilot_lands,
             hardened=True),
    Scenario("frozen", "decision loop hangs; MAVSDK keeps streaming the stale setpoint",
             _hang, expect="unsafe", max_observe_s=25.0, require_landed=False),
    Scenario("frozen_hardened", "hang that holds the GIL; external supervisor kills it",
             _hang_holding_gil, hardened=True),
]}  # fmt: skip
