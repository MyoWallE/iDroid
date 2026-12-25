# Apple services on iOS and iPadOS guests

This experiment changes which firmware jobs launchd can start on demand.
Only a successful sign-in in Settings and a separate test of each service can
establish that an Apple Account works in a particular guest.

## Boot behaviour

`GuestFiles` runs `fwprep job` before each boot. The APK must include
`libfwprep.so`. The Go tool upgrades a v22 cache to v23 using `launchd.plist.orig`
and removes stale account overrides in `disabled.plist`. Preserve the original
cache. If it was lost after pruning, prepare a fresh test root from firmware.

The old Android second writer and its separate completion stamp no longer
control the cache. This also stops the app from injecting a persistent
`org.idroid.sapd` job and restoring FairPlay jobs that can stall locationd.
The upgrade leaves existing helper data on disk untouched.

Apple Account, push, iCloud and Find My jobs retain their existing on-demand
policy. It now also covers messaging and calls, media, Game Center and family
services. A missing firmware job stays missing. watchOS keeps these account
jobs disabled. The macOS code path is unchanged. Cellular, backup, payments
and FairPlay stay outside the experiment.

## Host checks

Run from the repository root. See [building.md](building.md) for Go and Android
prerequisites. The Python tests use synthetic data and a simulated adb command.

```sh
python3 tests/host/test_apple_services.py -v
python3 tests/host/test_dns_start.py -v
python3 tests/host/test_dns_bridge.py -v
python3 tests/host/test_dns_store.py -v
tools/fwprep/with-apfs.sh test -run '^Test(JobRepruneOldRoot|JobMigratesAndroidAccountCache|WatchKeepsAccountServicesDisabled)$' .
tools/fwprep/with-apfs.sh test ./...
```

## Guest checks

1. Use an isolated test installation. Build the [APK](building.md) with Go
   available and confirm it contains `lib/arm64-v8a/libfwprep.so`. Boot twice.
   On a previously prepared root, preserve the original cache and test the
   upgrade too. Check that Settings opens and Date & Time responds.
2. After boot, run the read-only check below. Choose one source. The adb
   version needs a debuggable APK and a single selected device.

   ```sh
   python3 scripts/check-apple-services.py --adb phone --group account
   python3 scripts/check-apple-services.py --adb pad
   python3 scripts/check-apple-services.py --root work/local/root
   ```

   Exit 0 means every selected label has its original Mach services in the
   prepared cache and no effective disabled flag. Exit 1 lists differences.
   A missing firmware label may depend on the product or OS version. A pruned
   job exists in the original only. Exit 2 indicates a read or input error.
   The checker reads just two launchd caches and the disabled overrides.
   It cannot verify running processes, server acceptance or account state.
3. Confirm HTTPS works in Safari. Open the Apple Account page in Settings.
   For a controlled test, use only a dedicated test account in a trusted
   build. Record whether sign-in starts, the verification prompt appears,
   the account page loads and sign-in persists after a reboot. Stop on a
   security warning or a rejected device. Keep credentials and codes private.
4. Check iCloud sync with a disposable item, App Store browsing, Messages and
   FaceTime activation, and Game Center separately. Record each result with
   the build, guest version and any public error code. Keep raw logs, account
   identifiers and firmware files out of reports. No device identity,
   attestation, authentication or DRM behaviour is implemented by this change.

## Verification build

The verification branch builds a CPU-only test app named Orbit DNS. The test
package has separate storage from Orbit Lab. Leave the previous installation
intact and prepare firmware in the new app. To inspect it specifically, use

```sh
python3 scripts/check-apple-services.py --adb phone --package dev.mwalle.orbitdns --group account
```

The firmware check prepares the repository's iPhone image on a temporary ARM64
runner, checks two runs of `fwprep job` for changes, and reports registration.
It has no account input. Never provide credentials, verification codes or a
signed-in root to CI.

