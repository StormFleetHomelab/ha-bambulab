## Disclaimer and limitation of liability

This fork and everything published with it, including the patch and the
investigation notes, are provided "as is" and "as available", without
warranty of any kind, express or implied, including but not limited to
warranties of merchantability, fitness for a particular purpose, and
non-infringement, to the fullest extent permitted by law.

This is a personal, hobbyist project, maintained for the author's own
household and shared with the community in the hope that it is useful.
It is not a commercial product. It is not affiliated with, endorsed by,
or supported by Bambu Lab, the Home Assistant project, or the upstream
ha-bambulab project and its contributors.

You are solely responsible for deciding whether to use any of this code
or follow any of these notes, and for how you implement them in your own
environment. Test in a non-production environment first, keep backups of
your Home Assistant configuration, and verify the behaviour on your own
hardware before relying on it.

To the fullest extent permitted by applicable law, the author and
contributors shall not be liable for any direct, indirect, incidental,
special, consequential, or punitive damages, or for any loss of data,
loss of use, equipment damage, or other loss, arising out of or in
connection with the use of, or the inability to use, this code or these
notes, even if advised of the possibility of such damages.

Nothing in this disclaimer limits liability that cannot lawfully be
limited. The MIT License in this repository also applies to the code
and contains its own warranty disclaimer. If this disclaimer and the
license ever conflict, the license governs the code.

---

# Debugging log: Tech's AMS tray entities missing (ha-bambulab fork)

Started: 2026-12-28. Maintained as a running record, written to be publishable
for the community (upstream issue / PR material). No LAN addresses, full
serials, tokens, or credentials appear in this log; printers are referred to
by their fleet names, Tech and Wrecker.

## Environment

- Printers: two Bambu Lab P1S, firmware 01.10.00.00 (held deliberately).
  Tech serial ends 01452, Wrecker serial ends 01802. Each has one AMS.
- Home Assistant 2026.12.3 on a dedicated Raspberry Pi (BambuPi).
- Integration: StormFleetHomelab/ha-bambulab (fork of greghesp/ha-bambulab),
  default branch `alex-patches`, running in production.

## Problem statement

Wrecker's AMS exposes full tray entities (tray 1-4 with filament type, color,
active state) and renders the integration's vector AMS card correctly.
Tech's AMS device exposes NO tray entities at all: the AMS device exists in
the device registry but has zero entities in states and in the entity
registry. Printer-level AMS readings for Tech do exist (AMS humidity 9%,
AMS active state, external spool), so the AMS is connected and reporting
something. Without tray entities, no tray display is possible for Tech.

Related observations in this integration build (both printers):
- All fan-speed sensors exist but are `disabled_by: integration`
  (aux, chamber, cooling, heatbreak, both printers).
- No button entities exist at all (no pause/resume/stop), enabled or
  disabled, anywhere in the registry.
- Tray `remain` reports -1 with `remain_enabled: false` even on Wrecker's
  working trays.

## Dashboard-phase findings (context, already resolved)

- The Lovelace card type `custom:ha-bambulab-vector-ams-card` does not
  exist; the registered card is `custom:ha-bambulab-ams-card` with
  `style: vector`. (Dashboard authoring error on our side, not an
  integration bug; recorded here so nobody chases it upstream.)

## Ground rules for this investigation

- Printer contact is read-only status pulls (MQTT pushall) unless a fix
  requires otherwise and Alex approves it first.
- No changes to the live BambuPi install (no integration reload, no code
  deploy, no config-entry changes) without Alex's review.
- Every step, including dead ends, gets logged with its evidence.

## Investigation

### 2026-12-28 — Fresh registry pull: the gap is bigger than trays

Pulled a fresh entity/device registry snapshot from BambuPi. Tech's AMS
device holds exactly two entities (AMS active, AMS humidity). No tray
entities for Tech exist anywhere in the registry — none enabled, none
disabled, none orphaned. Wrecker's AMS device holds nine entities including
trays 1-4. Across the whole registry Tech has 37 entities to Wrecker's 68,
and Tech's set is a strict subset of Wrecker's: Tech is also missing AMS
temperature, AMS status, humidity index, nozzle size/type, total usage,
print weight/length, SD card status, and about twenty more. A missing-trays
problem does not explain a missing-everything pattern; whatever gates this
operates on whole families of entities at once.

### 2026-12-28 — Raw printer report: the printer is innocent

