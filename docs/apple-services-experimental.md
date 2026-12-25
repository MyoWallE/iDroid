# Apple services on iOS and iPadOS guests

This experiment changes which firmware jobs launchd can start on demand.
Only a successful sign-in in Settings and a separate test of each service can
establish that an Apple Account works in a particular guest.

## Boot behaviour

`GuestFiles` runs `fwprep job` before each boot. The APK must include
`libfwprep.so`. The Go tool rebuilds a v22 cache from `launchd.plist.orig`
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
