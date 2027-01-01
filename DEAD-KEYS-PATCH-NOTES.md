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

# Candidate patch: core-entities-only mode drops AMS trays (key mismatch)

Status: APPLIED to this fork and published 2027-01-01, with the disclaimer above.
Not deployed to any running install by this publication; it reaches an install
only when that install's owner updates it.
Patch file: `core-entities-ams-keys.patch` (applies cleanly to the fork at
`alex-patches` 93a8b5f; verified with `git apply --check`, and the patched
`const.py` parses and yields the intended key set).

## Root cause (proven, see DEBUG-LOG.md 2026-12-28 entries)

Two layers:

1. Tech's config entry carries the fork's own option
   `core_entities_only: true` (PATCHES.md patch #4, the "core-entity diet").
   It was switched on for the first printer during the guinea-pig test week
   and never switched back; Wrecker was added afterwards without it.
   `BambuDataUpdateCoordinator.entity_enabled()` (coordinator.py:1590)
   therefore registers only descriptions whose key is in
   `CORE_ENTITY_KEYS` (const.py:112) for Tech.
2. The key list itself is defective. It contains `"tray"` and `"ams_temp"`,
   but:
   - AMS tray descriptions are generated with `key=f"tray_{display_number}"`
     (definitions.py:1436), i.e. `tray_1`..`tray_9`. No description anywhere
     in the integration uses the key `"tray"` (grep-verified).
   - The AMS temperature description is `key="temperature"` with
     `translation_key="ams_temp"` (definitions.py:1303). `"temperature"`
     appears as a description key exactly once in the integration.
   So in core-entities-only mode the AMS tray sensors and the AMS
   temperature sensor can NEVER register, even though PATCHES.md #4
   documents the core set as including "AMS trays/humidity". The gate fails
   silently: no log line, no registry entry, not even a disabled entity.

Cross-check against the live install: Tech has 37 entities, Wrecker 68, and
Tech's set is a strict subset. Every entity Tech has maps to a key in
CORE_ENTITY_KEYS; every entity it lacks (4 trays, AMS temperature, AMS
status, humidity index, nozzle size/type, total usage, print weight/length,
SD card status, and ~20 more) maps to a non-core or mismatched key. The
printer itself reports full tray data (raw pushall captured via the
integration's diagnostics download, which issues a fresh PUSH_ALL): 3 loaded
trays with type/color/name plus 1 empty tray, and the integration's parsed
model holds the same data. Printer and AMS are exonerated.

## What the patch does

`custom_components/bambu_lab/const.py` only: replaces the dead entries
`"tray"` and `"ams_temp"` in CORE_ENTITY_KEYS with the real description keys
`tray_1`..`tray_9` and `"temperature"`, with a comment explaining the
key-vs-translation-key trap. 32 keys -> 40 keys. No behavior change when
`core_entities_only` is off (the gate returns True for everything), and no
change to kept entities' unique IDs.

## What the patch does NOT do

- It does not change Tech's current state. With the option still on, Tech
  gains only the trays + AMS temperature after a reload; the rest of the
  diet still applies.
- The immediate no-code remedy for the dashboard is separate: turn
  `core_entities_only` off for Tech's entry and reload the entry; per
  PATCHES.md #4 the full entity set then registers with unchanged unique
  IDs. That is a config-entry change and waits for Alex's approval.

## Test notes

Done here (static):
- `git apply --check` passes against the production branch.
- Patched const.py parses (AST); CORE_ENTITY_KEYS extracted via AST:
  original {…, "tray", "ams_temp", …} (32) -> patched {…, tray_1..tray_9,
  "temperature", …} (40).
- Grep proof: no `key="tray"` or `key="ams_temp"` description exists;
  `key="temperature"` exists exactly once (the AMS sensor).

Suggested before deploy:
- Unit test (new): assert every key in CORE_ENTITY_KEYS matches at least
  one real entity-description key across PRINTER_SENSORS, AMS_SENSORS and
  the binary-sensor descriptions — a "no dead keys" test that would have
  caught both defects at authoring time.
- Unit test: coordinator stub with `core_entities_only: true` ->
  `entity_enabled("tray_1")` and `entity_enabled("temperature")` are True;
  `entity_enabled("total_usage")` stays False (diet still diets).
- Live check (post-approval, on the test Pi first): with core mode ON,
  reload a printer entry and confirm tray_1..4 + AMS temperature entities
  register; with core mode OFF, confirm the entity set is unchanged from
  today (regression check on Wrecker).
