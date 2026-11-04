# Changelog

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
