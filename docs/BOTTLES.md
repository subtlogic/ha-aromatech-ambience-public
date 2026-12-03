# Bottle management

Bottle inventory belongs to one diffuser's integration entry. A scent describes
the oil; a bottle is the physical container with its own tare; a fill is one
period of oil in that bottle. Their IDs remain stable when names change. Duplicate
names are allowed: form selectors include an ID suffix.

Open **Settings → Devices & services → AromaTech Ambience → Configure**.
The menu has four entries: **New or refilled bottle**, **Weigh bottle**,
**Manage scents & bottles**, and **Settings**. Inventory changes preserve your
integration settings without reloading the integration.

<img src="../examples/images/configure-menu.png" alt="Ambience options menu: New or refilled bottle, Weigh bottle, Manage scents & bottles, Settings" width="300">

## New or refilled bottle

Choose what happened, then submit one form:

- **I refilled the installed bottle** starts a new fill on that bottle. Pick its
  scent or type a new name, then enter the **total oil now in the bottle**,
  including what was left before the refill. Earlier fills stay in history.
- **I installed a new bottle** creates and installs a bottle. Pick a scent or
  type a new name. The bottle name is optional; leaving it blank uses the scent
  name and a bottle number. Empty-bottle weight is optional too.
- **I put back a stored bottle** resumes that bottle with its retained balance
  and usage history. This choice appears only when a stored, non-archived bottle
  is available.

On first setup, the new-bottle form opens directly. A typed scent name that
matches an existing name, ignoring case and surrounding spaces, reuses that
scent and its rate. A new scent starts with the approximate default of **4 mg per
5 seconds of spraying**.

For new or refilled bottles, choose **30 / 60 / 120** (default **60**) or enter a
custom oil amount. The preset number is an approximate mass in grams, even if
the product is sold by volume. For a measured starting balance, supply a known
empty-bottle weight and a bottle-plus-oil weight. A custom oil amount or measured
weight overrides the preset; supply only one of those amounts. Leave unknown
empty weight blank; zero means a measured zero tare.

**Scenting does not need to be off.** Installing, storing or refilling a bottle
never switches the diffuser's power for you. Bottle changes attempt a refresh,
but a failed Bluetooth refresh does not block them: elapsed usage is settled
from the running estimate before the change. The entire bottle change must save
successfully; an error leaves the form open rather than claiming success.

## Weigh bottle

<img src="../examples/images/configure-weigh.png" alt="Weigh bottle form with weight now, optional weight after refill and correction fields" width="300">

The installed bottle is selected by default. Weigh close to submitting the form,
using the same cap and components each time. If the empty-bottle weight is
unknown, enter it under **Manage scents & bottles → Edit bottle** first.

Enter **Weight now: bottle plus oil (g)**. If you then top up the bottle with the
same scent, also enter **Weight after refill (g)**. Leave the second field blank
for a plain weighing. The after-refill weight must be greater than the weight
before refill; otherwise neither weight is saved. With both weights, the first
anchors the old fill's remaining oil and the second starts a new fill on the
same installed bottle. Use **New or refilled bottle** to change scent or refill
without a scale.

To fix a wrong entry, tick **This fixes a wrong entry** and optionally give a
reason. A correction keeps earlier measurements in history and cannot also
record a refill. Weighings and corrections still require a fresh complete
Bluetooth report; Scenting can be on.

The result screen shows the estimated balance before weighing, the measured
balance, and any new starting amount after a refill. When a rate suggestion is
available, it shows the current and suggested rate in mg per five seconds, plus
the percentage change. A scent with no current rate shows only the suggested
figure. Suggestions carry one or more of these notes when applicable:

- **Rough: the starting amount was a nominal size, not a weight.**
- **Rough: part of this period was not tracked.** More than 10% of the time since
  the baseline was untracked, or a restart left a gap of unknown length.
- **Rough: little oil was used, so scale error matters.** Less than 5 g was used.