The decisive question was whether Tech's printer even reports tray data.
Method note (dead end first): the standalone MQTT status script reads the
printer's LAN access code from an environment variable, and the code is
deliberately not stored anywhere in this fleet, so that path was not
available. The integration's own diagnostics download turned out to be the
better route anyway: downloading it makes the integration issue a fresh
pushall request and returns the raw report it received (with serials and
the access code redacted by the integration itself).

Tech's raw report, captured live: AMS unit present, four tray slots
reported — slot 1 PETG-CF (blue), slot 2 PLA (yellow), slot 3 PLA (black),
slot 4 empty — plus tray_now/tray_tar fields and an external spool. The
get_version response lists the AMS module at the same firmware as
Wrecker's AMS. The integration's parsed device model holds the identical
tray list with resolved filament names. Conclusion: the printer reports
full tray data and the integration receives and parses it. The fault is
downstream of parsing, in entity registration. Case (a): integration-side.

### 2026-12-28 — Config-entry comparison: one option differs

Compared the two printers' config entries (from the same diagnostics
downloads, secrets redacted). They are near-identical except for one key:
Tech's entry options carry `core_entities_only: true`. Wrecker's entry does
not carry the option at all (the code default is off). This is the fork's
own "core-entity diet" patch (PATCHES.md #4): when on, only a whitelist of
~30 core entity keys registers. PATCHES.md's own install/test plan records
that the mode was switched on for the first printer during the guinea-pig
week, with the second printer added afterwards — and it was simply never
switched back. That explains the subset pattern exactly.

### 2026-12-28 — Code path: the whitelist has dead keys

The gate is `BambuDataUpdateCoordinator.entity_enabled()` in
coordinator.py (line 1590): with the option on, a sensor or binary sensor
registers only if its entity-description key is in `CORE_ENTITY_KEYS`
(const.py, line 112). The call sites are sensor.py (AMS loop ~line 149,
printer loop ~line 163) and binary_sensor.py. Control platforms are not
gated, which is why Tech's chamber light works.

Cross-checking the whitelist against the actual description keys exposes a
second, independent defect. The whitelist's AMS section lists `"tray"` and
`"ams_temp"`, presumably intending to keep the tray sensors and the AMS
temperature in core mode (PATCHES.md #4 describes the core set as including
"AMS trays/humidity"). But:

- AMS tray descriptions are generated with `key=f"tray_{display_number}"`
  (definitions.py, line 1436) — the real keys are `tray_1` through
  `tray_9`. No description anywhere in the integration uses the key
  `"tray"` (grep-verified).
- The AMS temperature description is `key="temperature"` with
  `translation_key="ams_temp"` (definitions.py, line 1303). `"ams_temp"` is
  a translation key, not a description key; `"temperature"` appears as a
  description key exactly once in the integration.

So even in core mode — where trays were supposed to survive — the tray
sensors and the AMS temperature sensor can never register. The gate fails
silently: no log line, no registry entry, not even a disabled entity to
hint at what happened. Every other member of the pattern checks out too:
everything Tech has (humidity, active AMS, active tray, temps, stage,
progress, layers, times, speed) maps to a whitelist key that matches a real
description key; everything Tech lacks maps to a non-core or mismatched
key, with zero exceptions across ~30 entities.

### 2026-12-28 — Conclusion and remedies (nothing applied)

Root cause, two layers:

1. Tech's entry is in core-entities-only mode — a deliberate test setting
   from the guinea-pig week that was never turned off. This alone explains
   most of the missing entities.
2. The mode's whitelist contains two dead keys (`"tray"`, `"ams_temp"`),
   so the AMS trays and AMS temperature are dropped even against the
   mode's documented intent. This is a genuine defect in the fork's patch.

Remedies, both awaiting the maintainer's review (per the ground rules,
nothing was changed on the live install):

- No-code: turn `core_entities_only` off for Tech's entry and reload the
  entry. Per PATCHES.md #4 the full entity set then registers with
  unchanged unique IDs. This alone restores Tech's trays.
- Code: candidate patch drafted alongside this log
  (`core-entities-ams-keys.patch`, notes in `PATCH-NOTES.md`): replaces
  the dead keys with `tray_1`..`tray_9` and `"temperature"`. Verified to
  apply cleanly; not deployed. A "no dead keys" unit test (every whitelist
  entry must match a real description key) would have caught this at
  authoring time and is proposed in the notes.

### 2026-12-28 — Remedy attempt: the option cannot be flipped via supported APIs

With approval given to turn `core_entities_only` off for Tech's entry and
reload it, the no-code remedy was attempted API-first — and hit a wall
that is itself a finding about the fork's design. No supported Home
Assistant API path can remove the option safely:

