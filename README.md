# AromaTech Ambience for Home Assistant

Maintained by [subtlogic](https://github.com/subtlogic).

Local Bluetooth control of the **AromaTech Ambience** scent diffuser. No cloud,
no vendor account. It works through a local Bluetooth adapter or ESPHome
Bluetooth proxies.

## Simple setup and estimated oil tracking

Enter a scent name to start with an approximate **4 mg per 5 seconds of spraying**
rate. Choose a **30 / 60 / 120** bottle-size preset (60 selected by default), or
enter a custom oil amount. We use the selected size as an approximate starting
mass in grams for convenience; a bottle's volume label is not a measured mass.
You do not need a scale to get started. Weighing improves accuracy later.

Estimated usage follows the device's reported spray/pause timings and your schedule,
not the numeric level. The default rate is a rough starting point, not a validated
rate for every fragrance or diffuser. Oil remaining and days remaining are estimates.
See [Bottle setup and calibration](docs/BOTTLES.md#rates-and-weighing).

The default device view focuses on scent, bottle, oil remaining, days remaining,
refill status and connection health. Technical counters and timing sensors are
optional diagnostics, disabled by default for new entity registrations. Existing
entities keep their IDs and enabled/disabled choices; upgrades do not remove them.

See the [changelog](CHANGELOG.md) for release changes.
Take a Home Assistant backup before upgrading. Version 0.7.0 keeps the inventory
storage format unchanged: 0.6.5 can still read the saved bottles, fills and
measurements. Accounting checkpoints and unknown bottle tare remain supported.
Returning to b5 or earlier requires the matching pre-upgrade inventory backup if
new default-rate scents or unweighed bottles were created; b4 and earlier cannot read the continuous-counter fill format
at all. Redownloading older code alone is not a safe rollback. Do not delete the
integration to work around a storage error.

Unverified minute-level, multi-slot, append/delete and Always on writes are
unavailable pending physical validation. Reading these schedules remains supported.
Firmware discovery and OTA are not included.

> Not affiliated with or endorsed by AromaTech. "AromaTech" and "Ambience" are
> used only to identify the supported hardware.

<img src="https://raw.githubusercontent.com/subtlogic/ha-aromatech-ambience-public/main/examples/images/dashboard-popup.png" alt="AromaTech Ambience Bubble popup with installed bottle, oil and days remaining, refill status, connection health and Boost" width="320">

## Why a separate integration

The community
[`ha-aromatech-scent-diffuser`](https://github.com/ttrushin/ha-aromatech-scent-diffuser)
integration supports other AromaTech models, which use a different Bluetooth
protocol. The Ambience requires its own interoperability implementation.
This repository distributes the integration, user documentation and regression
tests. Research records are maintained separately; this is not a claim of
clean-room development or manufacturer approval.

## What you get

Technical timing/accounting entries below are optional diagnostic entities. Enable
them from Settings → Devices & services → this integration → Entities when needed.
Oil balance, days, scent/bottle, refill status and connection health stay enabled.

| Entity | Type | Notes |
|--------|------|-------|
| Scenting | switch | Master on/off: whether the diffuser scents at all |
| Boost | switch | Start a timed boost or end it early |
| Boost ends | sensor | Planned end time while Boost is active |
| Light | light | RGB colour, brightness, effects Warm / Cool / Flow / Off |
| Sound | switch | The unit's audible feedback |
| Intensity | number | 1–5, edits schedule slot 1 |
| Schedule enabled | switch | Enables schedule slot 1 |
| Schedule 1 Mon … 7 Sun | switch | One per weekday for slot 1; the numbers order weekdays, not slots |
| Schedule from / to | time | Minute-precision display; writes require one existing whole-hour timed slot |
| Schedule | sensor | Summary and ordered list of up to five schedules in attributes |
| Schedule 1 spray / pause duration | sensor | Device-reported timing for slot 1's intensity, in seconds |
| Estimated sprays / spray time | sensor | Fractional expected cycles and expected active seconds |
| Observed / unobserved estimation time | sensor | Accounted and unknown intervals, in seconds |
| Estimation coverage | sensor | Observed time divided by observed plus unobserved time |
| Estimated oil remaining | sensor | Active inventory balance after inventory use; legacy calibration before it |
| Active bottle / active scent | sensor | Current installation from this diffuser's inventory |
| Fill sprays | sensor | Estimated cycles attributed to the active fill, separate from lifetime totals |
| Remaining percentage | sensor | Estimated current mass relative to the fill's initial mass |
| Daily grams / days remaining | sensor | Conditional forecast from the recurring weekly schedule and reported timings |
| Refill status | sensor | Weighing/calibration needs, refill soon, low or estimated depleted |
| Acknowledge refill alert | button | Acknowledge the current alert, including while Bluetooth is offline |

Bottle management and forecasts use the local inventory. Multi-slot and minute-valued
schedules remain readable; edits to them, including intensity changes, require the AromaTech app.

Schedule edits are confirmed against a fresh report from the device and retried
up to three times. If the device still holds the old value, the action fails
with an error rather than reporting success.

The Bubble dashboard shows bottle status and includes the Boost controls.
Bottle changes and weighing live on the device's **Configure** menu. See
[examples](examples/README.md) for dashboard YAML and automation ideas.

## Installation

### HACS

1. Open **HACS** and search for **AromaTech Ambience**.
2. Open the result, download the integration, and restart Home Assistant.
3. Follow [Setup](#setup) below if this is your first installation.

AromaTech Ambience is included in the HACS default catalog. If the listing has
not appeared in your local catalog yet, you can use the fallback: HACS → ⋮ →
**Custom repositories**, add
`https://github.com/subtlogic/ha-aromatech-ambience-public` with category
**Integration**, then download it and restart Home Assistant.

**Already installed through a custom repository?** Keep your existing installation
and integration entry. Catalog inclusion does not require removing, reinstalling
or adding the diffuser again. Continue updating through HACS as usual.

### Manual

Copy `custom_components/aromatech_ambience` into your
`config/custom_components/` directory and restart Home Assistant.

## Setup

For a new diffuser, discovery appears when a Bluetooth adapter or proxy hears
it. You can also add it from **Settings → Devices & services → Add integration →
AromaTech Ambience**. If Ambience is already listed under Devices & services,
open that existing entry to use its controls or Configure options.

The Ambience advertises intermittently. If it is not found, wait a minute and
make sure it is in range of an adapter or proxy.

Setup excludes diffusers that are already configured. If you already have an
entry and no additional diffuser is found, setup explains that an integration
is already configured and directs you to **Settings → Devices & services**.
This does not report the connection health of that existing entry.

In 0.6.4 and earlier, this case used the message **“No Ambience diffuser was heard
recently”**, which could be misleading. If your existing entry is working, close
the Add integration dialog and keep using it. For a genuinely new diffuser, close
the AromaTech app, check Bluetooth adapter/proxy range, wait a minute and retry.

### Options

Open the integration's **Configure** options menu for four choices:

- **New or refilled bottle**: choose whether you refilled the installed bottle,
  installed a new one, or put back a stored bottle, then complete one form.
- **Weigh bottle**: record the current weight and an optional weight after refill,
  then choose whether to accept a suggested consumption rate.
- **Manage scents & bottles**: edit names, tare or scent defaults, archive or
  restore bottles, and confirm permanent deletions.
- **Settings**: adjust heartbeat, light compatibility, refill notifications and Boost.

Inventory changes preserve your settings without reloading the integration.
Names plus ID suffixes distinguish similarly named items. The device page also
has an **Acknowledge refill alert** button, usable while Bluetooth is offline.

**Heartbeat interval** (default 300 s, range 30–3600 s). Each poll connects,
sends a time sync, reads the device's full state and disconnects. Shorter
intervals pick up changes made in the vendor app sooner, but use one of the
proxy's connection slots more often. An ESP32 proxy has only three.

**AromaTech app light compatibility** defaults off. Open **Settings → Devices &
services → AromaTech Ambience → Configure → Settings** to enable it. On the tested setup, the
vendor app can display Off after reconnecting when a stored RGB channel or device
brightness equals 14, even though the light is on. Enable this option to replace
those outgoing values with 15. HA displays the actual reported values.
Preset commands first read fresh device state. If stored RGB contains 14, the next preset command briefly selects
Custom to correct the stored colour, then returns to the requested preset.
Off never performs that temporary Custom step. Enabling the option alone sends
no light commands; apply a light setting afterward. A failed confirmation raises
an error rather than claiming the repair succeeded. This is a workaround tested
on one device, not a vendor-app fix or gamma correction.

After enabling it, close the AromaTech app, select **Warm** at **50%** in HA,
then reopen the app to check its indicator. This sequence passed on the tested
unit. Disabling the option stops future substitutions; it does not undo colours
already stored on the diffuser.

Schedule writes require a single existing slot with whole-hour times and unequal
start/end times. The former experimental option no longer enables extended writes,
even if it remains in saved settings. Scalar controls never create a missing slot.

**Refill notifications** default to off. Optional persistent Home Assistant
notifications use thresholds of 7 days, 5 g low oil and 0 g estimated depletion.
Low-oil threshold must exceed the depleted threshold. Forecast settings apply
without a reload; changing heartbeat settings reloads the entry.
Alerts never turn scenting off automatically.

### Boost

Turn **Boost** on to apply the boost level, even if **Scenting** is off.
Boost turns Scenting on when needed. Turn Boost off to end it early. At the
end, the integration restores the saved intensity, schedule hours and
Scenting state, including turning Scenting back off if it was off before.

In **Configure → Settings**, set **Boost length (minutes)** to 5–240 minutes
in steps of 5 (default 30) and **Boost level (1–5)** to a whole level
(default 5). Changes apply to the next boost.

Starting Boost requires exactly one schedule in the AromaTech app: a timed
slot with different whole-hour start and end times. If the diffuser has two or
more schedules, delete the extras first; Boost cannot yet edit one schedule
among several. The error message names what is missing. Boost widens a same-day window when
needed, in whole hours, with the daily end time capped at 23:00 even if the
boost lasts past midnight. For a same-day window, starts at or after 23:00 in
Home Assistant's local time are refused. Existing overnight windows keep
their hours. **Schedule enabled** and weekdays stay as configured, so the
diffuser stays silent on unscheduled days or when its schedule is disabled.

Manual changes to Scenting, intensity and supported schedule hours are
overwritten at the end. A change to minute-level times or multiple slots
blocks automatic restoration of intensity and hours. If the hours changed and
either the saved or current window runs overnight, the hours stay pending.
Boost can still restore the level on a single whole-hour slot. Scenting
restoration proceeds independently.

Home Assistant saves the restore point before applying Boost. A running boost
keeps its end time across restarts. If it expires during downtime, restoration
starts on the first successful poll. If retries cannot confirm the restored
device settings, a persistent notification shows the saved and reported settings.
Home Assistant retries after successful Bluetooth connections. To retry a pending
restore immediately, call `switch.turn_off` on Boost. If a manual schedule edit
blocks recovery, restore the saved schedule in the AromaTech app.

Both Boost entities stay available during a boost or pending restoration,
even while Bluetooth is offline. **Boost ends** uses a rocket icon and
shows the planned end time while the boost is active. Its timestamp clears
when restoration starts.

If you used the 0.7.0 boost package, follow the
[migration steps](examples/README.md#migrating-from-the-070-boost-package)
before starting a built-in boost.

### Schedule actions

Actions target a loaded integration using `config_entry_id`:

- `aromatech_ambience.set_schedule`: `slot` must be 1, with exactly one schedule
  on the device. Optional fields are `start` / `end` (`HH:00`), `days_mask`
  (0–127), `enabled`, and `intensity` (1–5). Creating slots is unavailable.
- `aromatech_ambience.delete_schedule`: retained for compatibility, but returns
  an explanatory error without sending a schedule command. Use the AromaTech app.

The original and outgoing schedule must both meet the supported write shape.
An intensity or weekday edit cannot resend a minute-valued, multi-slot or
all-day schedule. Restore a single whole-hour timed schedule in the AromaTech app
before editing it here. New time windows must end after start on the same day.
Day-bit mapping remains inferred. Opaque bytes are preserved, and success requires
a fresh complete report matching the requested result, not just an acknowledgement.

### Existing Always on users

Always on writes and automatic restoration are unavailable pending hardware
validation. The legacy switch retains its ID and saved-schedule attributes for
existing installations, but On and Off return an explanatory error. It is disabled
by default for new installations. Use the AromaTech app to restore a timed schedule.
Backups are preserved and do not block supported edits after manual recovery.
The updated example has no Always on or restore buttons; replace previously
installed example YAML separately.

Automations calling the retired write operations receive errors. The integration
can still read schedules configured in the AromaTech app.

### Usage estimates and weighing

Estimated sprays are fractional expected cycles from schedules and the reported
spray/pause durations, not counted physical events. A Home Assistant timer advances
usage from the last known settings, in Home Assistant's time zone. Bluetooth
reports confirm those assumptions; missed reports do not freeze the counter.
Reload the integration after changing Home Assistant's timezone.
Power off and recognized inactive schedule windows contribute zero cycles.
Ambiguous or unsupported windows remain uncertain and overlaps are never counted
twice. Saved accounting time and assumptions permit one-time restart catch-up,
marked uncertain. Legacy stores without those assumptions start prospectively;
missing historical usage is not invented. Intensity 5 is supported using the
device's reported timing; the observed unit reports 25 seconds spraying and a
90-second pause. Timings are device-reported, not stopwatch measurements. An
HA-originated level-5 write was confirmed by an independent device poll on the
tested unit, with all other schedule fields unchanged and the original intensity
successfully restored. See the validation document for scope and limitations.

Use **New or refilled bottle** in the integration options. Pick an existing scent
or type a new name; matching names reuse the existing rate. Choose a starting
amount for a new or refilled bottle, or select a stored bottle to resume its
balance. For a refill, enter the total oil now in the bottle, including what was
left. **Scenting does not need to be off** for bottle changes, and a failed
Bluetooth refresh does not block them. Inventory actions do not change the
diffuser's power.

Use **Weigh bottle** close to taking the measurement. Enter the bottle-plus-oil
weight before refilling and, if you top up with the same scent, the weight after
refill. A known empty-bottle weight and a fresh complete Bluetooth report are
required. Tick **This fixes a wrong entry** for a correction; corrections cannot
also record a refill.

The result shows the balance before and after weighing and, when possible, a
suggested rate. Check **Use the new rate** to accept it; otherwise the rate stays
the same. The weighing and any refill are already saved, even if you close the
result screen. Suggestions are marked rough for a nominal starting amount,
untracked time or little oil used. A newer weighing prevents acceptance of an
older result. See [Bottle management](docs/BOTTLES.md) for details and history.

Lifetime counters continue across swaps. Each fill receives only newly estimated
usage while its bottle is installed. A stored partially used bottle retains its
balance. Renaming preserves identity and history; refilling creates a new fill.
The counter and bottle ledger share a checked atomic checkpoint. Existing alpha
totals are preserved on migration and are not assigned to a newly created bottle.

Bluetooth health, Last Bluetooth contact and Bluetooth confirmation age expose
whether current settings are confirmed. The heartbeat runs independently of light
commands and accounting. Stale/offline describes communication, not diffuser power.
An unexpected external settings change records an uncertain boundary rather than
inventing its timestamp; known command boundaries can produce auditable adjustments.

New scents use a provisional 0.004 g per 5 seconds. A rate changes only when you
accept a weighing suggestion or edit the scent's default in **Manage scents &
bottles**. Accepting updates the scent and the bottle's current fill when it uses
the same scent, including a new fill just started by weigh-then-refill. Editing a
scent default applies to future fills. Existing consumption is never repriced.
Reusing a scent rate and scaling it across intensity levels are assumptions.

Brief gaps can retain a bounded remaining-mass range: possible unobserved loss
is at most unknown seconds multiplied by the fill's grams-per-active-second
rate. These gaps continue estimated usage from usable assumptions, but do not
count as precise calibration coverage. Weighing is needed when loss cannot be bounded or the lower bound
crosses the low-oil threshold. Restart preserves stored bottle balances; active
bottle downtime contributes uncertainty. No mass uncertainty or refill alert
automatically stops scenting.

Daily consumption uses a seven-day average of enabled windows and current
reported spray/pause timings. Days remaining assumes that schedule continues;
it is not an exact depletion date. Missing rates/timings, unsupported windows,
or unresolved mass uncertainty can make numerical forecasts unavailable. Zero
consumption does not produce an infinite days-remaining value.

The alpha `record_bottle_weight` action remains available for legacy calibration.
Use the inventory forms/actions for a named bottle; alpha history is not silently
converted into inventory history.

## Requirements

- Home Assistant 2026.3 or newer
- A Bluetooth adapter or an ESPHome Bluetooth proxy in range of the diffuser

## Troubleshooting

**Download diagnostics** from the device page when investigating an issue. Review
the file before sharing it. It includes the last 24 Bluetooth frames sent and received, which is
usually what it takes to tell an ignored write from one that was never sent.
The device address is redacted.

Controls that need live device data show as unavailable until the first successful
poll. Restored usage totals remain readable and the refill-alert acknowledgement
button remains usable while Bluetooth is unavailable. A miss at boot is normal;
the integration retries on the next heartbeat.

## Limitations

- Tested on one Ambience unit. Other AromaTech models are not supported.
- Minute-level, multi-slot, append/delete and Always on writes remain physically
  unvalidated and are unavailable. Parsing tests do not establish device acceptance.
- The weekday bit order (bit 0 = Sunday) is inferred. Please open an issue if
  the day switches do not match the vendor app.

Firmware availability checks and OTA installation are not supported.

Ideas and reports are welcome in
[issues](https://github.com/subtlogic/ha-aromatech-ambience-public/issues).

## Development

See [validation](docs/VALIDATION.md) for setup and test commands.

Original diffuser artwork, including high-resolution icons and light/dark logos,
is bundled in `custom_components/aromatech_ambience/brand/`.

## License

MIT
