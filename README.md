# drone

What does PX4 do when the companion computer fails, and what should the
companion do about it? This repo answers that with a reproducible
fault-injection matrix: a MAVSDK offboard companion app, PX4 v1.17.0 SITL
with Gazebo Harmonic in a container, a harness that breaks the companion in
ten ways mid-flight, and a judge that reads the verdict back out of PX4's
own ULog.

<!-- RESULTS:START -->
Three runs of the full matrix (fresh SITL per scenario), PX4 v1.17.0:

| scenario | expected | as expected | leaves offboard | drift |
|---|---|---|---|---|
| `nominal` | safe | 3 of 3 | – | – |
| `clean_exit` | safe | 3 of 3 | 0.02–0.05 s | 2.1–2.2 m |
| `process_kill` | safe | 3 of 3 | 0.99–1.08 s | 3.7–4.1 m |
| `link_cut` | unsafe | 3 of 3 | 0.97–1.03 s | 3.7–3.8 m |
| `link_cut_hardened` | safe | 3 of 3 | 0.98–1.00 s | 3.7–3.8 m |
| `power_loss` | safe | 3 of 3 | 0.99–1.00 s | 3.8 m |
| `pilot_takeover` | safe | 3 of 3 | 0.02–0.03 s | 2.1 m |
| `pilot_takeover_hardened` | safe | 3 of 3 | 0.02–0.03 s | 2.1–2.2 m |
| `frozen` | unsafe | 3 of 3 | – | 50.3–50.5 m |
| `frozen_hardened` | safe | 3 of 3 | 1.23–1.34 s | 4.2–4.5 m |

`frozen` is still flying at 2 m/s when the 25 s observation ends; its drift is a lower bound.
<!-- RESULTS:END -->

## Quick start

```sh
make sim-image        # PX4 v1.17.0 SITL + Gazebo Harmonic, headless (~10 min, once)
make gate             # lint + unit tests, no simulator
make faults           # 10 scenarios against fresh SITL containers (~20 min)
make report           # results page, replay video and posts, numbers from the ULogs
uv run python -m dronectl.rejudge runs/latest   # re-apply the judge to stored runs
```

Requirements: Linux, Docker, [uv](https://docs.astral.sh/uv/). No GPU: the
simulator runs headless on CPU, so the same matrix runs in CI
(`.github/workflows/ci.yml`, weekly and on demand).

## How it works

```
 harness (the judge)                companion app                 PX4 SITL + gz (docker)
 ├─ fault injector ─── signals ───▶ decision loop ─┐             │
 ├─ UDP relay ◀── :14541 ────────── MAVSDK v4 ◀────┘ 20 Hz sp     │
 │      └──────── :14540 offboard ──────────────────────────────▶│
 └─ observer (pymavlink) ◀── :14550 GCS ◀────────────────────────│
                                                       ULog ──▶ verdict, page, video
```

| scenario | what breaks |
|---|---|
| `nominal` | nothing: fly the square and land |
| `clean_exit` | companion stops offboard, commands Hold, exits |
| `process_kill` | companion SIGKILLed mid-flight |
| `link_cut` | MAVLink link severed for 10 s, then restored |
| `link_cut_hardened` | same cut; companion yields when it loses PX4 |
| `power_loss` | companion and link die together |
| `pilot_takeover` | the ground station commands Land mid-offboard |
| `pilot_takeover_hardened` | same takeover; companion yields without commanding anything |
| `frozen` | decision loop hangs; MAVSDK keeps streaming the last setpoint |
| `frozen_hardened` | a hang that holds the GIL; an external supervisor turns it into silence |

Each scenario declares the outcome a correct system produces. `link_cut` and
`frozen` are expected to be **unsafe**: they document what the naive
companion does, and their hardened twins are expected to be safe.

**The judge.** Each scenario's verdict is computed from the ULog: the exact
`vehicle_status` transition out of OFFBOARD, `failsafe_flags`, and
`vehicle_local_position`. A separate pymavlink observer on the GCS link
shares no code with the companion and must agree on the failsafe mode.

- *detect* is the time from the fault to PX4 leaving OFFBOARD.
- *drift* is the largest distance from the straight segment between the
  position at the fault and home. Holding scores about 0, and so does a
  return-to-launch. A fly-away grows without bound.
- **safe** means: detect ≤ 3 s, into Hold/Return/Land (not e.g.
  termination); no return to OFFBOARD while armed; drift ≤ 5 m; no ground
  contact outside a landing mode; and landed and disarmed at the end where
  the scenario requires it. Runs are observed until disarm (cap 90 s).
- **inconclusive** means the data cannot support a call: not in OFFBOARD at
  the fault, under 10 s observed, missing positions, a logger dropout over
  0.5 s, or the observer disagreeing with the ULog on mode or timing.
- The companion must send no flight command (mode change, land, RTL, …)
  after the fault unless the scenario allows it; the ULog's
  `vehicle_command` is checked.
- A verdict that flips when the fault instant moves ±50 ms is *marginal*.

**The two hardening measures** (`companion.py --hardened`):

1. *Fail silent.* `dronectl.supervisor` runs the companion as a child
   process and expects a byte on a pipe from every decision-loop iteration.
   After 0.25 s without one it SIGKILLs the companion's process group. A
   frozen companion whose MAVSDK thread still streams a stale setpoint is
   invisible to PX4; a silent one triggers PX4's offboard-loss failsafe.
   The supervisor is a separate process because a watchdog thread inside
   the companion stops too when the hang holds Python's GIL.
2. *Yield on takeover.* If PX4 leaves OFFBOARD, or autopilot telemetry is
   stale for 0.5 s (a severed link hides the mode change), the companion goes
   silent and exits. It does not call `offboard.stop()`, which requests Hold
   and would override a pilot's Land. Otherwise PX4 re-enters OFFBOARD when
   the link comes back, and the companion resumes a plan whose clock kept
   running.

## Layout

```
sim/                 PX4 v1.17.0 + Gazebo Harmonic image (deps from PX4's own setup script)
src/dronectl/
  companion.py       the onboard app (MAVSDK v4 native binding)
  mission.py         velocity setpoint plan, pure
  supervisor.py      external process watchdog for the companion
  watchdog.py        liveness watchdog, pure
  relay.py           UDP relay that can sever the link
  observer.py        independent pymavlink observer
  sim.py             one SITL container per scenario
  scenarios.py       the fault matrix: injectors and expected outcomes
  harness.py         runs a scenario, ULog-based judging
  rejudge.py         re-apply the judge to stored runs
  verdict.py         the safety criterion, pure
  ulog.py            ULog extraction (pyulog)
  report.py video.py results page and synchronized replay
content/ja/          article and SNS drafts; {scenario.field} filled from the run
tests/               unit tests for the pure parts (`make gate`)
```

## Limits

- SITL, not hardware. Serial-link timing, a real power brown-out and RTOS
  load are not modelled; HITL on a Pixhawk-class board is the next step.
- `power_loss` and `process_kill` look identical to PX4 here, because MAVSDK
  v4 runs in-process. With a separate `mavsdk_server` (the gRPC wrapper), a
  killed Python process can leave the server streaming. That case is not
  covered.
- The fault instant is mapped from wall-clock time into ULog time through
  the companion's offboard command, which PX4 logs on receipt; verdicts are
  re-checked with the fault moved ±50 ms.
- One plan, one speed (2 m/s), one fault instant. Drift scales roughly as
  speed × (detection time) plus braking.
- The supervisor runs on the same computer. A hung kernel or a dead board
  needs a hardware watchdog.
- PX4 failsafe parameters are SITL defaults and are listed on the results page.