- The websocket `config_entries/get` command does not return entry
  `data`/`options` at all (verified live), so the current options cannot
  be read back through the API.
- `config_entries/update` replaces the options dict wholesale. The only
  other source of the current options is the integration's diagnostics
  download, which redacts the printer's LAN access code. Writing options
  back from any reconstructable source would therefore replace the real
  access code with the redaction placeholder (or drop it), and the
  printer connection would fail on reload. Unsafe, not attempted.
- The fork's options flow cannot remove the key either. By design
  (PATCHES.md) there is no UI for this option, and every finish path in
  the options flow starts from a copy of the current options and
  overwrites only its own keys (config_flow.py, five call sites) — the
  option survives untouched. The LAN step additionally requires the
  access code to complete its connection test.
- The integration registers no update listener (the registration in
  `async_setup_entry` is commented out), so even a successful options
  change would still need an explicit entry reload — that part is
  available as a supported command and is not the blocker.

PATCHES.md's own documented way to set these options is editing
`.storage/core.config_entries` with Home Assistant stopped. That remains
the only route that does not need the access code in hand; it was not
used here because this session's ground rules were amended to
API-only changes (no storage edits, no HA restart) for this step. Two
viable paths are with the maintainer for a decision: (1) supply the LAN
access code for one in-memory use, after which `config_entries/update`
(full options minus the one key) plus `config_entries/reload` does the
whole job over supported APIs; or (2) approve the documented
stopped-HA storage edit with a backup first. Nothing on the live
install was changed by this attempt: the only calls made were reads.

### 2026-12-28 — Dashboard side (same session, for completeness)

Two Lovelace defects from the dashboard build were diagnosed and fixed the
same morning, recorded here because both looked like integration errors at
first glance: (1) markdown cards with empty content throw a configuration
error in the frontend — the hero-centering spacer cards used `content: ""`
and rendered as pink error boxes; spacers now carry a non-breaking space.
(2) A gauge card with severity bands ending in red paints a finished
(100%) print red; the band is now green across the range. Both were
dashboard authoring issues, not integration bugs. Follow-up the same
morning: the live camera card also rendered at full view width; it now
sits in the same centered grid structure as the hero (roughly a third of
the view width) with a more-info tap action for full-size on demand.

### 2026-12-28 — Remedy applied: Path B (stopped-HA storage edit)

The maintainer chose the fork's documented route (PATCHES.md, "Setting
the entry options"): edit `.storage/core.config_entries` with Home
Assistant stopped. Executed end to end the same morning:

- Route: the Terminal & SSH add-on on the HA host (the `ha` CLI talks to
  the Supervisor). Core was stopped with `ha core stop` — Core only, no
  host reboot — and confirmed down (web port unreachable) before any file
  was touched.
- Backups first: a timestamped copy of `core.config_entries` beside the
  original in `.storage`, plus a second copy pulled off-box into the
  investigation workspace.
- The edit itself was made with a JSON tool (jq), never by hand: remove
  the single key `core_entities_only` from the options of Tech's entry
  (serial tail 01452) only. The edited candidate was validated BEFORE it
  was installed: it parses; a structural diff against the backup shows
  exactly one entry differing out of 17, exactly one key removed (17
  option keys down to 16), no keys added, every remaining option value —
  including the LAN access code — byte-identical, the entry's `data`
  block untouched, and Wrecker's entry (serial tail 01802) deep-equal to
  the backup. The installed file's checksum matches the validated
  candidate.
- `ha core start`; Core answered on its web port again within the first
  poll. Both Bambu Lab entries came up `loaded`.

Result, verified from a fresh states + registry pull:

- Tech's registry entities: 37 → 68, exactly matching Wrecker's 68.
  All 37 pre-existing entities kept their IDs; 31 new ones registered.
  Wrecker's 68 are unchanged (identical entity ID set), and total states
  across the instance rose 133 → 164.
- Tech's AMS trays are live with the real data the raw report promised:
  tray 1 Generic PETG-CF (blue), tray 2 "SUNLU PLA+ 2.0" (yellow),
  tray 3 "SUNLU PLA+" (black), tray 4 Empty. AMS temperature (30.7 °C at
  check time), AMS status, nozzle size/type (0.4 mm, hardened steel),
  total usage hours, print weight and SD card status all present. Both
  chamber cameras streaming; both printers reporting live values.

