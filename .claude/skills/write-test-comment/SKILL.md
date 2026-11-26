---
name: write-test-comment
description: >
  Adds a structured sanity test summary comment to a given ANA RC validation Epic in Jira NAV.
  Trigger: the user says something like "write my test comment" or "write my Test comment" and
  gives an Epic link, key or RC version. Pulls the build details (App/NavSDK version) and NavSDK
  configuration from the Epic, adds a fixed Tested checklist (Sanity tests, Backported fixes, ANA
  scenario — "ANA + VIL scenario" for 0.10 and older), a sanity test case table built from the
  desk sanity AgileTest execution, a backported fixes table built from the Epic's evidence table,
  every NAV bug the user personally reported against that RC's Affects Version (with Priority and
  Severity) under "Issues Reported", and a blank "Go/No-Go Recommendation" line for the user to
  fill in by hand. Posts the comment directly on the Epic, or updates the skill's own earlier
  comment while keeping the user's hand edits; no draft/confirm step.
---

# write-test-comment

Post a structured sanity test summary comment on an **ANA RC validation Epic** in the Jira **NAV** project (the Epics created by the `create-ana-rc-validation-ticket` skill).

The format is modeled on the user's rc09 comment ([NAV-212568, comment 13039888](https://tomtom.atlassian.net/browse/NAV-212568?focusedCommentId=13039888)). The user asked for this format on 2026-11-26.

## Prerequisites

- Atlassian MCP must be authenticated. If not, ask the user to run `/mcp` and select **"claude.ai Atlassian"**.
- AgileTest API credentials in `~/.agiletest/credentials` (`AGILETEST_CLIENT_ID`, `AGILETEST_CLIENT_SECRET`). If the file is missing or the API fails, still post the comment, but write the sanity table's results as "Not read" and tell the user.

## Inputs

| Input | Example | Notes |
|---|---|---|
| `epic_link` | `https://tomtom.atlassian.net/browse/NAV-205630`, `NAV-205630` or `0.13.0-rc10` | **Required.** The Epic to comment on. For an RC version, find the Epic with JQL `project = NAV AND issuetype = Epic AND summary ~ "\"ANA RC {version} validation\""`. Ask for it if not given. |

There is no other required input. Everything else is derived from the Epic, its children, its comments, AgileTest or Jira.

---

## Step 1 — Parse the Epic key

Accept a full URL (`https://tomtom.atlassian.net/browse/NAV-XXXXXX`), a bare key (`NAV-XXXXXX`) or an RC version (see Inputs). Extract the key.

---

## Step 2 — Fetch the Epic and extract build details

Use `getJiraIssue` with `cloudId: tomtom.atlassian.net`, `issueIdOrKey: {epic_key}`, fields `["summary", "description", "issuelinks"]` (`fieldsByKeys: true`).

Extract:

- **`navapp_version`** from the Epic's `summary`: the pattern `ANA RC {version} validation` or `ANA {version} validation`. The version looks like `X.Y.Z-rcNN` or `X.Y.Z`.
- **`navsdk_version`** from the `description`: the line matching `NavSDK : {version}` (second line of the "testing should be performed from the RC Branch" block).
- **`configuration`** from the `description`: the item(s) under `NavSDK combinations:` (e.g. `Orbis + Daichi + online_first`). Join several with `, `.
- **`fixes_table`**: the NavApp fixes table rows that have a **Backported ticket**. For each, keep the Ticket, the Backported ticket and the Comments cell (it holds the `<QA>` tag, e.g. `**<QA> Ashwini** Done`, `**<QA> NA**`, `**<QA> APAC → Joy Salem**`).

If `navapp_version` or `navsdk_version` cannot be parsed, tell the user which one failed and ask for it. Do not guess. If `configuration` is missing, leave that line out.

---

## Step 3 — Find issues the user reported against this version

Construct `affects_version = "ana/{navapp_version}"`.

Use `searchJiraIssuesUsingJql` with `cloudId: tomtom.atlassian.net`:

```
project = NAV AND issuetype = Bug AND affectedVersion = "ana/{navapp_version}" AND reporter = "712020:1c9e3001-3ab7-410a-b27f-56bdaef3627a" ORDER BY key ASC
```

with `fields: ["summary", "priority", "customfield_10140"]`.

