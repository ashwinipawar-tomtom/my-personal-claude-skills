#!/usr/bin/env python3
"""Change ANA Developer settings through the UI (uiautomator dump + taps).

Broadcasts don't work for settings on any build, so this drives the screen, the same
way the install-gosdk skill does. Every command finds things by their text, prints what
it did, and prints NOT FOUND instead of guessing, so the skill can fall back to telling
the user what to tap.

Commands:
  open                          open Settings > Developer settings
  read  "<filter>"              filter the list and print the rows and toggle states
  choice "<filter>" "<row>" "<option>"   open a list setting and pick an option
  toggle "<filter>" "<row>" on|off       set a switch
  map-version [expected]        Settings > Map > Offline maps: print the installed map version
  playground-restart            Settings > Feature playground > Restart the app

<row> and <option> are case-insensitive substrings of the text shown on screen.
"""
import re
import subprocess
import sys
import time

PKG = "com.tomtom.automotive.navigation.reference"
LAUNCHER = f"{PKG}/com.tomtom.automotive.splashactivities.SplashMainActivity"
SERIAL = "R52Y206FKSE"
# Positions measured on the Galaxy Tab S9 FE (2304x1440). sx()/sy() scale them to the
# connected screen, so the helper also works on an emulator (e.g. 1920x1200).
BASE_W, BASE_H = 2304, 1440
SCALE_X = SCALE_Y = 1.0


def sx(v):
    return int(v * SCALE_X)


def sy(v):
    return int(v * SCALE_Y)


def _set_scale():
    global SCALE_X, SCALE_Y
    m = re.search(r"(\d+)x(\d+)", adb("shell", "wm", "size").splitlines()[-1] if adb("shell", "wm", "size") else "")
    if m:
        w, h = sorted(map(int, m.groups()), reverse=True)  # landscape
        SCALE_X, SCALE_Y = w / BASE_W, h / BASE_H


def FILTER_BOX():
    return (sx(1122), sy(346))      # Developer settings filter box (from install-gosdk)


def QUICK_SETTINGS():
    return (sx(112), sy(1243))  # bottom-left button that opens the quick panel


def adb(*a):
    return subprocess.run(["adb", "-s", SERIAL] + list(a), capture_output=True, text=True).stdout


def tap(x, y, wait=0.8):
    adb("shell", "input", "tap", str(x), str(y))
    time.sleep(wait)


def back(wait=0.4):
    adb("shell", "input", "keyevent", "KEYCODE_BACK")
    time.sleep(wait)


def dump():
    adb("shell", "uiautomator", "dump", "/sdcard/ui.xml")
    xml = adb("shell", "cat", "/sdcard/ui.xml")
    nodes = []
    for m in re.finditer(r"<node [^>]*>", xml):
        n = m.group(0)
        g = lambda k: (re.search(k + r'="([^"]*)"', n) or [None, ""])[1]
        b = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', n)
        if not b:
            continue
        x1, y1, x2, y2 = map(int, b.groups())
        nodes.append({"text": g("text"), "desc": g("content-desc"), "checkable": g("checkable") == "true",
                      "checked": g("checked") == "true", "x": (x1 + x2) // 2, "y": (y1 + y2) // 2,
                      "x1": x1, "x2": x2, "y1": y1, "y2": y2})
    return nodes


def find(nodes, sub, min_x=0):
    sub = sub.lower()
    return [n for n in nodes if (sub in n["text"].lower() or sub in n["desc"].lower()) and n["x"] >= min_x]


def ensure_app_front():
    top = adb("shell", "dumpsys", "activity", "activities")
    if "topResumedActivity" not in top or "com.tomtom.automotive.MainActivity" not in top.split("topResumedActivity", 1)[1][:250]:
        adb("shell", "am", "start", "-n", LAUNCHER)
        time.sleep(6)