Dashboard parity followed in the same session (the dashboard's config
backup was taken first): Tech's view now carries the same structure as
Wrecker's — the fork's vector AMS card bound to Tech's AMS device, the
slim AMS-details card, the AMS temperature chip in the hero beside the
humidity chip, and the Nozzle / Print stage / Total usage tile row in
place of the Ends/Started stand-ins. The saved configuration round-trips
identically, every referenced entity exists, and the pre-existing Map
dashboard is unchanged.

Closing note for readers: the storage edit was safe here because it was
done stopped, backed up twice, machine-validated before install, and the
diff was provably one key in one entry. The deeper lesson stands from the
previous entry: an option that can only be changed this way — and whose
current value cannot even be read back through any supported API — is a
design smell worth fixing in the fork (an options-flow toggle, or at
minimum an update listener). The dead-key patch in PATCH-NOTES.md remains
worth applying on its own merits: with it, core mode would at least keep
the trays and AMS temperature its documentation promises.

## Cloud task list probe: blocked before the first call (2026-12-28)

Follow-up question from the same day: Alex queues jobs in Bambu Handy
(Tech showed two jobs queued behind a finished print, live at the time),
and the local printer report provably contains none of it (see the live
test earlier in this log). The one remaining route was Bambu Cloud's
account task list, which this fork already calls for current-task
metadata (`BambuCloud.get_tasklist()`, the `my/tasks` endpoint). Alex
approved a read-only probe while the queue existed.

The probe never made a call, because the credential it needs does not
exist on this system:

- Both printer entries store their cloud fields in their options, and
  all of them are empty: `email` "", `username` "", `auth_token` "",
  `region` "". The entries run with `local_mqtt: true`. The integration
  on this instance is simply not signed in to Bambu Cloud, and never
  has been.
- The integration never stores the account password; `login()` trades
  the password (or an email/SMS verification code) for a token at
  sign-in time and only the token is kept. There is no token to find.
- No MakerWorld or filament-inventory entry — the entry types that do
  hold cloud credentials in their data — exists on the instance
  (17 config entries; the two `bambu_lab` ones are the printers).

So the probe stopped at the credential check, exactly as scoped: no
password was requested, no verification-code or password login was
improvised, and zero cloud calls were made. The redacted probe record
is in `cloud-tasklist-probe-20261228.json` alongside this log.

What would settle the question, for whoever picks this up: sign the
integration into Bambu Cloud once, through its own options flow (the
fork's log hint points there), then re-run `get_tasklist()` while a
Handy queue exists and compare against the printer's local report. The
response shape is documented in `pybambu/bambu_cloud.py`
(`{total, hits[]}`, each hit carrying `status`, `deviceId`, `title`,
`plateIndex`/`plateName`, `startTime`/`endTime`, `cover`), and
`models.py` already treats statuses 2 and 3 as ended; which status, if
any, marks a queued plate is the one fact a live response still owes.

Design note worth stating plainly: a cloud queue sensor is not just
fork work. It would permanently depend on this integration being
signed in to Bambu Cloud, which is a posture change for an install
that currently runs LAN-only by choice. The printers themselves are
cloud-connected (that is how Handy queues to them); the Home Assistant
integration deliberately is not.

## Cloud probe, second run: signed in, and the queue is not in the task list (2026-12-28)

Same day, follow-up to the blocked probe above. The owner signed Tech's
entry into Bambu Cloud through the integration's own options flow,
keeping "connect directly to printer mqtt" on, and the probe was re-run
while the same two Handy-queued jobs were still waiting.

Sign-in verification, from the stored config after the save:

- Tech's entry now holds a real `auth_token` (144 characters), with
  `region`, `email` and `username` populated. `local_mqtt` is still
  true, and the LAN access code is byte-identical to before (verified
  by hash, never printed).
- The option key set is unchanged apart from the `core_entities_only`
  removal from the earlier fix, which predates the sign-in. Wrecker's
  entry is untouched and still unsigned-in.
- Live state afterwards: entry loaded, 68 registry entities on each
  printer, Tech's MQTT connection mode still reads Local, both printers
  reporting normally. One caveat that does not affect the result: this
  fork's update listener is commented out, so whether the already
  running coordinator picked the new options up in memory cannot be
  told from outside. The probe reads the stored token directly.

Probe method: the fork's own `BambuCloud` (the deployed build,
checksum-verified identical to this checkout), using the stored
credentials in memory only. `get_tasklist()` once, then
`get_tasklist_for_printer()` for both printers, then a full scan of the
same endpoint with offset pagination to cover every record on the
account. Read-only throughout; no errors, no rate limiting. (Local
reproduction note: the instance runs Python 3.14 and `pybambu/utils.py`
uses the 3.14-only `except A, B:` syntax; for the off-box run that one
line was rewritten in memory to the identical parenthesized form.
Nothing on any system was modified.)

