#!/usr/bin/env python3
"""Discovery walk (temporary): tap through screens and record every one."""
import os, re, subprocess, sys, time, html
PKG = os.environ["PKG"]
def adb(*a): return subprocess.run(["adb", *a], capture_output=True, text=True)
def dump(name):
    adb("shell", "uiautomator", "dump", "/sdcard/u.xml"); adb("pull", "/sdcard/u.xml", f"ci/shots/{name}.xml")
    adb("shell", "screencap", "-p", "/sdcard/u.png"); adb("pull", "/sdcard/u.png", f"ci/shots/{name}.png")
    x = open(f"ci/shots/{name}.xml").read()
    nodes = re.findall(r'<node [^>]*?text="([^"]*)"[^>]*?resource-id="([^"]*)"[^>]*?clickable="(\w+)"[^>]*?bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', x)
    return [(html.unescape(t), i, c, tuple(map(int, b))) for t, i, c, *b in nodes]
def tap_text(nodes, labels):
    for t, i, c, b in nodes:
        if t.strip().upper() in labels:
            adb("shell", "input", "tap", str((b[0]+b[2])//2), str((b[1]+b[3])//2)); return t
    return None
adb("shell", "appops", "set", PKG, "GET_USAGE_STATS", "allow")
adb("shell", "monkey", "-p", PKG, "-c", "android.intent.category.LAUNCHER", "1"); time.sleep(25)
for n in range(6):
    nodes = dump(f"walk-{n}")
    print(n, [(t[:40], i.split('/')[-1], c) for t, i, c, b in nodes if t or c == "true"][:30], flush=True)
    hit = tap_text(nodes, {"CONTINUE","NEXT","ALLOW","SKIP","GOT IT","OK","DONE","DENY","NOT NOW","DISMISS","CLOSE","FINISH"})
    print("tapped", hit, flush=True)
    if not hit: break
    time.sleep(40)


def show(tag, nodes):
    print(tag, [(t[:50], i.split('/')[-1], c) for t, i, c, b in nodes if t or c == "true"][:60], flush=True)
nodes = dump("s0-home")
t = [n for n in nodes if n[0] == "Settings"]
b = t[0][3]; adb("shell", "input", "tap", str((b[0]+b[2])//2), str((b[1]+b[3])//2)); time.sleep(8)
nodes = dump("s1-settings"); show("SETTINGS", nodes)
adb("shell", "input", "swipe", "540", "1800", "540", "700", "400"); time.sleep(2)
nodes = dump("s2-settings-scrolled"); show("SCROLLED", nodes)
