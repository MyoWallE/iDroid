#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Inspect launchd registration offline. No Apple Account or network access."""

import argparse
from pathlib import Path
import plistlib
import subprocess
import sys

CACHE = "System/Library/xpc/launchd.plist"
DISABLED = "private/var/db/com.apple.xpc.launchd/disabled.plist"
GROUPS = {
    "account": "akd appleaccountd appleidsetupd cdpd adid ctkd followupd",
    "push": "apsd identityservicesd",
    "icloud": "cloudd syncdefaultsd",
    "find-my": "findmy.findmylocated icloud.findmydeviced icloud.searchpartyd",
    "messages": "imagent transparencyd StatusKitAgent sociallayerd cmfsyncagent telephonyutilities.callservicesd",
    "store": "appstored amsaccountsd itunesstored jetpackassetd ind devicecheckd amsengagementd",
    "media": "watchlistd videosubscriptionsd",
    "games": "gamed gamepolicyd",
    "family": "familycircled askpermissiond",
}


def read_dict(args, path):
    if args.adb:
        root = "files/pad/root" if args.adb == "pad" else "files/root"
        data = subprocess.run(
            ["adb", "exec-out", "run-as", args.package, "cat", root + "/" + path],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=30,
        ).stdout
    else:
        data = (args.root / path).read_bytes()
    try:
        result = plistlib.loads(data)
    except Exception as exc:
        raise ValueError("invalid plist") from exc
    if not isinstance(result, dict):
        raise ValueError("expected a dictionary")
    return result


def jobs(doc):
    items = doc.get("LaunchDaemons")
    if not isinstance(items, dict):
        raise ValueError("missing LaunchDaemons")
    return {job["Label"]: job for job in items.values()
            if isinstance(job, dict) and isinstance(job.get("Label"), str)}


def status(label, original, current, disabled):
    if label not in original:
        return "absent-from-firmware"
    if label not in current:
        return "pruned"
    job = current[label]
    if disabled.get(label, job.get("Disabled", False)):
        return "disabled"
    services = job.get("MachServices")
    if not isinstance(services, dict) or not services:
        return "no-mach-services"
    if services != original[label].get("MachServices"):
        return "changed-mach-services"
    return "registered"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--root", type=Path, help="prepared iOS or iPadOS root")
    source.add_argument("--adb", choices=("phone", "pad"), help="installed debug APK")
    parser.add_argument("--group", choices=GROUPS, help="limit the report to one group")
    parser.add_argument("--package", choices=("dev.idroid.panel", "dev.mwalle.orbit", "dev.mwalle.orbitdns", "dev.mwalle.orbitsmoke"),
                        help="select the installed adb app explicitly (default dev.idroid.panel)")
    args = parser.parse_args()
    if args.package and not args.adb:
        parser.error("--package requires --adb")
    args.package = args.package or "dev.idroid.panel"
    try:
        original = jobs(read_dict(args, CACHE + ".orig"))
        current = jobs(read_dict(args, CACHE))
        disabled = read_dict(args, DISABLED)
    except (OSError, subprocess.SubprocessError, ValueError):
        print("Cannot read the launchd cache, its backup or disabled.plist. "
              "Check the root or adb connection and run fwprep job first.", file=sys.stderr)
        return 2
    failed = False
    for group, names in GROUPS.items():
        if args.group and group != args.group:
            continue
        for name in names.split():
            label = "com.apple." + name
            state = status(label, original, current, disabled)
            print(f"{group:10} {state:22} {label}")
            if state != "registered":
                failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