Results:

- The account holds 247 task records; the endpoint returns them 20 to
  a page, newest first. Tech's newest record is the finished Airpod
  case plate, status 2, with start and end times — matching the
  printer's own report exactly.
- Across all 247 records, the only statuses present are 2 (215
  records) and 3 (32 records) — precisely the pair this fork's
  `models.py` already defines as ended. Every record has both a start
  time and an end time. Not one record represents a print that has not
  started.
- The two plates queued in Bambu Handy appear nowhere in the list.

Verdict: the cloud task list is a print-history API. A task record is
created when a print runs, not when it is queued, so there is no
"queued" status to read — the queue cannot be surfaced from this
endpoint, by this integration or any other. Combined with the earlier
live test (the printer's local report is equally silent, queue
counters at zero with a live queue), the Handy queue lives in a
separate Bambu cloud service that neither the local MQTT report nor
any endpoint this fork implements — tasks, projects, device list —
exposes. The redacted probe record is in
`cloud-tasklist-probe-20261228.json` alongside this log; it supersedes
the blocked-run record of the same name.

## Entry reload after the cloud sign-in (2026-12-28)

With the sign-in stored, Tech's entry was reloaded so the running
coordinator would pick up the new options (this fork registers no
update listener). One API finding along the way: on Home Assistant
2026.12.3 the websocket command `config_entries/reload` answers
`unknown_command`; the supported route is the REST endpoint
`POST /api/config/config_entries/entry/<id>/reload`, which returned
200. (The websocket `config_entries/get` likewise returns no
`data`/`options` on this build, as noted earlier in this log.)

Reload behaviour, verified from before/after snapshots: the entry
returned to `loaded`, the printer went briefly unavailable during the
reload and was back online within about ten seconds, and nothing else
moved. Registry counts are unchanged (68 entities per printer, 164
states total), Tech's MQTT connection mode still reads Local, and the
print state is untouched (finished print, 100%). Wrecker's entry was
not reloaded and shows no change. The only unavailable entity on
either printer remains the print-snapshot image, as before.

Cloud-session evidence, stated at the strength the data supports:
Tech's cover and pick image entities were re-stamped at the reload
minute, while Wrecker's kept their earlier timestamps — the reload
re-ran setup for Tech and re-applied the finished print's data. No
integration errors or warnings were logged at or after the reload
(the recent bambu log entries all predate it and belong to the
sign-in flow, including a 400 from the first sign-in attempt). No new
cache files appeared on disk. The integration logs its cloud fetches
at debug level, which is not enabled, so no log line directly proves
an authenticated cloud call; the full enrichment path (cloud task
match at print start) can only be exercised by the next cloud print,
and until one runs, "signed in and reloaded cleanly, enrichment
armed" is the accurate status.

## Soak complete and patch decision due (2027-01-01)

The 3 to 4 day soak the maintainer asked for on 2026-12-28 is over.
A read-only health check of BambuPi was run before the reminder was
sent (no changes were made to the live install):

- Both Bambu Lab entries report `loaded`, with 68 registry entities
  each — Tech (serial tail 01452) still at the full set it gained
  when `core_entities_only` was removed, Wrecker (serial tail 01802)
  unchanged at 68.
- Tech's AMS tray entities are present with real data: tray 1 Generic
  PETG-CF, tray 2 SUNLU PLA+ 2.0, tray 3 SUNLU PLA+, tray 4 SUNLU PLA+
  (tray 4 was empty at the fix; it has since been loaded, which is
  itself evidence the tray reporting is live). AMS temperature
  31.7 °C and humidity 12% are present.
- Wrecker's trays are likewise live with real data, AMS temperature
  30.5 °C and humidity 15%. Both printers report online, print status
  finished. The only unavailable entity on either printer remains
  the print-snapshot image, as before; the gcode filename sensor
  reads unknown on both, symmetrically, with no print running.

Soak outcome: the fixed setup held for the full period with no
regression. The dead-keys patch
(`core-entities-ams-keys.patch`, notes in `PATCH-NOTES.md`) remains
drafted, review-ready, and NOT applied, committed, pushed, or
published. The decision is now with the maintainer: apply the patch
to the fork (and whether to publish it with this write-up), keep
holding, or drop it.
