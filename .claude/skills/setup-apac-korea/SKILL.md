---
name: setup-apac-korea
description: One-click setup of the connected tablet for Korea (APAC) testing on the ANA reference app. Asks for the ANA version, the Korea onboard map, the keystore and the embedded style one at a time, then installs the app, sets the Developer settings (online first, Use Orbis Korea URL, then Embedded map style), pushes map/keystore/style (checking every map file) and the Korea overrides.json (traffic flow, optional search key), restarts the app, puts the car in Seoul, verifies from logcat and checks the installed map version under Settings > Map > Offline maps. Use when the user says "set up Korea", "prepare the tablet for Korea / APAC KR testing", or /setup-apac-korea.
---

# setup-apac-korea

Prepares the tablet for Korea testing in the ANA reference app (`com.tomtom.automotive.navigation.reference`). This used to be Joy Salem's APAC setup. The steps come from these pages, which stay the source of truth. If a step here disagrees with them, follow the page and update this skill.

- Hub: [Japan & Korea (APAC) Testing in ANA – Reference Hub](https://tomtom.atlassian.net/wiki/spaces/ANA/pages/2768175166)
- Map, keystore and overrides: [How to install onboard Japan/Korea map on AUI](https://tomtom.atlassian.net/wiki/spaces/NK1/pages/202055574) (Korea section)
- Style: [How to use the Korea embedded map style](https://tomtom.atlassian.net/wiki/spaces/ANA/pages/764969342)
- Test set: [NAV-167056](https://tomtom.atlassian.net/browse/NAV-167056) ([APAC] ANA Mainline Validation Test Set)

## Constants

| Value | Data |
|---|---|
| Device | `R52Y206FKSE` unless the user names another (pass `--serial`) |
| Helpers | `/Users/ashwini.pawar/myproject/.claude/skills/apac-common/apac_setup.py` and `devsettings.py` |
| Work folder | session scratchpad, subfolder `apac/` (never `/tmp`) |
| Test location | Seoul `37.5576, 127.0794` |
| Free storage needed | about 7 GB, plus the map size again while copying |

Run every helper as `python3 -I <helper> ...` with the scratchpad `apac/` folder as the working directory. Show the user a one-line result after every step.

Korea maps (NDS portal; the user downloads and gives the local path):

| Project | Map | Keystore |
|---|---|---|
| JLR (default) | [49233](https://nds.tomtomgroup.com/detail_map/49233) (onboard Orbis) | `NK_BUA_1.NKS` |
| Caruso2 | [47970](https://nds.tomtomgroup.com/detail_map/47970) | ask in [#navapp-apac-external](https://tomtomslack.slack.com/archives/C05GE62KK2N) |
| JLRR2 | Orbis online map, no onboard map | none: skip questions 2 and 3 |

## Ask for inputs one at a time

Ask with **AskUserQuestion**, in this order, offering the local candidates you find (`ls -t ~/Downloads | grep -i -E "\.NKS$|korea|kor|nds|47970|49233|embedded|style" | head -20`):

| # | Ask for | Notes |
|---|---|---|
| 1 | ANA version | Default: the version already installed. |
| 2 | Korea map: folder or zip with `DATA/ROOT.NDS` | Offer "Already on the tablet, skip" and "JLRR2 online only, no map". |
| 3 | Keystore file (`.NKS`) | `NK_BUA_1.NKS` for JLR. Offer "Skip". |
| 4 | Embedded style zip or folder (`11.8.2-korea-embedded-style-*` from the [APAC Style Tracker](https://tomtom.atlassian.net/wiki/spaces/NAV/pages/745182752/APAC+Style+Tracker)) | Offer "Skip". |
| 5 | Korea online search key? | Only if online search fails at verification (page step 10). Ask for a **local file** that holds the key and never paste the key into chat. The key comes from #navapp-apac-external. |

## Steps

### 1. Check the tablet

```bash
python3 -I .../apac_setup.py check --country kr
```

### 2. Install the version (question 1)

Never download without asking. Install a local `~/Downloads/app-gosdk-{version}.apk` (or the one in `~/Downloads/APKs/`) with `adb install -r`, as in `setup-apac-japan` step 2. Only when there's no local APK, ask whether to run `apac_setup.py install --version {version}`.

Run it as an interactive session: say what you'll do before each step and report after it.

### 3. Developer settings, before the map

```bash
python3 -I .../devsettings.py choice "configuration mode" "NavSDK configuration mode" "online first"
python3 -I .../devsettings.py toggle "Orbis Korea" "Use Orbis Korea URL" on
python3 -I .../devsettings.py choice "style" "Map style" "Embedded"
```

- Set exactly these three, and nothing else. Set the map style right after the mode, as for Japan. It takes effect at the restart in step 8. Skip it only when the user skips the style.
- **Don't check or set** "Map renderer type" or "Map Marker Rendering Choice". Both are the default now; the user said to drop them on 2026-12-01.

On `NOT FOUND`, run `devsettings.py read "<filter>"`, retry with the exact text, or tell the user what to set by hand (**Settings → Developer settings → …**). Never use broadcasts.

### 4. Push the map (question 2)

```bash
python3 -I .../apac_setup.py push-map --path "{map path}"
```

- Run it in the background.
- If `bundled` already holds a different APAC map (for example Japan), say so and get a yes first. Only one onboard map sits in `bundled` at a time.
- Then always run `apac_setup.py verify-map --path "{map path}"` before the app starts, and don't go on until it prints `MAP OK`. A manual copy once lost a whole folder.
- Never run two push steps at once. They share `/sdcard/Download/apac_stage`.

### 5. Push the keystore (question 3)

```bash
python3 -I .../apac_setup.py push-keystore --path "{keystore}" --rename
```

### 6. Push the Korea overrides.json

This step is always needed for Korea traffic flow (page steps 6–8). The helper merges the keys into any existing `overrides.json`, so it doesn't overwrite other settings:

```bash
python3 -I .../apac_setup.py korea-overrides
```

It writes `onboardMap.trafficFlowUriConfig` with the two `kr-api.tomtom.com` flow URLs. Online search uses the default URLs unless step 9 needs the override.

### 7. Push the embedded style (question 4)

```bash
python3 -I .../apac_setup.py push-style --path "{style zip or folder}"
```

### 8. Restart and place the car in Korea

```bash
python3 -I .../apac_setup.py position --country kr
python3 -I .../apac_setup.py restart
```

One restart picks up the mode, the map, the keystore, the overrides and the style.

### 9. Verify

```bash
python3 -I .../apac_setup.py verify --country kr
```

Report:
- the NDS store line (map path and keystore);
- `Installed map regions` with Korea regions;
- no `Unable to create NDS store` and no `FATAL EXCEPTION`;
- `NavSdk Hybrid Map Mode: OnlineFirst`.

Then check the installed map version in the app, under **Settings → Map → Offline maps**:

```bash
python3 -I .../devsettings.py map-version {map number, e.g. 49233}
```

It should print `MAP VERSION OK`. A mismatch or `NOT FOUND` means the new map didn't load.

If **online search fails** (no results, or search errors in the log), ask question 5 and run:

```bash
python3 -I .../apac_setup.py korea-overrides --search-key-file "{key file}"
python3 -I .../apac_setup.py restart
```

Manual checks from the Korea style page, at Seoul 37.5576, 127.0794:
- subway polygons and subway exits show after zooming in;
- traffic flow shows on the map.

The subway exit information is known to be wrong: [IM-60481](https://tomtom.atlassian.net/browse/IM-60481). Don't file it again.

### 10. Optional: Cerence TTS

Same as step 9 of `setup-apac-japan`.

## Output

Tell the user:
- the version installed;
- the map, keystore and style pushed (or skipped);
- the `overrides.json` keys, with the API key masked;
- the Developer settings that were set, and any to set by hand;
- the verify lines;
- the manual checks.

## Constraints

- Ask the inputs one at a time, in the order above. Never invent paths.
- Never use Developer settings broadcasts.
- Merge into `overrides.json`, never replace it wholesale. Never print or store the search API key.
- Before replacing a map that is already on the tablet, say which map is there and get a yes.
- Don't uninstall the app.
