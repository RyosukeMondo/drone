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
from dronectl.ulog import load as load_ulog
from dronectl.verdict import Verdict, judge

log = logging.getLogger(__name__)

FAULT_AFTER_OFFBOARD_S = 7.0  # mid second leg: vehicle is moving east at 2 m/s
OBSERVE_AFTER_FAULT_S = 25.0
HEARTBEAT_PERIOD_S = 1.0


class SetupError(RuntimeError):
    """The scenario never reached the fault point: an environment problem, not a result."""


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
    expect_reentry: bool = False  # vehicle goes back to OFFBOARD after the failsafe


SCENARIOS: dict[str, Scenario] = {s.name: s for s in [
    Scenario("nominal", "fly the square and land", None),
    Scenario("clean_exit", "companion stops offboard, commands Hold, exits", _clean_exit),
    Scenario("process_kill", "companion SIGKILLed mid-flight", _process_kill),
    Scenario("link_cut", "MAVLink link severed 10 s, then restored", _link_cut,
             expect_reentry=True),
    Scenario("link_cut_hardened", "same cut, companion yields when PX4 takes over",
             _link_cut, hardened=True),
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
        try:
            await _wait_event(events, "offboard_started", timeout_s=150)
        except TimeoutError as e:
            raise SetupError(f"{sc.name}: {e}") from e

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
    ulogs = sim.ulogs()
    if not ulogs:
        raise RuntimeError(f"{sc.name}: PX4 wrote no ULog under {sim.log_dir}")
    shutil.copy(ulogs[-1], out / "flight.ulg")
    return judge_run(sc.name, out, observer.samples, fault_t)


def judge_run(name: str, out: Path, observed: list, fault_wall: float | None) -> Verdict:
    """Primary verdict from the ULog; the live observer must agree on the failsafe mode."""
    facts = load_ulog(out / "flight.ulg")
    events = {}
    for line in (out / "companion.jsonl").read_text().splitlines():
        e = json.loads(line)
        events.setdefault(e["event"], e["t"])
    fault_s = None
    if fault_wall is not None:
        anchor_wall = events.get("offboard_requested", events["offboard_started"])
        fault_s = facts.fault_time(anchor_wall, fault_wall)
    samples = facts.samples()
    verdict = judge(name, samples, fault_s, home=(samples[0].x, samples[0].y))
    cross = judge(name, observed, fault_wall) if observed else None
    agree = cross is None or (
        _same_mode(cross.first_mode_after, verdict.first_mode_after)
        and _same_timing(cross.detect_s, verdict.detect_s)
    )
    record = asdict(verdict) | {
        "fault_wall": fault_wall,  # raw input, kept so the run can be re-judged
        "fault_ulog_s": fault_s,
        "observer": None if cross is None else asdict(cross),
        "observer_agrees": agree,
    }
    (out / "verdict.json").write_text(json.dumps(record, indent=2))
    if not agree:
        log.warning("%s: observer saw %s, ULog says %s", name,
                    cross.first_mode_after, verdict.first_mode_after)  # fmt: skip
    return verdict


def _same_timing(observer_s: float | None, ulog_s: float | None) -> bool:
    """The observer learns the mode from the 1 Hz HEARTBEAT, so it may lag the
    ULog by up to one period (plus scheduling slack), but never lead it much."""
    if observer_s is None or ulog_s is None:
        return observer_s is None and ulog_s is None
    return -0.2 <= observer_s - ulog_s <= HEARTBEAT_PERIOD_S + 0.2


def _same_mode(observer_mode: str | None, ulog_mode: str | None) -> bool:
    """pymavlink names PX4 modes without the AUTO_ prefix (RTL vs AUTO_RTL)."""
    norm = {"AUTO_LOITER": "LOITER", "AUTO_RTL": "RTL", "AUTO_LAND": "LAND"}
    return norm.get(ulog_mode, ulog_mode) == norm.get(observer_mode, observer_mode)
