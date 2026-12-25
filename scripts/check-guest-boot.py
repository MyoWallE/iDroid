#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Observe processes of a fresh test guest on ARM64 Linux. No credentials."""

import os
from pathlib import Path
import signal
import subprocess
import sys
import time

# proc.cpp gives each guest process the executable name, truncated to 15 bytes.
NAMES = ("SpringBoard", "backboardd", "securityd", "trustd", "akd", "appleaccountd",
         "adid", "apsd", "identityservicesd", "cloudd", "amsaccountsd", "appstored")


def sample(session):
    data = subprocess.run(["ps", "--sid", str(session), "-o", "pid=,comm="],
                          text=True, capture_output=True, check=False)
    seen = {name: set() for name in NAMES}
    for line in data.stdout.splitlines():
        fields = line.split(maxsplit=1)
        if len(fields) == 2:
            for name in NAMES:
                if fields[1] == name[:15]:
                    seen[name].add(int(fields[0]))
    return seen


def main():
    work = Path(os.environ["GUEST_DIR"]).resolve(strict=True)
    root = Path(sys.argv[1]).resolve(strict=True)
    if root != work / "root" or os.environ.get("GITHUB_ACTIONS") != "true":
        raise SystemExit("Use a disposable CI guest.")
    kernel = Path("build/android/ikernel").resolve(strict=True)
    proc = subprocess.Popen([str(kernel), "--root", str(root), "--panel-port", "0", "/sbin/launchd"],
                            cwd=work, start_new_session=True, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    observed = {name: set() for name in NAMES}
    stable = set()
    consecutive = 0
    try:
        for _ in range(90):
            time.sleep(1)
            if proc.poll() is not None:
                break
            current = sample(proc.pid)
            for name in NAMES:
                observed[name].update(current[name])
            spring = current["SpringBoard"]
            stable = stable & spring
            if not stable:
                stable, consecutive = spring, 0
            if stable:
                consecutive += 1
            if consecutive >= 20:
                break
        for name, pids in observed.items():
            print(f"{name}: {len(pids)} distinct processes observed")
        print(f"Consecutive SpringBoard samples with same pid: {consecutive}")
        if proc.poll() is not None or consecutive < 20:
            raise SystemExit("No stable SpringBoard observed")
    finally:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()


if __name__ == "__main__":
    main()
