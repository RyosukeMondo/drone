"""External liveness supervisor for the companion.

A watchdog thread inside the companion shares its interpreter: a hang that
holds the GIL (a stuck C extension) or a blocked stdout write stops the
watchdog too. The supervisor is a separate process. The companion writes one
byte per decision-loop iteration into an inherited pipe; when the bytes stop
for longer than the timeout, the supervisor SIGKILLs the companion's process
group, which silences the setpoint stream so PX4's offboard-loss failsafe
takes over. Fail silent, let the autopilot own the safety decision.

  python -m dronectl.supervisor --timeout-s 0.25 -- python -m dronectl.companion ...

Protocol on the pipe: b"K" = progress (arms the watchdog on the first one),
b"S" = the loop ended on purpose (disarm). SIGTERM/SIGUSR1/SIGUSR2 are
forwarded to the companion so fault injection still reaches it.
"""

import argparse
import json
import os
import select
import signal
import subprocess
import sys
import time

from dronectl.watchdog import Watchdog

KICK_FD_ENV = "DRONECTL_KICK_FD"
FORWARDED = (signal.SIGTERM, signal.SIGUSR1, signal.SIGUSR2)


def event(name: str, **fields) -> None:
    print(json.dumps({"event": name, "t": time.time(), "by": "supervisor", **fields}), flush=True)


def supervise(cmd: list[str], timeout_s: float, poll_s: float = 0.01) -> int:
    read_fd, write_fd = os.pipe()
    child = subprocess.Popen(
        cmd, pass_fds=(write_fd,), env={**os.environ, KICK_FD_ENV: str(write_fd)},
        start_new_session=True,  # own process group: one kill takes all its threads
    )  # fmt: skip
    os.close(write_fd)
    for sig in FORWARDED:
        signal.signal(sig, lambda s, _f: child.send_signal(s))

    wd: Watchdog | None = None
    disarmed = False
    while True:
        ready, _, _ = select.select([read_fd], [], [], poll_s)
        if ready:
            data = os.read(read_fd, 4096)
            if not data:  # child closed the pipe: it exited
                break
            if b"S" in data:
                disarmed = True
            elif not disarmed:
                wd = wd or Watchdog(timeout_s)
                wd.kick()
        if wd is not None and not disarmed and wd.check():
            stale = wd.stale_for_s
            os.killpg(child.pid, signal.SIGKILL)  # act first, log second
            event("watchdog_trip", stale_s=round(stale, 3), child=child.pid)
            break
    return child.wait()


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--" not in argv:
        raise SystemExit("usage: supervisor [--timeout-s S] -- COMMAND ...")
    split = argv.index("--")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--timeout-s", type=float, default=0.25)
    args = p.parse_args(argv[:split])
    return supervise(argv[split + 1 :], args.timeout_s)


if __name__ == "__main__":
    sys.exit(main())
