# Alex patched fork of ha-bambulab

## Scope and disclaimer

These patches were developed and tested only with Bambu Lab P1S printers
in LAN mode, on low-memory hardware (Raspberry Pi 3, 1 GB). They are not
tested on other Bambu models, in Bambu Cloud mode, or on other hardware.
Use at your own risk. No warranty, and no support is promised. Based on
the upstream project by greghesp.

Branch `alex-patches` on top of upstream `main` (greghesp/ha-bambulab).
Goal: run the Bambu Lab integration on low-memory hardware (Pi-class)
without the load patterns implicated in the 2026-12-13 coop Pi crash.
Audit: `~/workspace/bambulab-integration-audit.md` (verdict: likely major
contributor, ~70% confidence; memory pressure + state churn + reconnect
churn on a 1 GB Pi 3 with two P1S printers).

Nothing here changes entity IDs, unique IDs, or the config flow. No new
dependencies. Each patch is its own commit and can be dropped
independently (`git revert <sha>`).

## Patches

### 1. Chamber image throttle (`perf: throttle chamber image dispatch...`)
P1/A1 chamber frames arrive every 1-2 s per printer; upstream dispatched
every frame to HA. Now frames are dispatched at most every
`chamber_image_interval` seconds (entry option, default **20**), capped
at **5 s while printing**. Excess frames are dropped, not queued, so no
stale backlog. Set `chamber_image_interval: 0` for upstream behaviour.
Files: `pybambu/bambu_client.py`, `const.py`.

### 2. Update coalescing (`perf: coalesce MQTT entity refreshes...`)
Every MQTT message refreshed the full entity set; one idle printer was
measured at ~1,195 state changes/min upstream issue #992. The
coordinator now dispatches leading-edge immediately and collapses
bursts into one trailing dispatch per `update_debounce_seconds` window
(entry option, default **2.0**, 0 disables). Layer-change and timelapse
events force immediate refresh so automations stay prompt. Note: HA
itself already suppresses recorder writes for unchanged
state/attributes, so coalescing the refresh is the effective lever.
Files: `coordinator.py`, `const.py`.

### 3. Reconnect backoff (`fix: exponential reconnect backoff...`)
MQTT and chamber-image reconnects used fixed 1-5 s retries against an
off/unreachable printer, the churn behind upstream issue #783 (memory
climbs until crash). Both now back off **5 s doubling to a 300 s cap**
with +/-20% jitter, resetting on success. Chamber socket cleanup is
exception-safe and the reference is cleared, so failed connections do
not accumulate. Files: `pybambu/bambu_client.py`.

### 4. Core-entities-only mode (`feat: optional core-entities-only mode`)
Entry option `core_entities_only: true` registers only ~30 core sensors
(status, stage, progress, remaining time, layer, nozzle/bed/chamber
temps, fan speeds, AMS trays/humidity, online, HMS/print error) instead
of ~150. Default **off**; existing installs unchanged. Kept entities
retain unique IDs; turning it off and reloading restores the rest.
Control platforms (fan/switch/light/button/camera) are unaffected.
Key list: `CORE_ENTITY_KEYS` in `const.py`.
Files: `const.py`, `coordinator.py`, `sensor.py`, `binary_sensor.py`.

### 5. Recorder-friendly defaults (`perf: high-frequency diagnostics...`)
Wi-Fi signal and fan-speed sensors are
`entity_registry_enabled_default=False`: off on **new** installs only,
existing entities/IDs untouched, enable individually if wanted.
Files: `definitions.py`.

Recommended recorder config on the test Pi (adjust entity globs to the
actual printer names):

```yaml
recorder:
  exclude:
    entity_globs:
      - sensor.*_wifi_signal
      - sensor.*_fan_speed
      - image.*chamber*
    domains:
      - camera
```

## Setting the entry options

There is deliberately no new options-flow UI (keeps the fork surgical
and rebase-friendly). Options live in the config entry's `options` dict,
which the coordinator merges into the client config. Set them via
HA **Developer Tools > Actions** is not possible; use one of:

- Edit `.storage/core.config_entries` with HA stopped (back it up
  first), adding to the printer entry's `"options"`:
  `"chamber_image_interval": 20, "update_debounce_seconds": 2.0,
  "core_entities_only": true`
- Or ask Jarvis to do it over SSH with HA stopped and a backup taken.

Defaults already give patches 1-3 and 5 with no option editing;
only core-entities mode needs opting in.

## Install on the guinea-pig Pi

Manual copy (simplest, no GitHub fork needed):

```bash
# on the test Pi, HA config dir:
mkdir -p config/custom_components
cp -r ~/ha-bambulab-patched/custom_components/bambu_lab config/custom_components/
# restart HA, then add the Bambu Lab integration via UI, LAN mode
```

HACS custom repository (needs this repo pushed to a GitHub fork first):
HACS > three-dot menu > Custom repositories > add fork URL, category
Integration > install "Bambu Lab" > restart HA.

**Never install this on the coop Pi.** Test Pi only, then Dell micro /
Pi 5 class hardware if it proves out.

## Guinea-pig test plan

Setup: spare Pi, fresh HA, this fork, **one** P1S first (Tech), LAN
mode, camera enabled, core-entities mode ON for week 1. Then add
Wrecker. Then optionally full entity mode for comparison.

Monitor (SSH on test Pi):

```bash
free -m; uptime
docker stats --no-stream        # if HAOS/container; else: top -b -n1 | head
journalctl -u home-assistant --since today | grep -ci "bambu"
```

State-change rate: HA **Developer Tools > Statistics** / recorder DB:

```bash
sqlite3 config/home-assistant_v2.db \
 "SELECT COUNT(*) FROM states WHERE last_updated_ts > strftime('%s','now')-3600;"
```

Success criteria, 7 days:
- Memory flat (no upward creep >10% after day 1), no OOM, no HA restart.
- State changes/hour at idle in the hundreds, not tens of thousands.
- Print start/finish/pause/error notifications still prompt (<5 s).
- Chamber image updates ~every 20 s idle, ~5 s printing, never stale
  by more than one interval.
- Printer powered off overnight: no log spam flood, reconnects within
  ~5 min of power-on (backoff cap), memory flat while off.
- Repeat with second printer; then optionally full entity mode.

Failure = stop, capture `free -m` trend + HA log, revert the last
variable changed. Do not debug on the coop Pi.

## Rebasing on upstream

```bash
git fetch origin
git rebase origin/main alex-patches
# resolve conflicts (expected hot spots: bambu_client.py chamber/MQTT
# threads, coordinator._update_data, definitions.py sensor list)
python -m pytest tests/pybambu/test_patched_fork.py -q   # Python 3.14
```

Upstream is actively fixing load issues itself; re-check the audit
evidence at each rebase and drop patches upstream has absorbed.

## Tests

`tests/pybambu/test_patched_fork.py` covers the throttle interval and
backoff helpers. Upstream requires Python 3.14 syntax; run via uv:

```bash
uv run --no-project --python 3.14 \
  --with-requirements tests/requirements.txt \
  -- python -m pytest tests/pybambu/test_patched_fork.py -q
```

### 6. Dead-key fix for the core set (correction to patch 4)
Patch 4's `CORE_ENTITY_KEYS` listed two keys that no entity description
uses: `"tray"` and `"ams_temp"`. Tray descriptions are keyed
`tray_1`..`tray_9`, and the AMS temperature description is keyed
`"temperature"` (`"ams_temp"` is only its translation key). With
core-entities-only mode on, every AMS tray sensor and the AMS
temperature sensor were therefore silently dropped, contrary to patch
4's documented intent. This fix replaces the two dead entries with the
real keys (32 keys to 40). No behaviour changes when the mode is off,
and no entity or unique IDs change. Full investigation:
`DEAD-KEYS-INVESTIGATION.md`; patch notes: `DEAD-KEYS-PATCH-NOTES.md`.
Both carry the disclaimer at their head, which applies to this fork as
a whole. Files: `const.py`.