For each returned issue, record:

- `key`
- `summary` → `fields.summary`
- `priority` → `fields.priority.name` (Blocker/Urgent/High/Medium/Low)
- `severity` → `customfield_10140` value (Critical (A) / Major (B) / Minor (C) / Safety / Blocks Feature Rollout). If unset, use `Not set`.

**Never substitute one field for the other**: `priority` and `customfield_10140` (Severity) are always reported separately, exactly as stored on the ticket.

If the query returns zero results, the Issues Reported section will read `No issues reported`.

---

## Step 3a — Handle NAV bugs converted to another project (e.g. GOSDK)

A NAV bug can get moved/converted to a different project by triage (e.g. a NavSDK-side crash filed in NAV gets moved to GOSDK). When that happens:

- Fetching the **original NAV key** (e.g. `NAV-205763`) auto-redirects and returns the issue under its **new key and project** (e.g. `GOSDK-220568`). Jira keeps this redirect permanently.
- The move typically **clears the Affects Version field**, so the moved issue drops out of the Step 3 JQL (which is scoped to `project = NAV`) even though it's still a real bug against this RC.

If the user names a specific ticket (old or new key) that should be reflected but isn't showing up in the Step 3 results, or a ticket turns out to have moved when fetched:

1. Fetch it directly with `getJiraIssue` and note whichever key/project it now resolves to.
2. Work out the correct "Affects Version" value **for its current project's naming scheme**, using the same RC build this comment is for:
   - NAV project → `ana/{navapp_version}`
   - GOSDK project → `navsdk-android/{navsdk_version}`
   - Other projects: ask the user for the right version-naming convention rather than guessing.
3. Resolve that version's id (e.g. via `searchJiraIssuesUsingJql` against a ticket already carrying that fixVersion) and, if the issue's `versions` field is empty, set it with `editJiraIssue` (`fields: {"versions": [{"id": "<resolved_id>"}]}`) so the ticket stays discoverable for this RC.
4. Include it in the Issues Reported list like any other issue, using its **current** key and priority/severity.

This is a repair-on-mention step, not a background scan: only act on tickets the user points out or that you already know were filed against this RC (e.g. earlier in the same conversation).

---

## Step 3b — Read the desk sanity results from AgileTest

1. Find the desk sanity Test Execution under the Epic:

   ```
   parent = {epic_key} AND issuetype = "Test Execution" AND assignee = "712020:1c9e3001-3ab7-410a-b27f-56bdaef3627a" AND summary !~ "APAC" ORDER BY key ASC
   ```

   Use the first result: its `key` (`sanity_exec_key`, e.g. `NAV-213080`) and numeric Jira `id`. If none is found, write the Sanity tests line without "Test cases in …", leave out the sanity table, and tell the user.

