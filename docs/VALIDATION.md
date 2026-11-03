# Validation

## Current candidate — 0.6.4

Timezone resolution uses HA's cached configured zone at setup. Command accounting
reuses the same tzinfo object. Tests cover setup, DST and command recalculation.

Minute-level, multi-slot, append/delete and equal-start/end Always on schedule
writes are unavailable, including indirect intensity rewrites and legacy restore
paths. Original fresh state and outgoing shape are checked; legacy opt-in settings
cannot enable these writes. Decoding and saved backups remain available. Tests use
synthetic extended frames for parsing, not as proof of hardware acceptance.

This release intentionally preserves the existing basic controls. Historical
HA-originated intensity 2↔3 changes were confirmed by independent device polls.
That does not validate every intensity value, weekday mapping or time edit.
Weekday/time-edit evidence gaps remain flagged. The level-5 candidate expands
the slider and schedule action to 1–5; the app and device-reported presets establish
support. The candidate was installed with a local 0.6.4b1 test marker. HA's
intensity number entity successfully set 2→5; a separate device refresh confirmed
level 5 with every other byte of the single-slot schedule unchanged. A subsequent
5→2 command and separate refresh confirmed exact restoration. Power and reported
presets remained unchanged. This validates the implemented write/readback path on
the tested unit, not every firmware or physical spray timing. Stopwatch timing
is not a requirement.

Light observations on one unit: fixed Custom RGB (255,137,15), with automatic
brightness changes paused, displays Custom in the app after reopening at 13%,
Off at 14%, and Custom at 15%. Changing stored blue14 to15 also restored Warm,
Cool, Flow and Custom recognition. These observations support a value14 parsing
collision; do not generalize to every app/firmware version. HA readback matched
all 100 integer brightness steps, with smooth physical progression reported by
the operator; low-end brightness remained subjectively high. No gamma is applied.

Optional app light compatibility maps outgoing brightness/RGB14 to15 and briefly
uses Custom before a preset when stored RGB needs repair. Command-local replies
must confirm both repair and preset; tests cover failures and serialized writes.
The option was also exercised on the installed 0.6.4b1 candidate through HA's
options-flow API and light service. Enabling it left the device state and BLE
trace unchanged. Requesting Warm at 50% repaired stored RGB (255,137,14) to
(255,137,15); device readback confirmed Warm at 50%. After reopening the vendor
app, the operator confirmed Warm was selected and the physical colour was correct.
Original light settings, the disabled option and automation state were restored.
This confirms the runtime path on the tested unit; it is not a visual test of
the HA settings form or validation of every app/firmware version.

### HACS review requests

- **Event-loop timezone access:** setup resolves the configured timezone with
  `dt_util.get_time_zone`, passes the tzinfo object to the coordinator/estimator,
  and command recalculation reuses `self._zone`. No zone-name lookup is needed
  when constructing an estimator.
- **Unverified device writes:** removed the disputed write capabilities rather
  than retaining them behind an experimental option. The encoder and coordinator
  reject minute-level, multi-slot and equal-start/end writes. Append/delete,
  Always on and automatic restoration cannot send those payloads. Readback and
  saved schedules remain available. This does not claim new hardware validation
  for the removed capabilities or close the weekday/time-edit evidence gaps.

The extracted release candidate passed 264 Python tests and 23 dashboard tests.
HACS and hassfest must pass on the published commit before creating the release.
Maintainer acceptance remains a separate review decision.


Run from the repository root with Python 3.13 and Node.js 22 or newer:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install voluptuous==0.16.0
python -m unittest discover -s tests -v
node --test tests/aromatech-inventory-card.test.mjs
git diff --check
```

The tests use isolated Home Assistant stubs. Installing voluptuous enables the
native-form and service-schema tests; without it, 30 tests are skipped. A complete
run has no skips. CI installs this dependency, runs both suites, and also runs
HACS validation without ignored checks and hassfest.

Tests check encoding, conservative state parsing, schedule updates, inventory
accounting, persistence, entity behavior and the optional inventory card.
Regression fixtures contain protocol bytes required to verify interoperability.
They do not establish universal hardware acceptance. Single-slot operation has
been exercised on one Ambience. The current write restrictions and remaining
physical-validation limits are described above. Calibrating oil consumption
requires real paired weighings with sufficient recorded coverage.

Local diagnostics can contain recent BLE frames. Downloading diagnostics does
not publish a report; review it before sharing.
