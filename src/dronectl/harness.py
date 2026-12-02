"""Fault-injection harness: one fresh SITL per scenario, inject a companion
failure mid-offboard, observe until the vehicle disarms (or a cap), keep the
ULog, judge from it.

Topology:
  PX4 offboard link 127.0.0.1:14540 -> UdpRelay -> companion udpin :14541
  PX4 GCS link      127.0.0.1:14550 -> Observer (pymavlink, the ground station)
Hardened companions run under dronectl.supervisor.
"""

import asyncio
import contextlib
import json
import logging
import shutil
import sys
import time
from dataclasses import asdict
from pathlib import Path

from dronectl.observer import Observer
from dronectl.relay import UdpRelay
from dronectl.scenarios import SCENARIOS, Ctx, Scenario
from dronectl.sim import SimContainer
from dronectl.ulog import load as load_ulog
from dronectl.verdict import Verdict, judge

__all__ = ["SCENARIOS", "Scenario", "SetupError", "judge_run", "run_scenario"]

log = logging.getLogger(__name__)

FAULT_AFTER_OFFBOARD_S = 7.0  # mid second leg: vehicle is moving east at 2 m/s
HEARTBEAT_PERIOD_S = 1.0
SUPERVISOR_TIMEOUT_S = 0.25  # 5 missed 20 Hz decision-loop periods
PX4_OFFBOARD_SRC_PORT = 14580  # PX4 SITL sends the onboard link from here
GCS_SYSTEM_ID = 255  # the observer


class SetupError(RuntimeError):
    """The scenario never reached the fault point: an environment problem, not a result."""


def companion_cmd(sc: Scenario) -> list[str]:
    companion = [sys.executable, "-m", "dronectl.companion"]
    if not sc.hardened:
        return companion
    return [sys.executable, "-m", "dronectl.supervisor", "--timeout-s",
            str(SUPERVISOR_TIMEOUT_S), "--", *companion, "--hardened"]  # fmt: skip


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


async def _observe(sc: Scenario, observer: Observer, inject: asyncio.Task) -> None:
    """Watch until the vehicle disarms (after the injection finished) or the cap."""
    deadline = time.monotonic() + sc.max_observe_s
    while time.monotonic() < deadline:
        s = observer.latest
        if inject.done() and s is not None and not s.armed:
            await asyncio.sleep(1.0)  # let the ULog record the disarm
            return
        await asyncio.sleep(0.2)


async def run_scenario(sc: Scenario, out: Path) -> Verdict:
    out.mkdir(parents=True, exist_ok=True)
    sim = SimContainer(name=f"drone-sim-{sc.name}", log_dir=out / "px4log")
    relay = UdpRelay(px4_side_port=14540, app_side_port=14541,
                     px4_peer_port=PX4_OFFBOARD_SRC_PORT)  # fmt: skip
    observer = Observer()
    proc, ctx = None, None
    try:
        sim.start()
        await asyncio.to_thread(sim.wait_ready)
        await relay.start()
        observer.start()
        proc = await asyncio.create_subprocess_exec(
            *companion_cmd(sc), stdout=asyncio.subprocess.PIPE,
            stderr=(out / "companion.err").open("w"),
        )  # fmt: skip
        events: list[dict] = []
        reader = asyncio.create_task(_read_events(proc, events, out / "companion.jsonl"))
        try:
            await _wait_event(events, "offboard_started", timeout_s=150)
        except TimeoutError as e:
            raise SetupError(f"{sc.name}: {e}") from e

        ctx = Ctx(proc, relay, observer)
        if sc.inject is None:
            await asyncio.wait_for(proc.wait(), timeout=120)
            await asyncio.to_thread(observer.wait_for, lambda s: not s.armed, 30)
        else:
            await asyncio.sleep(FAULT_AFTER_OFFBOARD_S)
            log.info("%s: injecting fault", sc.name)
            inject = asyncio.create_task(sc.inject(ctx))
            await _observe(sc, observer, inject)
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
    extra = {"relay": relay.counters(), **(ctx.notes if ctx else {})}
    return judge_run(sc, out, observer.samples, ctx.fault_wall if ctx else None, extra)


def judge_run(sc: Scenario, out: Path, observed: list, fault_wall: float | None,
              extra: dict | None = None) -> Verdict:  # fmt: skip
    """Primary verdict from the ULog. The live observer must agree on the
    failsafe mode and its timing; if it is missing or disagrees, the run is
    inconclusive rather than trusted."""
    facts = load_ulog(out / "flight.ulg")
    events: dict[str, float] = {}
    for line in (out / "companion.jsonl").read_text().splitlines():
        e = json.loads(line)
        events.setdefault(e["event"], e["t"])
    fault_s = None
    if fault_wall is not None:
        anchor_wall = events.get("offboard_requested", events["offboard_started"])
        fault_s = facts.fault_time(anchor_wall, fault_wall)
    samples = facts.samples()
    home = (samples[0].x, samples[0].y)
    verdict = judge(sc.name, samples, fault_s, home=home, require_landed=sc.require_landed)

    cross = judge(sc.name, observed, fault_wall, home=home) if observed else None
    agree = cross is not None and (
        _same_mode(cross.first_mode_after, verdict.first_mode_after)
        and _same_timing(cross.detect_s, verdict.detect_s)
    )
    if not agree and verdict.outcome != "inconclusive":
        why = ("no observer samples" if cross is None else
               f"observer saw {cross.first_mode_after} after {cross.detect_s} s, "
               f"ULog {verdict.first_mode_after} after {verdict.detect_s} s")  # fmt: skip
        log.warning("%s: %s", sc.name, why)
        verdict = Verdict(**{**asdict(verdict), "outcome": "inconclusive",
                             "reasons": (*verdict.reasons, why)})  # fmt: skip

    mode_cmds = [c for c in facts.flight_commands if fault_s is not None and c["t"] > fault_s]
    overrides = [c for c in mode_cmds
                 if c["source_system"] != GCS_SYSTEM_ID and facts.armed_at(c["t"])]  # fmt: skip
    if overrides and not sc.companion_may_command and verdict.outcome != "inconclusive":
        why = (f"companion sent {len(overrides)} flight command(s) after the fault "
               "while armed, overriding whoever took over")  # fmt: skip
        verdict = Verdict(**{**asdict(verdict), "outcome": "unsafe",
                             "reasons": (*verdict.reasons, why)})  # fmt: skip
    record = asdict(verdict) | {
        "fault_wall": fault_wall,  # raw input, kept so the run can be re-judged
        "fault_ulog_s": fault_s,
        "observer": None if cross is None else asdict(cross),
        "observer_agrees": agree,
        "flight_commands_after_fault": mode_cmds,
        **(extra or {}),
    }
    (out / "verdict.json").write_text(json.dumps(record, indent=2))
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