Select **Use the new rate** and submit to accept it. Leave it unchecked to keep
the current rate. Closing the result screen also keeps the current rate: the
weighing and any refill are already saved. If another weighing happens while the
screen is open, accepting the old suggestion is refused.

## Manage scents & bottles

| Form | Effect |
|------|--------|
| Edit scent | Change its name, brand, notes or default rate. Renaming preserves history; rate edits apply to future fills. |
| Edit bottle | Change its name, notes or empty-bottle weight. A tare change needs a fresh weighing before remaining mass is trusted. |
| Archive or restore bottle | Hide a stored bottle from the put-back picker without deleting history; clear Archived to restore it. |
| Delete scent | Confirm permanent deletion. A scent referenced by fill history cannot be deleted. |
| Permanently delete bottle | Confirm deletion of the bottle and all its fills and weighings. This cannot be undone. |

Enter only the fields you intend to change on an edit form. The installed bottle
cannot be archived or deleted. Installing another bottle stores the previous one;
automations can also use the existing `manage_inventory` action `store_bottle`.
Archived bottles must be restored before they can be put back.

Use **Acknowledge refill alert** on the device page to acknowledge the current
alert, even while Bluetooth is offline. This does not add oil, change usage or
stop scenting. The existing `acknowledge_refill` action remains available.

## Lifetime totals versus fill usage

Existing estimated sprays and active-time counters remain lifetime totals. They
never reset on swap or rename. Fill counters receive elapsed-time usage estimates
while that bottle and fill are active. Repeated reads and restores
do not allocate the same usage again. Swapping A → B → A preserves A's existing
fill counts and balance.

The checked inventory storage envelope also holds the authoritative accounting
timestamp, totals and assumptions, so a crash cannot save the bottle balance
without its matching usage watermark. Alpha estimator totals remain preserved
and unassigned during migration. Creating inventory does not
retroactively assign those totals to a bottle, and old Home Assistant history is
not imported. After the first successful bottle installation, the existing estimated-oil sensor follows
inventory; before that it retains legacy behavior. Removing the integration entry
removes both stores, so take a backup if retaining that history matters.

Version 0.7.0 does not change the storage format or rewrite existing history.
Version 0.6.5 can still read the inventory it saves.

The earlier continuous-counter migration preserved existing IDs, totals and
measurements while adding accounting state and reversible balance fields. b4 and
earlier cannot read that fill shape; b5 cannot read the default-rate provenance or
unknown-tare bottles introduced in 0.6.1. Returning to those older versions needs
the matching pre-upgrade Home Assistant backup as well as the older code.

## Rates and weighing

New scents default to **0.004 g / 5 seconds = 0.0008 g per active second**.
This is a rounded, provisional starting estimate based on limited observations,
not a universal physical constant. Oil viscosity, device variation, residue in
tubing, evaporation and handling loss can change actual use. Existing scent/fill
rates are preserved; changing a name does not apply the default again.

A provisional scent rate is grams per spray divided by reference spray seconds,
yielding grams per active spray second. A fill is seeded with the scent's rate
when created. That fill keeps its rate if the scent default is edited; future
fills use the new default. Reusing the rate for the same scent and scaling across
intensities are assumptions, not laboratory measurements.

A rate changes only when you accept a suggestion or edit the scent's default.
Weighing by itself corrects the oil balance and never changes the rate. A
suggestion divides oil lost since the previous weighing on the same fill by the
estimated active spray seconds in that interval. If there is no earlier weighing,
it uses the fill's starting amount and marks the suggestion rough. A fill started
from a measured gross weight records that weight as its first measurement. Older
fills without that record count as nominal until their first weighing.

There is no suggestion when no oil was lost, no active spray time passed, or the
empty-bottle weight changed between the two weighings. A correction cannot
produce a suggestion or serve as the next weighing's baseline; the following
normal weighing can establish a baseline for a later one. Gaps and restarts no
longer rule out a suggestion, but the rough notes explain the limits.