def open_dev_settings():
    ensure_app_front()
    nodes = dump()
    if find(nodes, "Filter settings"):
        return True
    if not find(nodes, "Developer settings"):
        if not find(nodes, "Settings"):
            tap(*QUICK_SETTINGS(), wait=1.2)
            nodes = dump()
        s = [n for n in find(nodes, "Settings") if n["text"].strip().lower() == "settings"]
        if not s:
            print("NOT FOUND: Settings entry in the quick panel")
            return False
        tap(s[-1]["x"], s[-1]["y"], wait=1.2)
    for _ in range(6):
        nodes = dump()
        d = find(nodes, "Developer settings")
        if d:
            tap(d[0]["x"], d[0]["y"], wait=1.2)
            print("Developer settings open" + ("" if find(dump(), "Filter") else " (filter box not seen; check the screen)"))
            return True
        adb("shell", "input", "swipe", str(sx(300)), str(sy(1200)), str(sx(300)), str(sy(500)), "300")
        time.sleep(0.8)
    print("NOT FOUND: Developer settings in the Settings list")
    return False


def filter_for(term):
    tap(*FILTER_BOX(), wait=0.3)
    adb("shell", "input", "keyevent", "KEYCODE_MOVE_END")
    for _ in range(3):
        adb("shell", "input", "keyevent", *(["67"] * 15))
    time.sleep(0.3)
    adb("shell", "input", "text", term.replace(" ", "%s"))
    time.sleep(1.2)
    back()  # hide the keyboard; the filter text stays


def row(nodes, sub):
    hits = [n for n in find(nodes, sub, min_x=sx(900)) if n["text"]]
    return hits[0] if hits else None


def cmd_read(term):
    if not open_dev_settings():
        return 1
    filter_for(term)
    nodes = dump()
    for n in nodes:
        if n["x"] > sx(900) and n["text"] and n["y"] > sy(400):
            print(f"({n['x']},{n['y']}) {n['text']}")
    for n in nodes:
        if n["checkable"] and n["x"] > sx(900):
            print(f"toggle ({n['x']},{n['y']}) checked={n['checked']}")
    return 0


def cmd_toggle(term, label, want):
    if not open_dev_settings():
        return 1
    filter_for(term)
    nodes = dump()
    r = row(nodes, label)
    if not r:
        print(f"NOT FOUND: row '{label}' after filtering '{term}'")
        return 1
    def nearest_switch(ns, row_node):
        sws = sorted((n for n in ns if n["checkable"] and n["x"] > sx(1800)), key=lambda n: abs(n["y"] - row_node["y"]))
        return sws[0] if sws and abs(sws[0]["y"] - row_node["y"]) < 90 else None

    sw = nearest_switch(nodes, r)
    if not sw:
        print(f"NOT FOUND: switch next to '{r['text']}'")
        return 1
    if sw["checked"] != (want == "on"):
        tap(sw["x"], sw["y"], wait=1.0)
    # Read it back from a fresh filter. On 2026-12-01 a reading without this said "on"
    # while the switch was off.
    filter_for(term)
    nodes = dump()
    r = row(nodes, label)
    sw = nearest_switch(nodes, r) if r else None
    on = bool(sw and sw["checked"])
    print(f"'{label}' is {'on' if on else 'off'} (read back from screen)" + ("" if on == (want == "on") else "  <-- NOT CHANGED"))
    return 0 if on == (want == "on") else 1


