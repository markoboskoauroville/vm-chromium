#!/usr/bin/env python3
"""The resting menu-bar mark is drawn in the kit orange #e9853b (Marko, 26.12.2026).
Asks a built app (default: build, else /Applications; or give the .app path) for a pixel of the mark it really draws.
Opens no window, makes no status item, touches no network. A build without the flag is never started: it would start the app."""
import pathlib, subprocess, sys
NAME = "Remote Viewing (Mantra)"
built = pathlib.Path(__file__).resolve().parent.parent / "build" / (NAME + ".app")
app = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else built if built.exists() else pathlib.Path("/Applications") / (NAME + ".app")
exe = app / "Contents/MacOS/ChromiumVM"
if b"--print-bar-colour" not in exe.read_bytes():
    sys.exit(f"FAIL: {app} has no --print-bar-colour (built before v46); not started")
r = subprocess.run([str(exe), "--print-bar-colour"], capture_output=True, text=True, timeout=15)
got = r.stdout.strip() if r.returncode == 0 else f"exit {r.returncode}: {r.stderr.strip()}"
if got != "#e9853b":
    sys.exit(f"FAIL: resting menu-bar colour of {app} is {got!r}, wanted #e9853b")
print(f"PASS: resting menu-bar colour #e9853b ({app})")