A completed account page in the guest should be corroborated independently
in [Apple's device list](https://support.apple.com/ko-kr/102649). Check the
list before testing to avoid mistaking a previous device for a new one.
A verification prompt, a network response or a local registration report
alone cannot establish that Apple accepted a sign-in. An account listing
also does not establish hardware attestation or access to every service.

### Checking DNS on Android

After the guest boots, wait at least 20 seconds and run Network Diagnostics
from the Android panel on the same network used for the previous test.
Record the en0 IPv4, DNS and HTTPS results. Repeat once after another
10 seconds if DNS fails. No account input is needed. The DNS probe uses
libc getaddrinfo for example.com. HTTPS uses URLSession, which can resolve
using a separate DNS-SD path. Neither check connects to an Apple sign-in
endpoint.

The guest retries a failed UDP listener every 10 seconds while keeping
the DNS-SD listener alive. The kernel consumes alias data in Android's
resolver replies and provides Network.framework with the en0 resolver
configuration via NECP. This describes the configured resolver, not
whether it has answered a query. The diagnostic checks are unchanged.

The [ARM64 host run](https://github.com/MyoWallE/iDroid/actions/runs/51742791197/job/159957802817)
passed the route and DNS agent tests, including route loss, unknown agent
IDs and undersized buffers. The startup test simulates a busy port. The
stream parser test uses local socket pairs. These do not exercise an
Android handset or an Apple Account.

The [Orbit DNS test build](https://github.com/MyoWallE/iDroid/actions/runs/51742791191)
uses commit `95dc22d66f92c95eb8e7e26d56dc06161759388b` on
`ci/apple-services-verification`. The APK is debug-signed with an ephemeral
key. Signature schemes v2 and v3 passed verification. Choose CPU rendering.

- File `OrbitDNS.apk` (9,675,820 bytes)
- SHA-256 `02cd9d01ab5922bb66bf408d1bef869d2946b379f7f4009531ddf47dcb72392c`

### Stale resolver regression

The [boot test](https://github.com/MyoWallE/iDroid/tree/cdb973b71a8e2838a865cb18fce0f1eb16c68a48)
uses a disposable iPhone guest on ARM64 Linux. It tests the panel before
the fault, then removes the server addresses from the guest's own DNS
service without changing the IPv4 lease. The daemon now checks that this
service still names its loopback resolver at each 10-second recheck.

| Boot test | Panel before fault | libc before and twice after | Restored within 20 s |
| --- | --- | --- | --- |
| [Before](https://github.com/MyoWallE/iDroid/actions/runs/51747344403) | +++ | pass, error 8, error 8 | No |
| [After](https://github.com/MyoWallE/iDroid/actions/runs/51747422237) | +++ | pass, pass, pass | Yes |

Direct resolution and UDP returned two A records at each sample in both
runs. This reproduces one cause of DNS failure in a controlled guest.
It does not establish whether a particular Android phone lost this setting
or whether Apple Account sign-in will succeed. The fault injection is
confined to the disposable test guest and never shipped in the app.

### Earlier CPU test record

The [Orbit Lab build](https://github.com/MyoWallE/iDroid/actions/runs/51706579883)
used commit `ef8a065aba069259cc4d0f58d5cd7ca50264c8ad` on
`ci/apple-services-verification`. The APK is debug-signed for isolated testing.
It includes DNS, installer, location, camera and audio helpers. Choose CPU
rendering during setup. The separate Orbit Smoke build omits those helpers.

- File `OrbitLab.apk` (9,675,820 bytes)
- SHA-256 `a42a7b8800d63b562cc6d9c1cb11f3c5dcee73442025a7d4a038edca29239f6b`
- APK Signature Scheme v2 and v3 verification passed. The signing key is
  ephemeral. A later build can have a different signing key.

The [guest check](https://github.com/MyoWallE/iDroid/actions/runs/51707385066)
used commit `949517a315d0f001623bf12678b8e026850a5486` and the same
`kernel/proc.cpp` and `tools/fwprep/launchd.go` as the APK build.
On an ARM64 Linux runner the prepared iPhone image retained all 33 checked
registrations. Two preparation passes produced matching launchd state.
During a fresh boot without Android or bundled guest helpers, the same
SpringBoard PID was present for 20 consecutive samples. The checker also
observed akd, appleaccountd, adid, apsd, identityservicesd and cloudd.
It did not observe trustd, amsaccountsd or appstored during that window.
On-demand jobs may be idle until a client requests them.

The earlier session-only check missed descendants that moved into other
sessions. The current check walks parent links and reports counts for a fixed
list of processes. A stable process does not establish UI responsiveness.
Android hardware, Apple Account authentication, device trust and service
access all remain unverified. Do not use a primary account in this debug build.
