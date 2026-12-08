# Changelog

## 0.8.1

- Fix Boost failing with "Device did not confirm scenting on" when Scenting
  was off. Widening the schedule to cover the boost can start Scenting by
  itself; Boost then sent a Scenting-on command that turned it back off.
  Boost now sends that command only if the diffuser still reports Scenting off.
- Explain why Boost cannot start: more than one schedule (with the count),
  minute-level times, equal start and end hours, or a schedule not fully
  read yet. Boost still needs exactly one whole-hour timed schedule.

## 0.8.0

- Add a built-in Boost switch and Boost ends timestamp sensor for each
  diffuser. Set the next boost's length and level in Configure → Settings.
  Defaults are 30 minutes and level 5.
- Turn Scenting on when needed and widen a same-day schedule window up to
  23:00. Restore the saved Scenting state, intensity and schedule hours when
  the boost ends or is stopped early, subject to the supported schedule shape.
- Save the restore point across Home Assistant restarts. If retries cannot
  confirm the restored device settings, show a persistent notification with
  the saved and reported settings and retry after successful Bluetooth connections.
- Add the Boost entities to the Bubble dashboard example and retire the
  0.7.0 boost package. See the [migration steps](examples/README.md#migrating-from-the-070-boost-package).

## 0.7.0

- Simplify Configure to four entries: New or refilled bottle, Weigh bottle,
  Manage scents & bottles, and Settings.
- Record a new bottle, a refill of the installed bottle, or a stored bottle put
  back in use with one form. Pick a scent or type a name; matching names reuse
  the existing scent and rate. Earlier fills and stored balances are preserved.
- Weigh with an optional after-refill weight to record both the old fill's
  remaining oil and the new fill's starting amount. Invalid pairs save neither
  weight. Corrections remain available within Weigh bottle.
- Replace automatic rate learning with suggestions you explicitly accept.
  Show rough notes for nominal starting amounts, untracked time and small losses.
  Closing the result screen keeps the saved weighing and leaves the rate unchanged;
  a newer weighing prevents acceptance of an older suggestion.
- Remove the Scenting-off requirement for installing or storing bottles. Bottle
  changes still settle usage and can proceed after a failed Bluetooth refresh;
  weighing continues to require a fresh complete report.
- Add an Acknowledge refill alert button on the device page, usable while
  Bluetooth is offline.
- Add `start_bottle` and `accept_rate` operations to `manage_inventory`, and an
  optional `refill_gross_g` field for `record_weight`. Existing actions remain
  available for automations.
- Keep the storage format unchanged. Version 0.6.5 can still read saved inventory;
  existing bottles, fills, measurements and consumption history are preserved.
- Make the Bubble dashboard example status-only plain YAML: bottle, oil and days
  remaining, refill status, connection health and the acknowledge button, with
  guidance pointing to the device's Configure menu. The optional management card
  (`aromatech-inventory-card.js`) is no longer shipped; an installed copy keeps
  working until you remove it. `list_inventory` also reports current rate
  suggestions.
- Show bottle oil remaining as a whole percent, and leave Weigh bottle's
  "Weight now" empty instead of pre-filled with 0.

## 0.6.5

- Clarify setup when a diffuser is already configured and no additional device
  is discovered. Guide users to their existing entry without implying it is
  connected or preventing them from adding another diffuser.
- Lead HACS installation with catalog search, retain custom repositories as a
  fallback, and explain that existing installations do not need to be added again.


## 0.6.4

- Add optional AromaTech app light compatibility: avoid value 14 in outgoing
  brightness/RGB and repair stored preset colours with confirmed Custom/preset
  commands. Disabled by default; no commands are sent when enabling the option.
- Expose intensity level 5 in the slider and schedule action. Device timing is
  reported as 25 seconds spraying / 90 seconds paused on the observed unit;
  an HA-originated level-5 write and restoration were confirmed by independent
  device polls, with other schedule fields unchanged.

- Reuse Home Assistant's cached timezone during setup and command accounting.
- Remove unverified minute-level, multi-slot, append/delete and Always on writes,
  including intensity rewrites of those schedules and automatic restoration.
- Retain existing data, entity IDs and basic controls. Legacy Always on and delete
  actions return explanatory errors; use the AromaTech app for unsupported edits.
- Remove the experimental-write option and obsolete dashboard write controls.
- Refresh upgrade guidance and example instructions for 0.6.4, identify earlier
  screenshots, and document successful live light-option acceptance and the
  resolution of both HACS review requests.

## 0.6.3

- Set the maintainer to `@subtlogic` and categorize the integration for HACS.
- Simplify public documentation and remove internal development records.
- Run all Python schema tests and the optional dashboard tests in CI.
- Preserve the bundled standard/high-resolution icons and light/dark logos.
- No device-control, inventory-format or calibration changes from 0.6.2.

## 0.6.2

- Refresh the Bubble dashboard screenshot, documentation and examples ZIP.
- No runtime changes from 0.6.1.

## 0.6.1

- Add name-only scent setup with a provisional 4 mg per 5 seconds rate,
  nominal 30/60/120 bottle presets, custom amounts and optional weighing.
- Simplify default entities and the Bubble example while preserving existing
  IDs, rates, balances and history.

## Upgrading from earlier releases

Back up Home Assistant before updating. Version 0.6.1 and later support
unknown bottle tare and default-rate records that 0.6.0b5 and earlier cannot
read. Version 0.6.0b4 and earlier also cannot read the continuous-counter fill
format. Downgrading requires the matching pre-upgrade inventory backup as well
as the older code. Do not delete the integration to resolve a storage error.

Oil amounts and remaining days are estimates. Extended schedules and Always on
remain experimental. See [bottle setup and weighing](docs/BOTTLES.md) and the
[README](README.md#limitations) for current limitations.
