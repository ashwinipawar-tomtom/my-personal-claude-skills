#!/usr/bin/env python3
"""Device-side steps for APAC (Japan / Korea) testing on the ANA reference app.

Used by the setup-apac-japan and setup-apac-korea skills. Each subcommand does one
step and prints a short result. Run with `python3 -I`.

Source pages (the source of truth):
  - Hub: https://tomtom.atlassian.net/wiki/spaces/ANA/pages/2768175166
  - Onboard map: https://tomtom.atlassian.net/wiki/spaces/NK1/pages/202055574
  - Japan style: https://tomtom.atlassian.net/wiki/spaces/ANA/pages/682820861
  - Korea style: https://tomtom.atlassian.net/wiki/spaces/ANA/pages/764969342
  - Cerence TTS: https://tomtom.atlassian.net/wiki/spaces/ANA/pages/261706518
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile

PKG = "com.tomtom.automotive.navigation.reference"
LAUNCHER = f"{PKG}/com.tomtom.automotive.splashactivities.SplashMainActivity"
FILES = f"/sdcard/Android/data/{PKG}/files"
BUNDLED = f"{FILES}/maps/bundled"
STYLES = f"{FILES}/maps/styles"
KEYSTORES = f"{FILES}/keystores"
DEFAULT_KS = "NK_AUTO_DEV.NKS"
STAGE = "/sdcard/Download/apac_stage"
ART_RELEASE = "https://artifactory.tomtomgroup.com/artifactory/automotive-maven-release/com/tomtom/automotive/app-gosdk"
ART_DEV = "https://artifactory.tomtomgroup.com/artifactory/automotive-maven-dev/com/tomtom/automotive/app-gosdk"

COUNTRY = {
    "jp": {"name": "Japan", "lat": 35.6778, "lon": 139.7637, "need_gb": 13},
    "kr": {"name": "Korea", "lat": 37.5576, "lon": 127.0794, "need_gb": 7},
}

KOREA_TRAFFIC = {
    "trafficFlowFreeFlowUri": "https://kr-api.tomtom.com/traffic/map/4/tile/flow/relative/",
    "trafficFlowUri": "https://kr-api.tomtom.com/traffic/map/4/tile/flow/relative-delay/",
}
KOREA_SEARCH = {
    "searchRequestUrl": "https://kr-api.tomtom.com/search/2/search?key=",
    "poiCategoriesListRequestUrl": "https://kr-api.tomtom.com/search/2/poiCategories.xml?key=",
    "poiCategorySuggestionsRequestUrl": "https://kr-api.tomtom.com/search/2/autocomplete?key=",
}

SERIAL = None


def adb(*args, check=False, timeout=None):
    cmd = ["adb"] + (["-s", SERIAL] if SERIAL else []) + list(args)
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if check and r.returncode != 0:
        sys.exit(f"FAILED: {' '.join(args[:3])}: {r.stderr.strip() or r.stdout.strip()}")
    return r


def sh(cmd, timeout=None):
    return adb("shell", cmd, timeout=timeout).stdout.strip()


def installed_version():
    out = sh(f"dumpsys package {PKG} | grep -m1 versionName")
    return out.split("=", 1)[1].strip() if "=" in out else None


def free_gb():
    out = sh("df -k /sdcard | tail -1").split()
    try:
        return int(out[3]) / 1024 / 1024
    except (IndexError, ValueError):
        return -1


def restart(wait=8):
    sh(f"am force-stop {PKG}")
    time.sleep(1)
    sh(f"am start -n {LAUNCHER}")
    time.sleep(wait)
    pid = sh(f"pidof {PKG}")
    print(f"App restarted, pid {pid or 'NOT RUNNING'}")


def find_dir_with(root, marker):
    """Return the first directory under root that directly contains `marker`."""
    for dirpath, dirnames, filenames in os.walk(root):
        if marker in filenames or marker in dirnames:
            return dirpath
    return None


def unpack_if_zip(path):
    if os.path.isdir(path):
        return path
    if zipfile.is_zipfile(path):
        out = os.path.splitext(path)[0]
        if not os.path.isdir(out):
            print(f"Unzipping {os.path.basename(path)} to {out} ...", flush=True)
            with zipfile.ZipFile(path) as z:
                z.extractall(out)
        return out
    sys.exit(f"FAILED: {path} is neither a folder nor a zip file")


def push_via_stage(local, remote_dir, clear_target=False, timeout=None):
    """Push to /sdcard/Download first, then copy into the app folder (as the pages do,
    so the files get the app's ownership), then remove the staging copy."""
    sh(f"rm -rf {STAGE}; mkdir -p {STAGE}")
    r = adb("push", local, f"{STAGE}/", timeout=timeout)
    if r.returncode != 0:
        sys.exit(f"FAILED: adb push {local}: {r.stderr.strip()}")
    sh(f"mkdir -p {remote_dir}")
    if clear_target:
        sh(f"rm -rf {remote_dir}/*")
    name = os.path.basename(local.rstrip('/'))
    src = f"{STAGE}/{name}"
    is_dir = sh(f"[ -d {src} ] && echo d")
    sh(f"cp -r {src}/* {remote_dir}/" if is_dir else f"cp {src} {remote_dir}/", timeout=timeout)
    sh(f"rm -rf {STAGE}")


def read_overrides():
    raw = sh(f"cat {FILES}/overrides.json 2>/dev/null")
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        sys.exit("FAILED: overrides.json on the device is not valid JSON. Fix or remove it first:\n" + raw)


def write_overrides(data, scratch):
    local = os.path.join(scratch, "overrides.json")
    with open(local, "w") as f:
        json.dump(data, f, indent=2)
    push_via_stage(local, FILES)


# ---------------------------------------------------------------- subcommands

def cmd_check(a):
    c = COUNTRY[a.country]
    devs = [l for l in subprocess.run(["adb", "devices"], capture_output=True, text=True).stdout.splitlines()[1:] if l.strip()]
    print("Devices:", devs or "NONE")
    if not devs:
        sys.exit("FAILED: no device connected")
    print("Installed ANA version:", installed_version() or "NOT INSTALLED")
    print(f"Free storage: {free_gb():.1f} GB (need about {c['need_gb']} GB for {c['name']})")
    print("Bundled map ROOT.NDS:", "present" if sh(f"[ -f {BUNDLED}/ROOT.NDS ] && echo y") else "absent")
    print("Bundled map size:", sh(f"du -sh {BUNDLED} 2>/dev/null | cut -f1") or "-")
    print("Keystores:", sh(f"ls {KEYSTORES} 2>/dev/null") or "-")
    print("Styles:", sh(f"ls {STYLES} 2>/dev/null").replace("\n", ", ") or "-")
    ov = read_overrides()
    print("overrides.json keys:", list(ov.keys()) or "none")
    print("Fake GPS service:", "running" if sh("dumpsys activity services | grep -c com.tomtom.tool.fakegpsservice") not in ("", "0") else "NOT running")


def cmd_install(a):
    v = a.version
    cur = installed_version()
    if cur == v:
        print(f"{v} already installed, skipping download and install")
    else:
        token = os.environ.get("ARTIFACTORY_TOKEN")
        if not token:
            sys.exit("FAILED: ARTIFACTORY_TOKEN is not set in the environment (~/.zshrc)")
        base = ART_DEV if "dev" in v else ART_RELEASE
        dest_dir = os.path.expanduser("~/Downloads/APKs")
        os.makedirs(dest_dir, exist_ok=True)
        dest = os.path.join(dest_dir, f"app-gosdk-{v}.apk")
        if not (os.path.exists(dest) and os.path.getsize(dest) > 1_000_000):
            print(f"Downloading app-gosdk-{v}.apk ...", flush=True)
            req = urllib.request.Request(f"{base}/{v}/app-gosdk-{v}.apk", headers={"Authorization": f"Bearer {token}"})
            try:
                with urllib.request.urlopen(req, timeout=600) as r, open(dest, "wb") as f:
                    shutil.copyfileobj(r, f)
            except Exception as e:  # noqa: BLE001
                sys.exit(f"FAILED: download of {v}: {e}")
        if os.path.getsize(dest) < 1_000_000:
            sys.exit(f"FAILED: downloaded APK is too small; check the version {v}")
        print(f"Installing over {cur or 'nothing'} (adb install -r keeps the pushed map) ...", flush=True)
        r = adb("install", "-r", dest, timeout=600)
        if "Success" not in r.stdout:
            sys.exit(f"FAILED: install: {r.stdout.strip()} {r.stderr.strip()}")
    for p in ("ACCESS_FINE_LOCATION", "ACCESS_COARSE_LOCATION", "READ_EXTERNAL_STORAGE", "WRITE_EXTERNAL_STORAGE", "POST_NOTIFICATIONS", "RECORD_AUDIO"):
        adb("shell", "pm", "grant", PKG, f"android.permission.{p}")
    sh(f"am start -n {LAUNCHER}")
    time.sleep(8)
    print("Installed version now:", installed_version())
    print("App folders:", sh(f"ls {FILES}").replace("\n", ", "))


def cmd_push_map(a):
    root = unpack_if_zip(os.path.expanduser(a.path))
    data = find_dir_with(root, "ROOT.NDS")
    if not data:
        sys.exit(f"FAILED: no ROOT.NDS found under {root}. Point to the downloaded map folder (the one with DATA/).")
    size_gb = int(subprocess.run(["du", "-sk", data], capture_output=True, text=True).stdout.split()[0]) / 1024 / 1024
    need = size_gb * 2 + 1  # staging copy + final copy
    print(f"Map data: {data} ({size_gb:.1f} GB). Device free: {free_gb():.1f} GB, needs about {need:.0f} GB while copying.")
    if free_gb() < need:
        sys.exit("FAILED: not enough free storage on the tablet")
    sh(f"am force-stop {PKG}")
    print("Pushing map (this can take 10-30 min for Japan) ...", flush=True)
    t = time.time()
    push_via_stage(data, BUNDLED, clear_target=True, timeout=7200)
    sh(f"chmod -R 777 {FILES}/maps 2>/dev/null")
    print(f"Done in {int(time.time() - t)} s. ROOT.NDS in bundled:", "yes" if sh(f"[ -f {BUNDLED}/ROOT.NDS ] && echo y") else "NO")
    print("Bundled size on device:", sh(f"du -sh {BUNDLED} | cut -f1"))


def cmd_verify_map(a):
    """Compare every file in maps/bundled with the map's DATA.MD5 (or, without it, with
    the local file list and sizes). Run it right after push-map, before the app starts,
    because the app writes to ROOT.NDS once it opens the map."""
    root = unpack_if_zip(os.path.expanduser(a.path))
    data = find_dir_with(root, "ROOT.NDS")
    if not data:
        sys.exit(f"FAILED: no ROOT.NDS under {root}")
    md5_file = os.path.join(os.path.dirname(data), os.path.basename(data) + ".MD5")
    expected = {}
    if os.path.isfile(md5_file):
        prefix = os.path.basename(data) + "/"
        for line in open(md5_file, errors="replace"):
            parts = line.strip().split(None, 1)
            if len(parts) == 2:
                expected[parts[1].lstrip("*").removeprefix(prefix)] = parts[0].lower()
        mode = f"md5 ({os.path.basename(md5_file)}, {len(expected)} files)"
    else:
        for dirpath, _, files in os.walk(data):
            for fn in files:
                p = os.path.join(dirpath, fn)
                expected[os.path.relpath(p, data)] = str(os.path.getsize(p))
        mode = f"size (no MD5 list, {len(expected)} files)"
    print(f"Checking {BUNDLED} against {mode} ... (a few minutes for Japan)", flush=True)
    cmd = "md5sum" if mode.startswith("md5") else "stat -c %s"
    out = sh(f"cd {BUNDLED} && find . -type f -exec {cmd} {{}} +", timeout=3600)
    actual = {}
    for line in out.splitlines():
        if mode.startswith("md5"):
            parts = line.split(None, 1)
            if len(parts) == 2:
                actual[parts[1].removeprefix("./")] = parts[0].lower()
    if not mode.startswith("md5"):
        names = sh(f"cd {BUNDLED} && find . -type f", timeout=600).splitlines()
        for n, s in zip(names, out.splitlines()):
            actual[n.removeprefix("./")] = s.strip()
    missing = sorted(set(expected) - set(actual))
    wrong = sorted(k for k in expected if k in actual and actual[k] != expected[k])
    extra = sorted(k for k in set(actual) - set(expected) if not k.startswith("ROOT.") or k == "ROOT.NDS")
    missing_dirs = sorted({k.split("/")[0] for k in missing})
    print(f"Expected {len(expected)}, on device {len(actual)}. Missing {len(missing)}, different {len(wrong)}, extra {len(extra)}.")
    for label, items in (("MISSING", missing), ("DIFFERENT", wrong), ("EXTRA", extra)):
        for k in items[:15]:
            print(f"  {label}: {k}")
        if len(items) > 15:
            print(f"  ... {len(items) - 15} more {label.lower()}")
    if missing_dirs:
        print("  Top-level folders with missing files:", ", ".join(missing_dirs))
    if missing or wrong:
        sys.exit("FAILED: the map on the tablet does not match. Re-run push-map.")
    print("MAP OK: every file is present and matches.")


def cmd_push_keystore(a):
    ks = os.path.expanduser(a.path)
    if not os.path.isfile(ks):
        sys.exit(f"FAILED: keystore file not found: {ks}")
    sh(f"am force-stop {PKG}")
    sh(f"mkdir -p {KEYSTORES}")
    if a.rename:
        if sh(f"[ -f {KEYSTORES}/{DEFAULT_KS} ] && [ ! -f {KEYSTORES}/{DEFAULT_KS}.orig ] && echo y"):
            sh(f"cp {KEYSTORES}/{DEFAULT_KS} {KEYSTORES}/{DEFAULT_KS}.orig")
            print(f"Backed up the default keystore as {DEFAULT_KS}.orig")
        push_via_stage(ks, KEYSTORES)
        name = os.path.basename(ks)
        if name != DEFAULT_KS:
            sh(f"rm -f {KEYSTORES}/{DEFAULT_KS}; mv {KEYSTORES}/{name} {KEYSTORES}/{DEFAULT_KS}")
        print(f"Keystore {name} installed as {DEFAULT_KS}")
    else:
        push_via_stage(ks, KEYSTORES)
        print(f"Keystore {os.path.basename(ks)} pushed next to {DEFAULT_KS}")
    sh(f"chmod -R 777 {KEYSTORES} 2>/dev/null")
    print("Keystores now:", sh(f"ls -la {KEYSTORES}"))


def cmd_push_style(a):
    root = unpack_if_zip(os.path.expanduser(a.path))
    style_root = find_dir_with(root, "styles")
    if not style_root:
        sys.exit(f"FAILED: no styles/ folder found under {root}")
    sh(f"am force-stop {PKG}")
    sh("rm -rf /sdcard/tmp_styles; mkdir /sdcard/tmp_styles")
    items = [i for i in sorted(os.listdir(style_root)) if i not in ("script", ".DS_Store", "push_embedded_styles.sh", "__MACOSX")]
    for item in items:
        print(f"Pushing {item} ...", flush=True)
        r = adb("push", os.path.join(style_root, item), "/sdcard/tmp_styles/", timeout=1800)
        if r.returncode != 0:
            sys.exit(f"FAILED: push {item}: {r.stderr.strip()}")
    sh(f"mkdir -p {STYLES}; rm -rf {STYLES}/*; cp -r /sdcard/tmp_styles/* {STYLES}/; rm -rf /sdcard/tmp_styles")
    print("Embedded style pushed. styles folder:", sh(f"ls {STYLES}").replace("\n", ", "))


def cmd_korea_overrides(a):
    data = read_overrides()
    om = data.setdefault("onboardMap", {})
    om["trafficFlowUriConfig"] = KOREA_TRAFFIC
    # An onboardMap block without mapPath makes the app look for ROOT.NDS in files/maps/
    # instead of files/maps/bundled/ ("CRootDB ... ROOT.NDS does not exists"), seen 2026-12-01.
    om.setdefault("mapPath", "{external}/maps/bundled/")
    om.setdefault("mapKeystorePath", "{external}/keystores/NK_AUTO_DEV.NKS")
    if a.search_key_file:
        with open(os.path.expanduser(a.search_key_file)) as f:
            key = f.read().strip()
        data["onlineSearch"] = dict(KOREA_SEARCH, apiKey=key)
    write_overrides(data, a.scratch)
    shown = json.loads(json.dumps(data))
    if "onlineSearch" in shown:
        shown["onlineSearch"]["apiKey"] = "***"
    print("overrides.json on the device now:\n" + json.dumps(shown, indent=2))


def deep_merge(base, extra):
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            deep_merge(base[k], v)
        else:
            base[k] = v
    return base


def cmd_merge_overrides(a):
    with open(os.path.expanduser(a.path)) as f:
        extra = json.load(f)
    data = deep_merge(read_overrides(), extra)
    write_overrides(data, a.scratch)
    print("overrides.json on the device now has:", {k: sorted(v) if isinstance(v, dict) else "set" for k, v in data.items()})


def cmd_push_public_key(a):
    pk = os.path.expanduser(a.path)
    if not os.path.isfile(pk):
        sys.exit(f"FAILED: public key file not found: {pk}")
    sh(f"am force-stop {PKG}")
    push_via_stage(pk, KEYSTORES)
    sh(f"chmod -R 777 {KEYSTORES} 2>/dev/null")
    print("Keystores now:", sh(f"ls {KEYSTORES}").replace("\n", ", "))


def cmd_ssml_overrides(a):
    data = read_overrides()
    data["textToSpeech"] = {"format": "SSML"}
    write_overrides(data, a.scratch)
    print("overrides.json keys now:", list(data.keys()))


def cmd_position(a):
    c = COUNTRY[a.country]
    sh(f"am broadcast -a com.tomtom.tool.fakegpsservice.POSITION --ef lat {c['lat']} --ef lon {c['lon']} --ef speed 0 --ef bearing 0")
    time.sleep(2)
    print("Position:", sh("dumpsys location | grep -m1 'last location=Location\\[gps'")[:120])


def cmd_restart(a):
    restart()


def cmd_verify(a):
    c = COUNTRY[a.country]
    pid = sh(f"pidof {PKG}")
    if not pid:
        sys.exit("FAILED: the app is not running")
    mine = adb("logcat", "-d", "-v", "time", f"--pid={pid.split()[0]}", timeout=120).stdout.splitlines()
    log = adb("logcat", "-d", "-v", "time", "-b", "crash", timeout=60).stdout.splitlines()
    def grep(*keys):
        return [l for l in mine if any(k in l for k in keys)]
    checks = [
        ("NDS store", grep("Creating NDS store", "creating NDS store")),
        ("NDS store FAILED", grep("Unable to create NDS store")),
        ("Map regions (search)", grep("Installed map regions")),
        ("Map without country info", grep("Map does not contain any country information")),
        ("NDS map not available", grep("NDS map is not available", "map is not available")),
        ("Keystore", grep("keystore", "Keystore")),
        ("Map style", grep("Embedded", "embedded style", "mapStyle", "MapStyle")),
        ("Configuration mode", grep("Hybrid Map Mode", "NavSdk Hybrid")),
        ("Crash", [l for l in log if "FATAL EXCEPTION" in l]),
    ]
    print(f"Verify {c['name']} on pid {pid}:")
    for name, lines in checks:
        print(f"--- {name}: {len(lines)}")
        for l in lines[-3:]:
            print("   ", l[:220])


def cmd_cerence(a):
    before = set(sh("pm list packages").split())
    r = adb("install", "-r", "-g", "-t", os.path.expanduser(a.apk), timeout=600)
    if "Success" not in r.stdout:
        sys.exit(f"FAILED: Cerence install: {r.stdout.strip()} {r.stderr.strip()}")
    new = sorted(set(sh("pm list packages").split()) - before)
    pkg = a.package or (new[0].split(":", 1)[1] if new else None)
    print("Cerence package:", pkg or "already installed (pass --package)")
    if a.cdfw:
        if not pkg:
            sys.exit("FAILED: pass --package to push cdfw.zip")
        target = f"/sdcard/Android/data/{pkg}/files"
        if not sh(f"[ -d {target} ] && echo y"):
            sys.exit(f"WAITING: {target} does not exist yet. Open Settings > System > Language > Speech > Text-to-speech output, pick Cerence, tap its gear once, then rerun.")
        r = adb("push", os.path.expanduser(a.cdfw), f"{target}/cdfw.zip", timeout=1800)
        print("cdfw.zip pushed" if r.returncode == 0 else f"FAILED: {r.stderr.strip()}")


def main():
    global SERIAL
    p = argparse.ArgumentParser()
    p.add_argument("--serial", default=os.environ.get("ANDROID_SERIAL", "R52Y206FKSE"))
    p.add_argument("--scratch", default=os.getcwd())
    s = p.add_subparsers(dest="cmd", required=True)
    for name in ("check", "position", "verify"):
        x = s.add_parser(name); x.add_argument("--country", choices=COUNTRY, required=True)
    s.add_parser("install").add_argument("--version", required=True)
    s.add_parser("push-map").add_argument("--path", required=True)
    s.add_parser("verify-map").add_argument("--path", required=True)
    k = s.add_parser("push-keystore"); k.add_argument("--path", required=True); k.add_argument("--rename", action="store_true")
    s.add_parser("push-style").add_argument("--path", required=True)
    s.add_parser("korea-overrides").add_argument("--search-key-file")
    s.add_parser("ssml-overrides")
    s.add_parser("merge-overrides").add_argument("--path", required=True)
    s.add_parser("push-public-key").add_argument("--path", required=True)
    s.add_parser("restart")
    c = s.add_parser("cerence"); c.add_argument("--apk", required=True); c.add_argument("--cdfw"); c.add_argument("--package")
    a = p.parse_args()
    SERIAL = a.serial
    {
        "check": cmd_check, "install": cmd_install, "push-map": cmd_push_map, "verify-map": cmd_verify_map,
        "push-keystore": cmd_push_keystore, "push-style": cmd_push_style,
        "korea-overrides": cmd_korea_overrides, "ssml-overrides": cmd_ssml_overrides,
        "merge-overrides": cmd_merge_overrides, "push-public-key": cmd_push_public_key,
        "position": cmd_position, "restart": cmd_restart, "verify": cmd_verify, "cerence": cmd_cerence,
    }[a.cmd](a)


if __name__ == "__main__":
    main()