Accepting updates the scent's default and the bottle's current fill when it still
uses that scent. After weigh-then-refill, the suggestion comes from the old fill
and the accepted rate applies to the new fill. Other bottles' existing fills keep
their rates. Already recorded consumption and history are not repriced.

If tare is unknown, use **Edit bottle** to record the actual empty-bottle weight.
Never enter zero to mean unknown. Gross weight must be positive and at least the
empty-bottle weight; weights must be finite and no greater than 10000 g. Changing
tare without a fresh weight removes confidence in remaining mass until weighed
again.

## Continuous accounting and Bluetooth confirmation

HA advances usage every 30 seconds from the last known scenting state, active
schedule and spray/pause timings. It settles elapsed usage before settings or
bottle boundaries. Estimated cycles = eligible elapsed seconds / (spray + pause);
pump-on seconds = estimated cycles × spray duration. A missing Bluetooth report
does not pause that clock. Confirmed off periods and recognized inactive schedule
windows add zero cycles. Ambiguous/unsupported schedules remain uncertain.

The configurable Bluetooth heartbeat runs independently, and complete incidental
reports also confirm settings. Bluetooth health is healthy while contact is within
one heartbeat interval plus reply timeout with no failed check, stale after that
or one/two failures, and offline after three intervals or three failures. No
confirmation is offline. Health sensors remain available even when BLE is offline;
offline never implies the diffuser has stopped.

HA commands are pending until readback confirms success. Known successful command
boundaries may reconcile the interim estimate; failed commands do not silently
install their requested settings. External mismatches record an uncertainty window
because their exact onset is unknown. Adjustments remain auditable and distinct
from accumulated usage. The estimator retains its most recent 100 adjustment
records and the bottle ledger its most recent 500 records; cumulative totals
survive that log retention limit. Weighings correct remaining mass; they are not evidence of
an exact physical spray count.

## Uncertainty and remaining mass

Counters remain estimates of schedule-based cycles, not measured spray events.
Unconfirmed intervals continue to be estimated from saved assumptions, with
uncertainty tracked separately. They are not treated as precise calibration
evidence. Unsupported timing inputs cannot produce a reliable cycle estimate.
For a brief gap with a usable per-fill rate, possible extra consumption is bounded
by:

```text
maximum unobserved loss = unknown seconds × fill grams per active second
```

This uses continuous spraying as a conservative uncertainty bound. The
remaining-mass sensor exposes a numerical estimate only while the mass confidence
rules permit it, with range attributes `remaining_lower_g` and `remaining_upper_g`.
If uncertainty crosses the low-oil threshold, mass, percentage and days can show
Unknown even while a working balance is retained internally. A fresh weighing
restores the mass anchor; it does not change the rate without your acceptance.
Uncertainty covers the possibility of both less and more use than estimated. If the
loss cannot be bounded, or only the lower bound reaches the configured low-oil
threshold, the bottle needs weighing. If the working estimate is already low or
estimated depleted, that status remains visible despite bounded uncertainty. A brief bounded gap need not discard all
useful mass information.

Restart preserves stored bottle balances. The active bottle's elapsed downtime is
estimated once from a saved timestamp and usable assumptions, with uncertainty;
the integration does not claim to have observed that operation. Legacy storage
without an accounting anchor cannot reconstruct missed history. A fresh weighing
restores a current mass anchor. Unknown mass never automatically turns scenting off.

## Forecasts and alerts

Daily grams uses a seven-day average of enabled weekly schedule windows and the
device's current spray/pause timings. Missing timings or rates, unsupported or
overlapping windows, and unresolved mass uncertainty can prevent a numerical
forecast. Zero predicted consumption does not produce infinite days remaining.
Days remaining is conditional on continuing that recurring schedule, not a
promise of an exact depletion date.

