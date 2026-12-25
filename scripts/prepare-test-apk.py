#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Apply the test app identity to a disposable CI checkout before aapt and javac."""

import os
from pathlib import Path
import subprocess

if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("GITHUB_REF") != "refs/heads/apple-services-experimental":
    raise SystemExit("Use a disposable checkout on the experimental branch.")
subprocess.run(["git", "diff", "--exit-code", "HEAD", "--", "app"], check=True)

app = Path("app")
panel = app / "src/dev/idroid/panel"
manifest = app / "AndroidManifest.xml"
if 'package="dev.idroid.panel"' not in manifest.read_text():
    raise SystemExit("Unexpected source package")

for path in [manifest, app / "jni/display.c", *app.glob("src/**/*.java"), *app.glob("res/**/*.xml")]:
    old = path.read_text()
    text = old.replace("dev.idroid.panel", "dev.mwalle.orbitsmoke").replace(
        "dev/idroid/panel", "dev/mwalle/orbitsmoke").replace("Java_dev_idroid_panel_", "Java_dev_mwalle_orbitsmoke_")
    if path == manifest:
        text = text.replace('android:label="iDroid"', 'android:label="Orbit Smoke"')
    elif path.suffix == ".xml" and "values" in path.parent.name:
        text = text.replace("iDroid", "Orbit Smoke")
    if text != old:
        path.write_text(text)

# Do not offer builds of another Android package as updates.
updates = panel / "UpdateCheck.java"
updates.write_text(updates.read_text().replace('"tiann/iDroid"', '"MyoWallE/iDroid"'))
for kind in ("foreground", "monochrome"):
    (app / f"res/drawable/ic_launcher_{kind}.xml").write_text("""<?xml version="1.0" encoding="utf-8"?>
<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="108dp" android:height="108dp" android:viewportWidth="108" android:viewportHeight="108">
    <path android:fillColor="#00000000" android:strokeColor="#57DDDB" android:strokeWidth="5"
          android:pathData="M30,54a24,24 0,1 0,48 0a24,24 0,1 0,-48 0" />
    <path android:fillColor="#FFFFFF" android:pathData="M46,54a8,8 0,1 0,16 0a8,8 0,1 0,-16 0M65,37a6,6 0,1 0,12 0a6,6 0,1 0,-12 0" />
</vector>
""")
(panel / "BootAnimation.java").write_text("""// SPDX-License-Identifier: GPL-3.0-or-later
package dev.mwalle.orbitsmoke;

import android.graphics.Canvas;
import android.graphics.Paint;

final class BootAnimation {
    static final float INTRO = 1f, WIDTH = 232, TOP = -150, BOTTOM = 74;
    private final Paint brush = new Paint(Paint.ANTI_ALIAS_FLAG);

    void draw(Canvas c, float cx, float cy, float unit, float t) {
        c.save();
        c.translate(cx, cy - 38 * unit);
        c.scale(unit, unit);
        brush.setColor(0xff57dddb);
        brush.setStyle(Paint.Style.STROKE);
        brush.setStrokeWidth(10f);
        c.drawCircle(0, 0, 78, brush);
        brush.setColor(0xffffffff);
        brush.setStyle(Paint.Style.FILL);
        c.drawCircle(0, 0, 24, brush);
        c.rotate(t * 90);
        c.drawCircle(0, -78, 16, brush);
        c.restore();
    }
}
""")
