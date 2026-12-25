# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise a fresh boot in disposable CI with the real iOS libc and DNS daemon."""
import os
import json
from pathlib import Path
import plistlib
import re
import signal
import socket
import struct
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
# Match a mobile IPv4 lease with a host prefix and an actual default gateway.
with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as route:
    route.connect(("192.0.2.1",53))
    local = socket.inet_aton(route.getsockname()[0])
entry = json.loads(subprocess.check_output(["ip","-j","route","get","192.0.2.1"]))[0]
gateway = socket.inet_aton(entry["gateway"])
(work/"network-v4").write_bytes(local + bytes([255]*4) + gateway + struct.pack("!I",1))
fifo = work / "quick-actions.fifo"
os.mkfifo(fifo,0o600)
report = work / "network-check.report"
report.touch(mode=0o600)
sent = False
log = root / "private/var/tmp/dns-path.log"
kernel = Path("build/android/ikernel").resolve()
with (work/"boot.log").open("wb") as output:
    proc = subprocess.Popen([str(kernel),"--root",str(root),"--panel-port","0","/sbin/launchd"],
                            cwd=work,stdout=output,stderr=output, start_new_session=True)
seen=set()
samples=[]
repair = None
try:
    for step in range(150):
        time.sleep(1)
        if proc.poll() is not None:
            break
        names=subprocess.check_output(["ps","-eo","comm="],text=True).splitlines()
        seen.update(set(names)&{"idroid-dns","configd","mDNSResponder","dns-path","SpringBoard","idroid-installd"})
        if step >= 19 and not sent:
            try:
                fd=os.open(fifo,os.O_NONBLOCK|os.O_WRONLY)
            except OSError:
                pass
            else:
                try:
                    sent=os.write(fd,b"D")==1
                finally:
                    os.close(fd)
        if log.is_file():
            repair = re.search(r"repair=(-?\d+)", log.read_text(errors="replace"))
            samples=re.findall(r"DNS sample=(\d+) en0=(\d+) libc=(\d+) err=(-?\d+) direct=(-?\d+) udp=(-?\d+)\n",
                               log.read_text(errors="replace"))
            if len(samples)>=3 and (report.stat().st_size >= 3 or step>=85):
                break
finally:
    try:
        os.killpg(proc.pid,signal.SIGKILL)
    except ProcessLookupError:
        pass
    proc.wait()
print("Observed:",sorted(seen))
codes=report.read_bytes()[:3]
print("Panel en0 / DNS / HTTPS:", codes if re.fullmatch(rb"[+DTHBS?-]{0,3}",codes) else "invalid")
for sample in samples:
    print("sample=%s en0=%s libc=%s err=%s direct=%s udp=%s" % sample)
print("DNS service repaired:", repair[1] if repair else "missing")
if not repair or repair[1] != "1" or codes[:2] != b"++" or len(samples)!=3 or not all(up=="1" and libc=="1" and int(direct)>0 and int(udp)>0
                              for _,up,libc,_,direct,udp in samples):
    raise SystemExit("Guest DNS regression (three positive A lookups required)")