Refill states are `no_bottle`, `needs_weighing`, `needs_calibration`, `ok`,
`refill_soon`, `low`, `estimated_depleted` and `forecast_unavailable`. Missing
forecast inputs do not count as recovery or erase an acknowledged alert.
The default thresholds are 7 days
for refill soon, 5 g for low oil and 0 g for estimated depletion. Low-oil threshold
must be strictly greater than the depleted threshold.

Persistent Home Assistant notifications are optional and default off. Repeated
polls do not repeatedly create the same fill/status alert. Acknowledgement is
saved; recovery, a different fill or increased severity can rearm alerts. A new
weighing-needed condition also prompts once rather than clearing a low-oil alert.
Resolving a weighing prompt can produce a fresh refill alert. Genuine severity
downgrades dismiss the alert and stay dismissed after restart; unacknowledged
notifications are restored after HA restart. Alerts do
not send messages to an external destination and never stop the diffuser.

Heartbeat settings reload the integration; forecast and notification settings
apply without a reload. Extended schedule writes remain unavailable.

## Scope and verification

Inventory and forecasts are local estimates, not a hardware oil sensor. Native
form schemas, persistence and accounting have automated coverage with HA stubs.
See [validation](VALIDATION.md) for the current candidate and outstanding physical
checks. Firmware discovery and OTA are outside this release.

## Spray-time accounting

Oil use is accumulated from estimated active pump seconds, independent of the
numeric intensity label. For each elapsed interval within a known
schedule, cycles = enabled seconds / (spray seconds + pause seconds), and active
seconds = cycles × spray seconds. Consumption = active seconds × the fill's
grams-per-active-second rate. The same rate across burst lengths is a calibration
assumption, not proof of constant physical pump output.

Bottle estimated oil consumed and Bottle estimated spray time expose the existing
persisted fill totals. Estimated oil per spraying second uses mg/s; attributes
also expose the equivalent five-second dose in mg and rate provenance. HA Recorder
can retain these sensor values alongside level and timing history. Five-second
units and fractional cycles are estimates, not hardware-confirmed spray events.
Level changes affect future intervals, not previously priced consumption. Weighing
updates the remaining mass; it does not relabel measured loss as counted sprays.
Bluetooth gaps continue the estimate with uncertainty, and missing pre-migration
historical usage is not backfilled. Light/sound commands do not discard scenting
accounting or postpone the independent heartbeat.


## Timing and everyday estimates

Use the durations reported by your diffuser, not its level number as a multiplier.
Example device-reported timings give these estimates at the rounded default rate:

| Level | Spray | Pause | Oil per estimated spray | Oil per 12-hour day |
|---|---:|---:|---:|---:|
| 1 | 5 s | 300 s | 4 mg | 0.57 g |
| 2 | 10 s | 240 s | 8 mg | 1.38 g |
| 3 | 10 s | 120 s | 8 mg | 2.66 g |
| 4 | 15 s | 90 s | 12 mg | 4.94 g |

These are modeled averages, including fractional cycles, not counted bursts.
The integration uses the device's actual reported timings if they differ.

```text
cycles = scheduled enabled seconds / (spray seconds + pause seconds)
pump-on seconds = cycles × spray seconds
consumed grams = pump-on seconds × grams per active second
days remaining = remaining grams / average daily grams
```

For example, an approximate 60 g fill at level 2 for 12 hours every day gives
about 43 days at the default rate. A shorter schedule changes the forecast; off
periods add no use. The forecast uses a seven-day schedule average. A fresh weight
updates the balance; a suggested rate takes effect only when you accept it.

## Default and advanced entities

The everyday sensors are installed scent/bottle, estimated oil grams/percentage,
estimated days remaining, refill status and Bluetooth health. Schedule and device
controls remain available. Timing, lifetime accounting, fill usage/rate, daily-use
and Bluetooth timestamp/age sensors are diagnostic and disabled by default for
new installations. Enable those you need on the integration's entity list.
Existing registrations retain their choices and stable IDs. Raw frames and internal
accounting details belong in **Download diagnostics** and optional diagnostic
sensors, not the ordinary view.
