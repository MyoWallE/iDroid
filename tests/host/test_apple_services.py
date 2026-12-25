# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the host checker using synthetic launchd data only."""

import os
import pathlib
import plistlib
import subprocess
import sys
import tempfile
import unittest

CHECK = pathlib.Path(__file__).resolve().parents[2] / "scripts/check-apple-services.py"


class ServiceCheck(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        self.cache = self.root / "System/Library/xpc/launchd.plist"
        self.cache.parent.mkdir(parents=True)
        self.disabled = self.root / "private/var/db/com.apple.xpc.launchd/disabled.plist"
        self.disabled.parent.mkdir(parents=True)
        self.disabled.write_bytes(plistlib.dumps({}))
        self.items = {
            name: {"Label": "com.apple." + name, "MachServices": {name + ".example": True}}
            for name in ("akd", "appleaccountd", "appleidsetupd", "cdpd", "adid", "ctkd", "followupd")
        }
        self.write_cache()
        self.backup = self.cache.with_suffix(".plist.orig")
        self.backup.write_bytes(self.cache.read_bytes())

    def write_cache(self):
        self.cache.write_bytes(plistlib.dumps({"LaunchDaemons": self.items}, fmt=plistlib.FMT_BINARY))

    def check(self, expected):
        result = subprocess.run([sys.executable, str(CHECK), "--root", str(self.root), "--group", "account"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_healthy_and_read_only(self):
        files = (self.cache, self.backup, self.disabled)
        before = [p.read_bytes() for p in files]
        self.assertEqual(self.check(0).count("registered"), 7)
        self.assertEqual(before, [p.read_bytes() for p in files])

    def test_reasons_and_privacy(self):
        self.disabled.write_bytes(plistlib.dumps({"com.apple.akd": True, "unrelated-private-label": True}))
        del self.items["appleaccountd"]
        self.items["cdpd"]["MachServices"] = {}
        self.items["adid"]["MachServices"] = {"private-endpoint": True}
        self.items["ctkd"]["Disabled"] = True
        self.write_cache()
        output = self.check(1)
        self.assertEqual(output.count("disabled"), 2)
        for state in ("pruned", "no-mach-services", "changed-mach-services"):
            self.assertIn(state, output)
        self.assertNotIn("private", output)

    def test_missing_firmware_job(self):
        del self.items["akd"]
        self.write_cache()
        self.backup.write_bytes(self.cache.read_bytes())
        self.assertIn("absent-from-firmware", self.check(1))

    def test_adb_roots(self):
        adb = self.root / "adb"
        adb.write_text("""#!/bin/sh
set -eu
test "$1 $2 $3 $4" = "exec-out run-as $PACKAGE cat"
case "$5" in
    "$PREFIX"/*) cat "$DATA/${5#"$PREFIX"/}" ;;
    *) exit 1 ;;
esac
""")
        adb.chmod(0o700)
        for device, prefix, extra in (("phone", "files/root", []), ("pad", "files/pad/root", []),
                                      ("phone", "files/root", ["--package", "dev.mwalle.orbit"]),
                                      ("pad", "files/pad/root", ["--package", "dev.mwalle.orbit"]),
                                      ("phone", "files/root", ["--package", "dev.mwalle.orbitdns"]),
                                      ("phone", "files/root", ["--package", "dev.mwalle.orbitsmoke"])):
            env = dict(os.environ, PATH=str(self.root) + os.pathsep + os.environ["PATH"],
                       PREFIX=prefix, DATA=str(self.root), PACKAGE=extra[-1] if extra else "dev.idroid.panel")
            result = subprocess.run([sys.executable, str(CHECK), "--adb", device, "--group", "account", *extra],
                                    capture_output=True, text=True, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.count("registered"), 7)

    def test_bad_input(self):
        self.cache.write_bytes(b"private-invalid-data")
        self.assertNotIn("private-invalid-data", self.check(2))
        self.cache.unlink()
        self.check(2)


if __name__ == "__main__":
    unittest.main()
