#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Observe a fresh CI guest through its process tree and ikernel startup events."""

import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time

NAMES = ("SpringBoard", "backboardd", "runningboardd", "securityd", "trustd",
         "akd", "appleaccountd", "adid", "apsd", "identityservicesd",
         "cloudd", "amsaccountsd", "appstored")


def sample(parent):
    # launchd children can use POSIX_SPAWN_SETSID. Walk parent links across
    # sessions. Read only process names and numbers, never command lines.
    observed = {name: set() for name in NAMES}
    children, todo = set(), {parent}
    while todo:
        data = subprocess.run(["ps", "--ppid", ",".join(map(str, todo)), "-o", "pid=,stat=,comm="],
                              text=True, capture_output=True, timeout=5)
        if data.returncode not in (0, 1):
            raise RuntimeError("ps failed")
        todo = set()
        for line in data.stdout.splitlines():
            fields = line.split(maxsplit=2)
            if len(fields) != 3 or fields[1].startswith("Z"):
                continue
            pid = int(fields[0])
            if pid in children:
                continue
            children.add(pid)
            todo.add(pid)
            for name in NAMES:
                if fields[2] == name[:15]:
                    observed[name].add(pid)
    return children, observed


def collect(log, starts, exits):
    # Only account for the predefined kernel events. Never expose raw output.
    for line in log:
        match = re.search(rb"ikernel: start pid (\d+) (\w+)", line)
        if match:
            name = match[2].decode("ascii")
            if name in starts:
                starts[name].add(int(match[1]))
        match = re.search(rb"ikernel: pid (\d+) \((\w+)\) exits,", line)
        if match:
            name = match[2].decode("ascii")
            if name in exits:
                exits[name].add(int(match[1]))


def observe(kernel, root, work, log_path):
    with log_path.open("xb") as out:
        proc = subprocess.Popen([str(kernel), "--root", str(root), "--panel-port", "0", "/sbin/launchd"],
                                cwd=work, start_new_session=True, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=out)
    observed, starts, exits = ({name: set() for name in NAMES} for _ in range(3))
    stable, peak, consecutive = set(), 0, 0
    try:
        with log_path.open("rb") as log:
            for _ in range(120):
                time.sleep(1)
                if proc.poll() is not None:
                    break
                children, current = sample(proc.pid)
                peak = max(peak, len(children))
                collect(log, starts, exits)
                for name in NAMES:
                    observed[name].update(current[name])
                spring = current["SpringBoard"]
                stable &= spring
                if not stable:
                    stable, consecutive = spring.copy(), 0
                if stable:
                    consecutive += 1
                if consecutive >= 20:
                    break
            collect(log, starts, exits)
        print(f"Peak live guest descendants: {peak}")
        for name in NAMES:
            print(f"{name}: sampled={len(observed[name])} traced-starts={len(starts[name])} "
                  f"traced-exits={len(exits[name])}")
        print(f"Consecutive live SpringBoard samples with same pid: {consecutive}")
        if proc.poll() is not None or consecutive < 20:
            raise SystemExit("No stable SpringBoard observed")
    finally:
        # The test runs on a disposable runner. Stop only the guest's own group.
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()


def main():
    work = Path(os.environ["GUEST_DIR"]).resolve(strict=True)
    root = Path(sys.argv[1]).resolve(strict=True)
    if root != work / "root" or os.environ.get("GITHUB_ACTIONS") != "true":
        raise SystemExit("Use a disposable CI guest.")
    kernel = Path("build/android/ikernel").resolve(strict=True)
    with tempfile.TemporaryDirectory(dir=work) as logs:
        observe(kernel, root, work, Path(logs) / "boot.log")


if __name__ == "__main__":
    main()
