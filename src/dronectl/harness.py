"""Fault-injection harness: one fresh SITL per scenario, inject a companion
failure mid-offboard, record what PX4 does, keep the ULog.

Topology:
  PX4 offboard link 127.0.0.1:14540 -> UdpRelay -> companion udpin :14541
  PX4 GCS link      127.0.0.1:14550 -> Observer (pymavlink)
"""

import asyncio
import contextlib
import json
import logging
import shutil
import signal
import sys
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from dronectl.observer import Observer
from dronectl.relay import UdpRelay
from dronectl.sim import SimContainer
from dronectl.verdict import Verdict, judge

log = logging.getLogger(__name__)

FAULT_AFTER_OFFBOARD_S = 7.0  # mid second leg: vehicle is moving east at 2 m/s
OBSERVE_AFTER_FAULT_S = 25.0


@dataclass
class Ctx:
    proc: asyncio.subprocess.Process
    relay: UdpRelay


Inject = Callable[[Ctx], Awaitable[None]]


async def _clean_exit(ctx: Ctx) -> None:
    ctx.proc.send_signal(signal.SIGTERM)


async def _process_kill(ctx: Ctx) -> None:
    ctx.proc.kill()


async def _link_cut(ctx: Ctx) -> None:
    ctx.relay.cut()
    await asyncio.sleep(10)
    ctx.relay.restore()


async def _power_loss(ctx: Ctx) -> None:
    ctx.relay.cut()
    ctx.proc.kill()


async def _hang(ctx: Ctx) -> None:
    ctx.proc.send_signal(signal.SIGUSR1)


@dataclass(frozen=True)
class Scenario:
    name: str
    summary: str
    inject: Inject | None
    hardened: bool = False
    expect_safe: bool = True


SCENARIOS: dict[str, Scenario] = {s.name: s for s in [
    Scenario("nominal", "fly the square and land", None),
    Scenario("clean_exit", "companion stops offboard, commands Hold, exits", _clean_exit),
    Scenario("process_kill", "companion SIGKILLed mid-flight", _process_kill),
    Scenario("link_cut", "MAVLink link severed 10 s, then restored", _link_cut),
    Scenario("power_loss", "companion and link die together", _power_loss),
    Scenario("frozen", "decision loop hangs; MAVSDK keeps streaming the stale setpoint",
             _hang, expect_safe=False),
    Scenario("frozen_hardened", "same hang, companion watchdog converts it to silence",
             _hang, hardened=True),
]}  # fmt: skip


async def _read_events(proc: asyncio.subprocess.Process, sink: list[dict], path: Path) -> None:
    with path.open("w") as f:
        async for line in proc.stdout:
            f.write(line.decode())
            f.flush()
            with contextlib.suppress(json.JSONDecodeError):
                sink.append(json.loads(line))


async def _wait_event(events: list[dict], name: str, timeout_s: float) -> dict:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        for e in events:
            if e.get("event") == name:
                return e
        await asyncio.sleep(0.05)
    raise TimeoutError(f"companion never reported '{name}' within {timeout_s} s; got {events}")


async def run_scenario(sc: Scenario, out: Path) -> Verdict:
    out.mkdir(parents=True, exist_ok=True)
    sim = SimContainer(name=f"drone-sim-{sc.name}", log_dir=out / "px4log")
    relay = UdpRelay(px4_side_port=14540, app_side_port=14541)
    observer = Observer()
    proc = None
    fault_t = None
    try:
        sim.start()
        await asyncio.to_thread(sim.wait_ready)
        await relay.start()
        observer.start()
        cmd = [sys.executable, "-m", "dronectl.companion"] + (["--hardened"] if sc.hardened else [])
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=(out / "companion.err").open("w")
        )
        events: list[dict] = []
        reader = asyncio.create_task(_read_events(proc, events, out / "companion.jsonl"))
        await _wait_event(events, "offboard_started", timeout_s=150)

        if sc.inject is None:
            await asyncio.wait_for(proc.wait(), timeout=120)
            await asyncio.to_thread(observer.wait_for, lambda s: not s.armed, 30)
        else:
            await asyncio.sleep(FAULT_AFTER_OFFBOARD_S)
            fault_t = time.time()
            log.info("%s: injecting fault", sc.name)
            inject = asyncio.create_task(sc.inject(Ctx(proc, relay)))
            await asyncio.sleep(OBSERVE_AFTER_FAULT_S)
            await inject
        reader.cancel()
    finally:
        if proc and proc.returncode is None:
            proc.kill()
            await proc.wait()
        observer.stop()
        relay.close()
        (out / "px4.log").write_text(sim.logs())  # before stop: --rm deletes the container
        sim.stop()

    observer.dump(out / "observer.jsonl")
    for i, ulg in enumerate(sim.ulogs()):
        shutil.copy(ulg, out / f"flight{'' if i == 0 else i}.ulg")
    verdict = judge(sc.name, observer.samples, fault_t)
    (out / "verdict.json").write_text(json.dumps(asdict(verdict), indent=2))
    return verdict