2. Read its results through the AgileTest API (Atlassian MCP can't see them). Run this with `python3 -I` from the scratchpad:
   - Auth: `POST https://agiletest.atlas.devsamurai.com/api/apikeys/authenticate` with `{clientId, clientSecret}` from `~/.agiletest/credentials` → token. Send `Authorization: JWT <token>` on every other call.
   - `POST /ds/test-executions/issue/bulk` with `{"projectId": "10120", "testExecutionIssueIds": ["<jira id>"]}` → the execution's AgileTest `id`.
   - `GET /ds/test-executions/{id}/test-cases?projectId=10120` → one entry per test case, with `issueId` and `testExecutionItems` (`id` = run id, `result` = status id).
   - For a case that is not Pass, read its run comments: `GET /ds/test-execution-items/{runId}/comments?projectId=10120`.
   - Status ids: 30115 To Do, 30116 Pass, 30117 Fail, 30118 Blocked, 30119 Query, 30120 Skipped, 30121 Retest.
3. Resolve the case `issueId`s to keys with JQL `id in (...)`.

Map each case to its row. The desk sanity cases have fixed text:

| Case | Functional Area | Test Scenario/Steps | Expected Outcome |
|---|---|---|---|
| NAV-197431 | DX UI | Better Route Proposal, Average Speed Zone, Safety Camera, map reset after ending route, camera on arrival, EV range visualisation, user consent (telemetry) | BRP shown in UEP and recalculates. ASZ and speed-camera markers and events shown. Map restores to default after ending. Destination panel on arrival. EV range drawn. Consent controls camera and feedback |
| NAV-197419 | Search | Search bar and shortcut strip, extended search, category search, persistent POIs, Home/Work, Recents, start guidance from Recents, Favourites panel | Panels, results and map markers shown correctly. Home/Work saved. Guidance starts from Recents. Favourites can be edited and deleted |
| NAV-197416 | E2E | Launch MiniApp, HUD and Cluster. Change Day/Night theme (dev settings / system settings) | Each display launches with the correct elements. The theme switches across the whole app |
| NAV-197409 | Map Experience | Pan and recenter, Report Camera, Sounds, current street, charging stations, instruction arrows, 3D buildings, Driving View, Satellite, Traffic, weather, Settings panel | Each control and layer works and shows its default state as specified |
| NAV-180938 | Routing | Plan a route, LPP, Drive, add a stop, alternative routes, route preferences, route overview, NIP and turn-by-turn, UEP, ETA panel, end route | Route planned and guided correctly. All panels show the correct info. No crash |

For any other case, use its summary without the `Sanity Test - ` prefix as the Functional Area, and a one-line summary of its AgileTest steps (`GET /ds/test-cases/{caseId}/steps?projectId=10120`; map issue id → case id with `POST /ds/test-cases/issue/bulk`) for the scenario and expected outcome.

**Actual Outcome:** Pass → `✅`. Fail → `❌`. Blocked → `Blocked`. To Do or Skipped → `Not Covered`. Query or Retest → the status name.

**Ticket ID / Comment:** the run comment if there is one. For a Fail with no run comment, write `Marked Fail in AgileTest; no failure note in the run` and tell the user, so they can add the reason. Never guess which bug caused a failure.

Count the results for the table heading, e.g. `4 Pass, 1 Fail`. List only the statuses that occur.

---

## Step 3c — Build the backported fixes results

Source of truth: the user's **evidence table** comment on the Epic (a `Ticket | Evidence | Comments` table, written during testing). Read the Epic's comments with `listJiraIssueComments` (`responseContentFormat: html`) and find it.

One row per backported fix from `fixes_table`, in the Epic's order:

- **Row in the evidence table:** use the verdict at the start of its Comments cell: the emoji plus the bold verdict (e.g. `✅ Verified`, `⚠️ Verified, with 2 observations`, `❌ Could not be tested due to the crash NAV-XXXXXX`). Keep it to one short sentence. Keep any bug link, and add the most important reason in a few words when the verdict is not a plain ✅.
- **`<QA> NA` in the Epic:** don't give it its own row. Put all of these in one last row, `{ticket}/{backport short number}, …`, with an empty Backport cell and `N/A` as the result.
- **`<QA> APAC → {name}` in the Epic:** `APAC specific. Covered by {first name}'s {country} sanity test`. The country comes from the APAC Test Execution summary, e.g. `[APAC] JP` → Japan, `KR` → Korea.
- **Anything else, with no evidence row:** `Not tested`. List these for the user in the output.

Above the table, write `Backported fixes` in bold, followed by `(evidence and log lines in the evidence table comment on this Epic)`. Write it only when the evidence table exists.

---

## Step 4 — Build the comment

Compose the body in **HTML** (so a later edit keeps emoji and tables) in this shape:

```
<p><strong>Sanity Test Summary: ANA {navapp_version}</strong></p>
<p>Build Details : App {navapp_version} | NavSDK {navsdk_version}</p>
<p><strong>Configuration:</strong> {configuration}</p>
<p><strong>Device:</strong> Reference tablet (main display)</p>
<p>Tested :</p>
<ol>
  <li><p>Sanity tests : Done. Test cases in <a href="…/browse/{sanity_exec_key}">{sanity_exec_key}</a></p></li>
  <li><p>Backported fixes : Done</p></li>
  <li><p>{ana_line} : Done</p></li>
</ol>
<p><strong>Sanity test cases (AgileTest execution <a href="…">{sanity_exec_key}</a>): {counts}</strong></p>
<table> Functional Area | Test Scenario/Steps | Expected Outcome | Actual Outcome (Pass / Fail / Not Covered) | Ticket ID / Comment </table>
<p><strong>Backported fixes</strong> (evidence and log lines in the evidence table comment on this Epic)</p>
<table> Ticket | Backport | Result </table>
<p>Issues Reported :</p>
<ul> one <li> per issue, or <p>No issues reported</p> </ul>
<p>Go/No-Go Recommendation : </p>
```

Every ticket key is a real link: `<a href="https://tomtom.atlassian.net/browse/{key}">{key}</a>`.

Each issue bullet:

```
<li><p><a href="https://tomtom.atlassian.net/browse/{key}">{key}</a> — {summary} — Priority: {priority}, Severity: {severity}</p></li>
```

Write the summary as plain text in the bullet. A bare URL doesn't render as a link or card, so never rely on it to show the summary.

`{ana_line}` is `ANA scenario` when the release line of `navapp_version` is **0.11 or later** (the major is above 0, or the major is 0 and the minor is 11 or more), and `ANA + VIL scenario` for 0.10 and older. The user asked for this on 2026-10-29, to match the Epic description, which drops the VilTestApp from 0.11 on.

The three "Tested" lines always start with this fixed wording, in this order. Do not reword, reorder, add or remove items. If the user later says an item was *not* done, that's a manual edit, not something this skill infers.

Leave the text after `Go/No-Go Recommendation :` empty. Do not write a recommendation, a placeholder or an emoji there. That line is for the user to fill in by hand.

---

## Step 5 — Post or update the comment

Look for an earlier comment from this skill on the Epic: a comment by the user that starts with `Sanity Test Summary: ANA {navapp_version}` or with `Build Details : App {navapp_version}`.

- **None found:** add a new comment with `addOrEditJiraIssueComment` (`cloudId: tomtom.atlassian.net`, `issueIdOrKey: {epic_key}`, `contentFormat: html`).
- **Found:** update that comment (`commentId`) instead of adding a second one. Read it as HTML first and **keep the user's hand edits**: the text they changed or added on the three Tested lines (e.g. `ANA scenario : No`, `Backported fixes : Done , Attached Evidence Table below`) and everything they wrote after `Go/No-Go Recommendation :`, emoji included. The rest is rebuilt from Steps 2–4. The user asked for this on 2026-11-26 ("if i make any changes in the rows, don't override").

Post right away once Steps 2–4 succeed. Do **not** show a draft and wait for confirmation first.

---

## Step 5a — Link every reported issue under "while testing discovered"

For every issue in the Issues Reported list (Step 3 results plus any Step 3a repairs) that is **not already linked** to the Epic (check the Epic's `issuelinks` from Step 2), create a link with `executeWrite` operation `createJiraIssueLink`:

- `type`: `Bonfire testing` (inward phrase "while testing discovered")
- `inwardIssue`: the bug's key (e.g. `NAV-205766`, `GOSDK-220568`)
- `outwardIssue`: the Epic key

Skip this step if Issues Reported is empty. Don't ask for confirmation.

---

## Step 6 — Output

Report back:

```
✅ Test comment {added to | updated on} {epic_key}: {comment_url}
🔗 Linked under "while testing discovered": {key1}, {key2}, ...   (omit if nothing new was linked)
```

Then give a short summary of what's in it: the sanity counts, any case that failed without a reason (ask the user for it), the backported fixes marked `Not tested`, and which of the user's hand edits were kept. Mention that the Go/No-Go line is the user's to fill in, unless they already did.

---

## Constraints

- `cloudId` is always `tomtom.atlassian.net`. Never ask for it.
- The reporter filter is always accountId `712020:1c9e3001-3ab7-410a-b27f-56bdaef3627a` (Ashwini Manohar Pawar). Never ask for it, and never widen the query to other reporters.
- Severity comes from `customfield_10140`, priority from the standard `priority` field. Never conflate the two or infer one from the other.
- No confirmation step before posting. Post (or update), then report.
- Never fill in the Go/No-Go Recommendation line, and never overwrite what the user wrote there.
- Do not invent or reorder the three Tested checklist items.
- Never guess a test result, a failure reason or a backport verdict. Use only AgileTest, the evidence table and the Epic. Anything unknown is `Not tested`, `Not Covered` or flagged to the user.
- If `navapp_version` or `navsdk_version` can't be parsed from the Epic, stop and ask the user for the missing value.
- If a ticket the user names turns out to have moved to another project, follow Step 3a.
