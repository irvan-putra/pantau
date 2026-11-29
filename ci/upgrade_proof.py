#!/usr/bin/env python3
"""seed / check steps of the upgrade-survival proof (placeholder: discovery dump)."""
import os, subprocess, sys, time
PKG = os.environ["PKG"]

def adb(*a):
    return subprocess.run(["adb", *a], capture_output=True, text=True)

def shot(name):
    adb("shell", "screencap", "-p", f"/sdcard/{name}.png")
    adb("pull", f"/sdcard/{name}.png", f"ci/shots/{name}.png")
    adb("shell", "uiautomator", "dump", f"/sdcard/{name}.xml")
    adb("pull", f"/sdcard/{name}.xml", f"ci/shots/{name}.xml")

def main():
    step = sys.argv[1]
    adb("shell", "monkey", "-p", PKG, "-c", "android.intent.category.LAUNCHER", "1")
    time.sleep(25)
    shot(f"{step}-1")
    print(adb("logcat", "-d", "-t", "60").stdout[-3000:])

main()
