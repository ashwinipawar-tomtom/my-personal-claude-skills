---
name: setup-apac-korea
description: Quick setup of the connected tablet for Korea (APAC) testing on the ANA reference app. Asks only for the ANA version and the Korea embedded style, installs the local APK, pushes the style, sets the four Developer settings (online first, Embedded map style, Use Orbis Korea URL on, Geopolitical View Mode KOR) and reads each back, checks the network, restarts, puts the car in Seoul and checks the log. No onboard map, keystore or overrides.json. Use when the user says "set up Korea", "prepare the tablet for Korea / APAC KR testing", or /setup-apac-korea.
---

# setup-apac-korea

Quick Korea setup for the ANA reference app (`com.tomtom.automotive.navigation.reference`). The steps follow the user's own Korea checklist (2026-12-01), which replaced the longer onboard-map flow from Confluence:

```
Pushed map style 11.7.0-1 orbis-preview-pmd-korea-11.7.0-1.zip
Developer settings > NavSDK configuration mode > online_first + network connectivity on
Developer settings > Map style > Embedded map style (Korea)
Developer settings > Use Orbis Korea URL > Enabled
Developer settings > Geopolitical View Mode > KOR
```

That's all. Korea runs **online first on the Orbis Korea online map**, so there's **no onboard map, no keystore and no overrides.json**. Don't push any of them unless the user asks for an onboard Korea map (see the end of this file).

Background pages: [APAC Reference Hub](https://tomtom.atlassian.net/wiki/spaces/ANA/pages/2768175166), [Korea embedded map style](https://tomtom.atlassian.net/wiki/spaces/ANA/pages/764969342), test set [NAV-167056](https://tomtom.atlassian.net/browse/NAV-167056).

## Constants

| Value | Data |
|---|---|
| Device | `R52Y206FKSE` unless the user names another (pass `--serial`) |
| Helpers | `/Users/ashwini.pawar/myproject/.claude/skills/apac-common/apac_setup.py` and `devsettings.py` |
| Work folder | session scratchpad, subfolder `apac/` (never `/tmp`) |
| Test location | Seoul `37.5576, 127.0794` |

Run the helpers as `python3 -I <helper> ...` from the scratchpad `apac/` folder. It's an interactive session: say what you'll do before each step and give a one-line result after it.

## Ask only two things, one at a time (AskUserQuestion)

| # | Ask for | Candidates to offer |
|---|---|---|
| 1 | ANA version | Local APKs: `ls -t ~/Downloads/app-gosdk-*.apk ~/Downloads/APKs/app-gosdk-*.apk`. Default: the newest RC, or the version already installed. |
| 2 | Korea embedded style zip or folder | `ls -t ~/Documents/APAC ~/Documents/embedded ~/Downloads 2>/dev/null \| grep -i korea`. Default: `~/Documents/APAC/orbis-preview-pmd-korea-11.7.0-1.zip` (the user's choice on 2026-12-01). Offer "Already on the tablet, skip". |

Don't ask about a map, a keystore, overrides or Cerence.

## Steps

### 1. Check the tablet (a few seconds)

```bash
python3 -I .../apac_setup.py check --country kr
adb -s R52Y206FKSE shell "ping -c 1 -W 3 kr-api.tomtom.com >/dev/null && echo ONLINE || echo OFFLINE"
```

- Stop if there's no device.
- If the ping says **OFFLINE**, tell the user to turn on Wi-Fi or mobile data. Korea needs network connectivity (online first).
- Note any `overrides.json` that `check` lists. A leftover from an older setup can point the app at an onboard map. Tell the user, and remove it only when they say so.

### 2. Install the version (question 1)

**Never download.** Install the local APK. Skip this when that version is already installed:

```bash
adb -s R52Y206FKSE install -r "{local apk}"
# grant permissions, start the app once
```

### 3. Push the style (question 2)

```bash
python3 -I .../apac_setup.py push-style --path "{style zip or folder}"
```

Then compare the file counts, local against `files/maps/styles` on the tablet. They must match (530 files for 11.7.0-1).

### 4. Developer settings: four settings, each read back

```bash
python3 -I .../devsettings.py choice "configuration mode" "NavSDK configuration mode" "online first"
python3 -I .../devsettings.py choice "style" "Map style" "Embedded"
python3 -I .../devsettings.py toggle "Orbis Korea" "Use Orbis Korea URL" on
python3 -I .../devsettings.py choice "Geopolitical" "Geopolitical View Mode" "(KOR)"
```

- `toggle` reads the switch back after tapping. Trust only a line that says `(read back from screen)`. On 2026-12-01 an older version wrongly said "on".
- For Geopolitical View Mode, `choice` scrolls the long country list to **South Korea (KOR)**.
- Then confirm each value with `devsettings.py read "<filter>"`:
  - `online first`
  - `Embedded map style`
  - `toggle … checked=True`
  - `South Korea (KOR)`
- On `NOT FOUND`, tell the user exactly what to tap. Never use broadcasts.
- Don't set anything else. Renderer and marker settings are the defaults.

### 5. Restart and place the car in Seoul

```bash
python3 -I .../apac_setup.py position --country kr
python3 -I .../apac_setup.py restart
```

### 6. Check the log

Read the app's log (`adb logcat -d --pid=<pid>`) and report:

| Expect | Log line |
|---|---|
| online first | `OnlineFirstFeature … true`, `navigationDataMode=ONLINE_FIRST` |
| Korea geopolitical view | `NavSdkInitializationEvent(… geopoliticalView=KOR …)` |
| Orbis Korea online map | tile sources on `kr-api.tomtom.com/maps/orbis/map-display/...`, `/traffic/tile/flow/...`, `/traffic/tile/incidents/...` |
| embedded style | `Local assets store path: …/files/maps/styles`, `settings.MapStyle:Embedded map style` |
| no crash | no `FATAL EXCEPTION` |

### 7. Hand over: manual checks in Seoul

- Map tiles and labels for Seoul load (needs network).
- **Traffic:** turn on Traffic in the map options if it's off (`ShowTrafficFlowOnMap = false` in the log), then check that flow shows.
- Zoom in: subway polygons and subway exits show. The wrong subway exit info is known: [IM-60481](https://tomtom.atlassian.net/browse/IM-60481). Don't file it again.
- Search for a Korean POI. Names and borders follow the KOR view.

## Output

Tell the user:
- the version;
- the style pushed (file count);
- the four settings with the values read back;
- online or offline;
- the log lines from step 6;
- the manual checks.

## Onboard Korea map: only when the user asks

The quick flow above uses no onboard map. If the user explicitly wants one (e.g. JLR map 49233 with `NK_BUA_1.NKS`):

```bash
python3 -I .../apac_setup.py push-map --path "{map}"
python3 -I .../apac_setup.py verify-map --path "{map}"
python3 -I .../apac_setup.py push-keystore --path "{keystore}" --rename
python3 -I .../apac_setup.py korea-overrides
python3 -I .../devsettings.py map-version {map number}
```

- `verify-map` must print `MAP OK`.
- `korea-overrides` writes the Korea traffic flow URLs and always sets `mapPath {external}/maps/bundled/`. Without `mapPath`, an `onboardMap` block makes the app look in `files/maps/` and fail (`ROOT.NDS does not exists`).
- Never run two pushes at once.

## Constraints

- Ask only the version and the style. Never invent paths. Never download the APK.
- Never use Developer settings broadcasts. Read every setting back from the screen.
- No map, keystore or overrides.json in the quick flow.
- Don't uninstall the app.
