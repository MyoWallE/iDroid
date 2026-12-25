# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise a fresh boot in disposable CI with the real iOS libc and DNS daemon."""
import os
from pathlib import Path
import plistlib
import re
import signal
import socket
import subprocess
import time

work = Path(os.environ["GUEST_DIR"]).resolve()
root = work / "root"
if os.getenv("GITHUB_ACTIONS") != "true" or not (root / "sbin/launchd").is_file():
    raise SystemExit("Expected fresh CI guest")
cache = root / "System/Library/xpc/launchd.plist"
doc = plistlib.loads(cache.read_bytes())
jobs = doc["LaunchDaemons"]
for job in jobs.values():
    if job.get("Label") in ("dev.idroid.dns", "com.apple.configd", "com.apple.mDNSResponder.reloaded",
                            "com.apple.mDNSResponder"):
        print(job["Label"], "run", bool(job.get("RunAtLoad")), "keep", bool(job.get("KeepAlive")))
jobs["/System/Library/LaunchDaemons/dev.idroid.dns-path.plist"] = {
    "Label": "dev.idroid.dns-path", "UserName": "mobile", "RunAtLoad": True,
    "ProgramArguments": ["/usr/local/bin/dns-path"],
    "StandardOutPath": "/private/var/tmp/dns-path.log"}
cache.write_bytes(plistlib.dumps(doc,fmt=plistlib.FMT_BINARY))
# Exercise the cellular path where Android gives the interface a /32.
with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as route:
    route.connect(("192.0.2.1",53))
    local = socket.inet_aton(route.getsockname()[0])
(work/"network-v4").write_bytes(local + bytes([255]*4+[0]*7+[1]))
log = root / "private/var/tmp/dns-path.log"
kernel = Path("build/android/ikernel").resolve()
with (work/"boot.log").open("wb") as output:
    proc = subprocess.Popen([str(kernel),"--root",str(root),"--panel-port","0","/sbin/launchd"],
                            cwd=work,stdout=output,stderr=output, start_new_session=True)
seen=set()
samples=[]
try:
    for step in range(150):
        time.sleep(1)
        if proc.poll() is not None:
            break
        names=subprocess.check_output(["ps","-eo","comm="],text=True).splitlines()
        seen.update(set(names)&{"idroid-dns","configd","mDNSResponder","dns-path","SpringBoard"})
        if log.is_file():
            samples=re.findall(r"DNS sample=(\d+) en0=(\d+) libc=(\d+) err=(-?\d+) direct=(-?\d+) udp=(-?\d+)\n",
                               log.read_text(errors="replace"))
            if len(samples)>=3:
                break
finally:
    try:
        os.killpg(proc.pid,signal.SIGKILL)
    except ProcessLookupError:
        pass
    proc.wait()
print("Observed:",sorted(seen))
for sample in samples:
    print("sample=%s en0=%s libc=%s err=%s direct=%s udp=%s" % sample)
if len(samples)!=3 or not all(up=="1" and libc=="1" and int(direct)>0 and int(udp)>0
                              for _,up,libc,_,direct,udp in samples):
    raise SystemExit("Guest DNS regression (three positive A lookups required)")