def cmd_choice(term, label, option):
    if not open_dev_settings():
        return 1
    filter_for(term)
    nodes = dump()
    r = row(nodes, label)
    if not r:
        print(f"NOT FOUND: row '{label}' after filtering '{term}'")
        return 1
    # current value is usually the line just under the title
    below = [n for n in nodes if n["text"] and n["x"] > sx(900) and 0 < n["y"] - r["y"] < 90]
    if below and option.lower() in below[0]["text"].lower():
        print(f"'{r['text']}' already '{below[0]['text']}'")
        return 0
    tap(r["x"], r["y"], wait=1.2)
    nodes = dump()
    opt = [n for n in find(nodes, option) if n["text"] and n["y"] != r["y"]]
    # Long lists (e.g. Geopolitical View Mode) need scrolling inside the dialog.
    for _ in range(15):
        if opt:
            break
        items = [n for n in nodes if n["text"] and "(" in n["text"] and n["y"] > sy(300)]
        if len(items) < 3:
            break
        cx, top, bot = items[0]["x"], min(i["y"] for i in items), max(i["y"] for i in items)
        adb("shell", "input", "swipe", str(cx), str(bot), str(cx), str(top), "500")
        time.sleep(0.8)
        nodes = dump()
        opt = [n for n in find(nodes, option) if n["text"] and n["y"] != r["y"]]
    if not opt:
        print(f"NOT FOUND: option '{option}'. Options on screen: " + "; ".join(n["text"] for n in nodes if n["text"])[:600])
        back()
        return 1
    tap(opt[0]["x"], opt[0]["y"], wait=1.2)
    for b in find(dump(), "OK") + find(dump(), "Apply"):
        if b["text"].strip().lower() in ("ok", "apply"):
            tap(b["x"], b["y"])
            break
    nodes = dump()
    r2 = row(nodes, label)
    val = [n["text"] for n in nodes if r2 and n["text"] and n["x"] > sx(900) and 0 < n["y"] - r2["y"] < 90]
    print(f"'{label}' set to '{option}'; screen now shows: {val[0] if val else '(could not read value)'}")
    return 0


def cmd_map_version(expected=None):
    """Settings > Map > Offline maps: print 'Version number' and 'Map data from'."""
    ensure_app_front()
    nodes = dump()
    if not find(nodes, "Developer settings"):
        if not [n for n in find(nodes, "Settings") if n["text"].strip().lower() == "settings"]:
            tap(*QUICK_SETTINGS(), wait=1.2)
            nodes = dump()
        s = [n for n in find(nodes, "Settings") if n["text"].strip().lower() == "settings"]
        if not s:
            print("NOT FOUND: Settings")
            return 1
        tap(s[-1]["x"], s[-1]["y"], wait=1.5)
        nodes = dump()
    m = [n for n in nodes if n["text"].strip() == "Map" and n["x"] < sx(900)]
    if not m:
        print("NOT FOUND: Map in the Settings list")
        return 1
    tap(m[0]["x"], m[0]["y"], wait=1.5)
    nodes = dump()
    ver = [n["text"] for n in nodes if n["text"].startswith("Version number")]
    frm = [n["text"] for n in nodes if n["text"].startswith("Map data from")]
    if not ver:
        print("NOT FOUND: 'Version number' under Map > Offline maps. On screen: "
              + "; ".join(n["text"] for n in nodes if n["text"] and n["x"] >= sx(900))[:500])
        return 1
    print(f"Offline maps: {ver[0]} | {frm[0] if frm else ''}")
    if expected:
        ok = expected in ver[0]
        print("MAP VERSION OK" if ok else f"MAP VERSION MISMATCH: expected {expected}")
        return 0 if ok else 1
    return 0


def cmd_playground_restart():
    ensure_app_front()
    for _ in range(2):
        nodes = dump()
        fp = find(nodes, "Feature playground")
        if fp:
            tap(fp[0]["x"], fp[0]["y"], wait=1.2)
            rs = find(dump(), "Restart the app")
            if rs:
                tap(rs[0]["x"], rs[0]["y"], wait=8)
                print("Restarted from Feature playground")
                return 0
        open_dev_settings()
    print("NOT FOUND: Feature playground > Restart the app (use adb force-stop instead)")
    return 1


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "--serial":
        SERIAL, args = args[1], args[2:]
    _set_scale()
    if not args:
        sys.exit(__doc__)
    c = args[0]
    if c == "open":
        sys.exit(0 if open_dev_settings() else 1)
    if c == "read" and len(args) == 2:
        sys.exit(cmd_read(args[1]))
    if c == "toggle" and len(args) == 4:
        sys.exit(cmd_toggle(*args[1:]))
    if c == "choice" and len(args) == 4:
        sys.exit(cmd_choice(*args[1:]))
    if c == "map-version":
        sys.exit(cmd_map_version(args[1] if len(args) > 1 else None))
    if c == "playground-restart":
        sys.exit(cmd_playground_restart())
    sys.exit(__doc__)
