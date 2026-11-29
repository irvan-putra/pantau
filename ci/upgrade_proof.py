#!/usr/bin/env python3
"""Pantau upgrade proof, steps `seed` (old APK) and `check` (new APK, installed over it).

Seed: finish onboarding, grant usage access (appops), open Settings in the dashboard, set
"Start of week" to Sunday, force-stop, relaunch and confirm it stuck.
Check: relaunch the upgraded app. Onboarding must NOT come back, the dashboard server must be
up, and the setting must still read Sunday.
Everything runs through the release APK's UI and adb; no debug hooks. Emulator only.
"""
import html, os, re, subprocess, sys, time

PKG = os.environ["PKG"]
VALUE = "Sunday"
FIELD = "timeline-group-granularity"


def adb(*a):
    return subprocess.run(["adb", *a], capture_output=True, text=True, errors="replace")


def dump(name):
    adb("shell", "uiautomator", "dump", "/sdcard/u.xml")
    adb("pull", "/sdcard/u.xml", f"ci/shots/{name}.xml")
    adb("shell", "screencap", "-p", "/sdcard/u.png")
    adb("pull", "/sdcard/u.png", f"ci/shots/{name}.png")
    x = open(f"ci/shots/{name}.xml").read()
    out = []
    for m in re.finditer(r"<node [^>]*>", x):
        s = m.group(0)
        g = lambda k: html.unescape((re.search(k + r'="([^"]*)"', s) or [0, ""])[1])
        b = list(map(int, re.findall(r"\d+", g("bounds"))))
        if len(b) == 4:
            out.append({"text": g("text"), "id": g("resource-id").split("/")[-1], "b": b})
    return out


def tap(n):
    b = n["b"]
    adb("shell", "input", "tap", str((b[0] + b[2]) // 2), str((b[1] + b[3]) // 2))


def find(nodes, text=None, rid=None):
    for n in nodes:
        if (text is not None and n["text"].strip().lower() == text.lower()) or (rid and n["id"] == rid):
            return n


def wait_for(name, pred, tries=12, pause=5):
    nodes = []
    for _ in range(tries):
        nodes = dump(name)
        if find(nodes, text="Close app") and find(nodes, text="Wait"):  # emulator "not responding" box
            tap(find(nodes, text="Wait"))
            time.sleep(5)
            launch()
            continue
        r = pred(nodes)
        if r:
            return nodes, r
        time.sleep(pause)
    print(f"FAIL: timed out waiting for {name}")
    sys.exit(1)


def launch():
    adb("shell", "monkey", "-p", PKG, "-c", "android.intent.category.LAUNCHER", "1")


def onboarding_shown(nodes):
    return find(nodes, text="Welcome to pantau!")


def open_settings(tag):
    launch()
    nodes, link = wait_for(f"{tag}-home", lambda ns: find(ns, text="Settings") or find(ns, rid="__none__"), tries=14)
    tap(link)
    return wait_for(f"{tag}-settings", lambda ns: field_value(ns))


def field_value(nodes):
    """Current text of the Start of week select (an HTML select: Monday by default)."""
    for n in nodes:
        if n["id"].startswith("__BVID__") and n["text"] in ("Sunday", "Monday", "Saturday"):
            return n["text"]
    return None


def seed():
    time.sleep(20)  # let the emulator settle after boot
    adb("shell", "appops", "set", PKG, "GET_USAGE_STATS", "allow")
    launch()
    nodes, _ = wait_for("seed-first-launch", lambda ns: onboarding_shown(ns), tries=24)
    tap(find(nodes, text="CONTINUE"))
    nodes, _ = wait_for("seed-permissions", lambda ns: find(ns, text="FINISH"))
    tap(find(nodes, text="FINISH"))
    time.sleep(8)
    for _ in range(3):  # optional system dialog (notifications) if it appears
        nodes = dump("seed-after-finish")
        a = find(nodes, text="Allow")
        if a:
            tap(a)
            time.sleep(5)
        else:
            break
    nodes, _ = open_settings("seed")
    if field_value(nodes) == VALUE:
        print("FAIL: field already had the seed value before seeding")
        sys.exit(1)
    tap(find(nodes, text="Monday"))
    time.sleep(2)
    nodes = dump("seed-select-open")
    opt = find(nodes, text="Sunday")
    if not opt:
        print("FAIL: Sunday option not shown")
        sys.exit(1)
    tap(opt)
    time.sleep(5)
    # The datastore batches settings writes and commits on the next request after 15 s.
    # Wait that out, then load another dashboard view so the commit really happens before the stop.
    time.sleep(20)
    nodes = dump("seed-typed")
    burger = [n for n in nodes if n["id"] == "" and n["b"][2] > 900 and n["b"][3] < 300 and n["b"][1] > 100]
    if burger:
        tap(burger[0])
        time.sleep(2)
    nodes = dump("seed-menu")
    print("MENU", [n["text"] for n in nodes if n["text"]][:20], flush=True)
    for label in ("Activity", "Buckets", "Timeline", "Raw Data"):
        n = find(nodes, text=label)
        if n:
            tap(n)
            break
    time.sleep(10)
    dump("seed-view")
    adb("shell", "input", "keyevent", "KEYCODE_HOME")  # background the app so the WebView flushes its storage
    time.sleep(10)
    adb("shell", "am", "force-stop", PKG)
    time.sleep(3)
    nodes, _ = open_settings("seed-verify")
    got = field_value(nodes)
    print("seeded value reads", got)
    log2 = adb("logcat", "-d").stdout.splitlines()
    print("DIAG2", [l[-160:] for l in log2 if "settings/startOfWeek" in l or "Sunday" in l][-12:], flush=True)
    if got != VALUE:
        print("FAIL: the seeded value did not persist even before the upgrade")
        sys.exit(1)
    adb("shell", "am", "force-stop", PKG)


def check():
    time.sleep(2)
    launch()
    time.sleep(15)
    nodes = dump("check-first-launch")
    if onboarding_shown(nodes):
        print("FAIL: onboarding came back after the upgrade (app lost its first-run state)")
        sys.exit(1)
    nodes, _ = open_settings("check")
    got = field_value(nodes)
    print("value after upgrade reads", got)
    if got != VALUE:
        print(f"FAIL: expected {VALUE}, found {got}")
        sys.exit(1)
    print("PASS: onboarding state and the seeded setting survived the upgrade")


{"seed": seed, "check": check}[sys.argv[1]]()
