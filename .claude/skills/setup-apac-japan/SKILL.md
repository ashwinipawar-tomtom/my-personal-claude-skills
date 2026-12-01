---
name: setup-apac-japan
description: One-click setup of the connected tablet for Japan (APAC) testing on the ANA reference app. Asks for the ANA version, the Japan onboard map, the keystore and the embedded style one at a time, then installs the app, sets the Developer settings (offline mode, then Embedded map style), pushes map/keystore/style and checks every map file against DATA.MD5, restarts the app, puts the car in Tokyo, verifies from logcat and checks the installed map version under Settings > Map > Offline maps. Optional Cerence TTS. Use when the user says "set up Japan", "prepare the tablet for Japan / APAC JP testing", or /setup-apac-japan.
---

# setup-apac-japan

Prepares the tablet for Japan testing in the ANA reference app (`com.tomtom.automotive.navigation.reference`). This used to be Joy Salem's APAC setup. The steps come from these pages, which stay the source of truth. If a step here disagrees with them, follow the page and update this skill.

- Hub: [Japan & Korea (APAC) Testing in ANA – Reference Hub](https://tomtom.atlassian.net/wiki/spaces/ANA/pages/2768175166)
- Map and keystore: [How to install onboard Japan/Korea map on AUI](https://tomtom.atlassian.net/wiki/spaces/NK1/pages/202055574) (the "ANA reference (NavSDK)" column)
- Style: [How to use the Japan embedded map style](https://tomtom.atlassian.net/wiki/spaces/ANA/pages/682820861)
- Voice: [Setup Cerence platform TTS engine](https://tomtom.atlassian.net/wiki/spaces/ANA/pages/261706518)
- Test set: [NAV-167056](https://tomtom.atlassian.net/browse/NAV-167056) ([APAC] ANA Mainline Validation Test Set)

## Constants

| Value | Data |
|---|---|
| Device | `R52Y206FKSE` unless the user names another (pass `--serial`) |
| Helpers | `/Users/ashwini.pawar/myproject/.claude/skills/apac-common/apac_setup.py` (device steps) and `devsettings.py` (Developer settings through the UI) |
| Work folder | session scratchpad, subfolder `apac/` (never `/tmp`) |
| Test location | Tokyo `35.6778, 139.7637` |
| Free storage needed | about 13 GB, plus the map size again while copying (staged in `/sdcard/Download`, then removed) |

Run every helper as `python3 -I <helper> ...` with the scratchpad `apac/` folder as the working directory. Show the user a one-line result after every step.

Japan maps (NDS portal; downloading needs the user's browser login, so the user downloads and gives the local path):

| Project | Map | Keystore |
|---|---|---|
| JLR EVA25 (current, 2026-12-01) | 50530, `NDS_AutomotiveReference_2026.02_2.4.6_JPN-JLR-EVA25`, local copy in `~/Documents/APAC/50530/` | `NK_JPN_1.NKS` + `keystore_public_key.enc.txt` + `overrides_jpn_keystore.json` (step 5) |
| JLR (older, on the page) | [49157](https://nds.tomtomgroup.com/detail_map/49157) | `NK_BUA_1.NKS` |
| JLRR2 | [48789](https://nds.tomtomgroup.com/detail_map/48789) | `NK_BUA_1.NKS` |
| Caruso2 | [46767](https://nds.tomtomgroup.com/detail_map/46767) | ask in [#navapp-apac-external](https://tomtomslack.slack.com/archives/C05GE62KK2N) |

The page says to always use the latest onboard Japan map. Never use the old Demo map 46018.

## Ask for inputs one at a time

The user wants to be asked in turn, in this order: version, then map, then keystore, then style. Ask each with **AskUserQuestion** and offer the local candidates you found as options (the user can always type another path in "Other"). Before asking, look for candidates:

```bash
ls -t ~/Downloads ~/Documents/APAC 2>/dev/null | grep -i -E "\.NKS$|japan|jpn|nds|46767|48789|49157|50530|embedded|style|public_key|overrides" | head -20
find ~/Documents/APAC ~/Downloads -maxdepth 4 -name ROOT.NDS 2>/dev/null
```

| # | Ask for | Notes |
|---|---|---|
| 1 | ANA version (e.g. `0.14.0-rc02`) | Default: the version already installed. |
| 2 | Japan map: the local folder (or zip) of the downloaded map, the one with `DATA/ROOT.NDS` | Offer "Already on the tablet, skip" when `check` shows a bundled `ROOT.NDS` of several GB. |
| 3 | Keystore file (`.NKS`) | `NK_BUA_1.NKS` for JLR/JLRR2. Offer "Skip, already pushed". |
| 4 | Embedded style zip or folder (e.g. `orbis-preview-pmd-japan-*.zip` from the [APAC Style Tracker](https://tomtom.atlassian.net/wiki/spaces/NAV/pages/745182752/APAC+Style+Tracker)) | Offer "Skip". |
| 5 | Cerence TTS? (apk + `cdfw.zip`) | Optional, ask last. Default no. |

Don't ask anything else. Everything else is fixed by the pages.

## Steps

### 1. Check the tablet

```bash
python3 -I .../apac_setup.py check --country jp
```

Stop if no device is connected. Warn if free storage is below what is needed. Tell the user to open the FakeGPS app once if the fake GPS service isn't running.

### 2. Install the version (question 1)

**Never download without asking.** The user said "dont download" on 2026-12-01. First look for a local APK: `ls ~/Downloads/app-gosdk-{version}.apk ~/Downloads/APKs/app-gosdk-{version}.apk`. If one exists, confirm the path with the user and install it directly:

```bash
adb -s R52Y206FKSE install -r "{local apk}"
# then grant the permissions and start the app once (creates the app folders)
```

Only when no local APK exists, ask whether to download it: `apac_setup.py install --version {version}` downloads it from Artifactory. `adb install -r` keeps a pushed map and keystore across an upgrade.

### 3. Developer settings, before the map

Set exactly these two, in this order, and nothing else:

```bash
python3 -I .../devsettings.py choice "configuration mode" "NavSDK configuration mode" "offline"
python3 -I .../devsettings.py choice "style" "Map style" "Embedded"
```

- The map style is set here, right after offline mode, as the user asked on 2026-12-01. It takes effect at the restart in step 7, after the style files are pushed. Skip it only when the user skips the style (question 4).
- In 0.14 the rows are "NavSDK configuration mode (restart required)" and "Map style" (value `default`, which becomes "Embedded map style").
- **Don't check or set** the page's "Map renderer type → premium" or "Map Marker Rendering Choice → VisualizationModules". Both are the default now; the user said to drop them.
- Don't turn on the Traffic Lights or Traffic Signs Visualisation Modules unless the user asks.
- On `NOT FOUND`, run `devsettings.py read "<filter>"` to see what is on screen, then retry or tell the user what to tap. Don't use broadcasts.
- This is an interactive session: tell the user what you'll tap before each change, and report after it.

### 4. Push the map (question 2)

```bash
python3 -I .../apac_setup.py push-map --path "{map path}"
```

- It finds the folder with `ROOT.NDS`, stages it in `/sdcard/Download`, replaces everything in `files/maps/bundled/`, then deletes the staging copy.
- It takes 10–30 minutes for Japan. Run it with `run_in_background: true` and tell the user it's running.
- Before it overwrites a different APAC map (for example a Korea map in `bundled`), say so and get a yes.
- **Always check the copy** right after the push, before the app starts. A manual copy once lost a whole folder (reported by the user on 2026-12-01):

  ```bash
  python3 -I .../apac_setup.py verify-map --path "{map path}"
  ```

  It checks every file in `bundled/` against the map's `DATA.MD5` (1171 files for 50530). When the map has no MD5 list, it compares file names and sizes instead. It lists any missing or different files and the top-level folders they're in. Don't go on until it prints `MAP OK`. On a mismatch, run `push-map` again.

### 5. Push the keystore (question 3)

```bash
python3 -I .../apac_setup.py push-keystore --path "{keystore}" --rename
```

As the page says, the keystore replaces the default `NK_AUTO_DEV.NKS` (renamed to that name). The first time, the original is kept as `NK_AUTO_DEV.NKS.orig`.

**JLR EVA25 map 50530 (the current one, 2026-12-01)** also needs a public key and an overrides file. The user's kit is in `~/Documents/APAC/`: `NK_JPN_1.NKS`, `keystore_public_key.enc.txt` and `overrides_jpn_keystore.json`, which sets `mapPath {external}/maps/bundled/`, `mapKeystorePath {external}/keystores/NK_AUTO_DEV.NKS` and `mapKeystorePublicKeyPath {external}/keystores/keystore_public_key.enc.txt`. Push all three:

```bash
python3 -I .../apac_setup.py push-keystore --path ~/Documents/APAC/NK_JPN_1.NKS --rename
python3 -I .../apac_setup.py push-public-key --path ~/Documents/APAC/keystore_public_key.enc.txt
python3 -I .../apac_setup.py merge-overrides --path ~/Documents/APAC/overrides_jpn_keystore.json
```

Never run two push steps at the same time. They share the staging folder `/sdcard/Download/apac_stage`, so a second push deletes the first one's staged files.

### 6. Push the embedded style (question 4)

```bash
python3 -I .../apac_setup.py push-style --path "{style zip or folder}"
```

This does what `push_embedded_styles.sh` does: it stages files in `/sdcard/tmp_styles`, clears `files/maps/styles/` and copies `fonts/` and `styles/` in.

### 7. Restart and place the car in Japan

```bash
python3 -I .../apac_setup.py position --country jp
python3 -I .../apac_setup.py restart
```

This one restart picks up offline mode, the map, the keystore and overrides, and the embedded style. Restart with a force-stop: `playground-restart` couldn't find Feature playground on 2026-12-01.

**What a good result looks like (0.14.0-rc02, map 50530, 2026-12-01):**
- `Creating NDS store … map path: …/maps/bundled`
- `OnlineFirstFeature … false` (offline mode)
- `Starting EDP with offline only configuration`
- `Local assets store path: …/files/maps/styles`
- `settings.MapStyle:Embedded map style`

These log lines are harmless with this style and map:
- `Cannot find the specified Layer ID (Layer ID: 3D - Landmarks)`: the embedded style has no 3D landmark layer;
- `NdsPoiMap: Failed to decode secondary attributes of POI`;
- `manifest.json not found`.

### 8. Verify

```bash
python3 -I .../apac_setup.py verify --country jp
```

Report what the log shows:
- the NDS store line, with its map path and keystore;
- `Installed map regions` with Japan regions, not empty;
- no `Unable to create NDS store` and no `FATAL EXCEPTION`;
- `NavSdk Hybrid Map Mode: Offline`.

Then check the **installed map version** in the app's UI, **Settings → Map → Offline maps**:

```bash
python3 -I .../devsettings.py map-version {map number, e.g. 50530}
```

It reads "Version number: …" and "Map data from: …" and prints `MAP VERSION OK` when the number matches the pushed map. On 2026-12-01 it showed `Version number: 50530 | Map data from: 1 December 2026`. A mismatch or `NOT FOUND` means the app didn't load the new map: check the NDS store line and restart.

If the NDS store failed or the regions are empty, run `chmod -R 777` on `files/maps` and `files/keystores` (the page's fix; `push-map` and `push-keystore` already do it), restart and verify again. If it's still empty, the keystore probably doesn't match the map: ask for the right one.

Then give the user the page's manual checks, at Tokyo 35.6778, 139.7637:
- POIs, traffic lights and traffic incidents show on the map;
- POI and text searches show map markers;
- route planning and the route demo work.

### 9. Optional: Cerence TTS (question 5)

```bash
python3 -I .../apac_setup.py cerence --apk "{apk}"                       # installs, prints the package
# user: Settings > System > Language > Speech > Text-to-speech output > Preferred engine = Cerence, tap its gear once
python3 -I .../apac_setup.py cerence --apk "{apk}" --cdfw "{cdfw.zip}" --package {pkg}
python3 -I .../devsettings.py toggle "Cerence" "Cerence" on
python3 -I .../apac_setup.py restart
```

- For SSML (phonetic names), also run `apac_setup.py ssml-overrides`, turn on "Enable SSML for Cerence platform TTS engine" and restart.
- The user then taps Test in the Cerence engine settings. Unzipping `cdfw.zip` takes a few minutes.

## Output

Tell the user:
- the version installed;
- the map, keystore and style that were pushed (or skipped);
- the Developer settings that were set, and any that need setting by hand;
- the verify lines;
- the manual checks for step 8.

Keep the logs for Japan test runs under `~/Documents/Logs/` as usual.

## Constraints

- Ask the inputs one at a time, in the order above. Never invent paths.
- Never use Developer settings broadcasts. Use `devsettings.py` or ask the user to tap.
- Before replacing a map that is already on the tablet, say which map is there and get a yes.
- Don't uninstall the app. `adb install -r` keeps the 12 GB map.
- Never print or store keystore passwords or API keys.
- Stage files in `/sdcard/Download` and remove the staging copy afterwards. Scratch files go in the session scratchpad.
