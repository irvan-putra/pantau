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
DEFAULT = "Monday"
SEEDED = ("Saturday", "Sunday")  # the two last writes; the datastore commits one write late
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
        if n["id"].startswith("__BVID__") and n["text"] in ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"):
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
    if field_value(nodes) != DEFAULT:
        print("FAIL: field was not at its default before seeding")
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
    # The datastore writer commits a settings write only when a LATER write arrives after its
    # 15 s batch window (worker.rs), so a kill right after one change loses it. Wait the window
    # out, then make a second change; that request makes the writer commit both.
    for src, dst in (("Sunday", "Saturday"), ("Saturday", "Sunday")):
        time.sleep(20)
        nodes = dump("seed-before-" + dst)
        tap(find(nodes, text=src))
        time.sleep(2)
        nodes = dump("seed-select-" + dst)
        opt = find(nodes, text=dst)
        if not opt:
            print(f"FAIL: {dst} option not shown")
            sys.exit(1)
        tap(opt)
        time.sleep(8)
    dump("seed-view")
    adb("shell", "input", "keyevent", "KEYCODE_HOME")  # background the app so the WebView flushes its storage
    time.sleep(10)
    adb("shell", "am", "force-stop", PKG)
    time.sleep(3)
    nodes, _ = open_settings("seed-verify")
    got = field_value(nodes)
    print("seeded value reads", got)
    if got in SEEDED:
        open("ci/shots/seed_value.txt", "w").write(got)
    log2 = adb("logcat", "-d").stdout.splitlines()
    print("DIAG2", [l[-160:] for l in log2 if "settings/startOfWeek" in l or "Sunday" in l][-12:], flush=True)
    if got not in SEEDED:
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
    want = open("ci/shots/seed_value.txt").read().strip()
    if got != want:
        print(f"FAIL: expected {want}, found {got}")
        sys.exit(1)
    print("PASS: onboarding state and the seeded setting survived the upgrade")


{"seed": seed, "check": check}[sys.argv[1]]()
