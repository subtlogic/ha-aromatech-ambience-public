# Examples

Ideas for using the AromaTech Ambience integration, taken from a real setup.
Entity IDs assume the device is named **Ambience** (the default). If you
renamed it, adjust the IDs to match.

## What the integration gives you

The device page provides scenting, intensity, sound, light and basic schedule
controls, plus a **Boost** switch, a **Boost ends** sensor and a diagnostics
download for bug reports.

![Device page](images/device-page.png)

Earlier device-page screenshot for orientation. The numbered Mon–Sun switches
represent weekdays of the first schedule, not seven schedule slots. In 0.6.4,
intensity supports 1–5 and schedule writes require one existing whole-hour timed
slot. The native time picker may display minutes, but nonzero minutes are rejected.

## A dashboard card

[`dashboard-card.yaml`](dashboard-card.yaml) builds a dashboard card from core
Home Assistant cards only: a status line, scenting controls, the ambient light
with its effects and favourite colours, and the schedule. The file explains how
to wrap it in a Bubble Card pop-up, but it also works without one.

## Bubble dashboard

[`dashboard-bubble.yaml`](dashboard-bubble.yaml) adds a Bubble summary button and
an AromaTech popup. It is plain dashboard YAML: no custom card or extra resource.
The summary shows scent, power, level, schedule, oil estimate and connection
health. The popup shows the installed bottle, oil remaining in grams and percent,
days remaining, refill status, connection health, an **Acknowledge refill alert**
button, and guidance that changes with the refill status. **Boost** and
**Boost ends** use standard Home Assistant entity rows. The core-card example
above is still available.

<img src="images/dashboard-popup.png" alt="AromaTech Bubble popup with bottle, oil and days remaining, refill status and connection health" width="360">

The screenshot shows the 0.7.0 popup.

Bottle changes, weighing and settings live on the device under **Settings →
Devices & services → AromaTech Ambience → Configure**. The popup's guidance
names the Configure entry to use. See [Bottle management](../docs/BOTTLES.md).

These examples target **integration 0.8.0**, plus Card-mod and
[Bubble Card](https://github.com/Clooos/Bubble-Card) installed as a dashboard
resource. The 0.7.0 example was checked with Bubble Card 3.4.0. The popup omits
Always on and restore buttons because these writes are unavailable pending hardware validation.
Use the AromaTech app to manage unsupported schedules. Scenting remains the master
power switch. Previously installed dashboard YAML must be updated separately.

### Updating to 0.8.0

Replace your example YAML with this release's version, preserving your entity
mappings and popup hash. Updating the integration through HACS does not update
dashboard YAML.

If you installed the 0.7.0 boost package, follow the
[migration steps](#migrating-from-the-070-boost-package) before using built-in Boost.

Earlier releases shipped an optional management card
(`aromatech-inventory-card.js`). 0.7.0 no longer ships it; manage bottles in
**Configure** instead. If you used it, remove the `#aromatech-manage` popup from
your dashboard, delete its dashboard resource, and delete the file from
`/config/www/`. Leaving it in place does no harm: it keeps working with the old
bottle flow until you remove it.

The intensity control reads its 1–5 range from the integration. Light compatibility
is configured in the integration's **Configure → Settings**; it is optional and
off by default. No brightness gamma correction is applied.

### Install the example

1. In the YAML, replace **every** `replace_me` entity ID, including IDs inside
   `styles` JavaScript. Copy real IDs from the device page or Developer Tools →
   States; the placeholders are not guaranteed defaults.
2. Add the YAML as one manual dashboard card. Its vertical stack includes the
   summary and the popup. The hash `#aromatech` must be unique on that dashboard.
   For another diffuser, duplicate the stack with a distinct hash and update
   every navigation path and entity mapping.

Mapping checklist (some installations include an area prefix):

| Placeholder suffix | Entity to select |
|---|---|
| `scenting` | Scenting switch |
| `boost` | Boost switch |
| `boost_ends` | Boost ends timestamp sensor |
| `intensity` | Intensity number |
| `installed_scent` | Installed scent sensor |
| `installed_bottle` | Installed bottle sensor |
| `bottle_oil_remaining` | Bottle oil remaining **percentage** sensor |
| `estimated_oil_remaining` | Estimated oil remaining **grams** sensor |
| `bottle_refill_status` | Bottle refill status sensor |
| `estimated_days_remaining` | Estimated days remaining sensor |
| `bluetooth_health` | Bluetooth health sensor |
| `acknowledge_refill_alert` | Acknowledge refill alert button |
| `always_on` | Optional legacy Always on state; no write support |
| `sound`, `light`, `schedule_enabled`, `schedule_from`, `schedule_to`, `schedule` | Existing corresponding device entities |

### Reading the popup

Green means OK; yellow means refill soon, needs weighing or needs calibration;
red means low/estimated depleted; grey means no bottle or unavailable forecast/data.
Text labels accompany colours. The values are estimates, not an oil-level sensor.
The summary distinguishes connection health from oil-status colour. Technical
pump/cycle counters and Bluetooth timestamp/age stay in optional diagnostics;
none is required for the popup. Missing health hides its row and shows
Connection unknown. Opening the popup never operates the diffuser, and the
example does not install the integration or change settings.

Schedule controls require **one existing whole-hour timed slot**. The integration
can read up to five slots, but minute-level, multi-slot, append/delete and Always on
writes are unavailable. Intensity changes also rewrite the schedule and follow
the same restrictions. Firmware checking is not included.

## Automation ideas

[`automations.yaml`](automations.yaml) contains three ready-to-paste
automations:

1. **Day and night light level.** The lamp at 50% during the day and a 5%
   glow at night, keeping the selected effect.
2. **Pause scenting while away.** Turns scenting off after everyone has been
   out for 30 minutes, and restores exactly what it was on return.
3. **Unreachable alert.** A notification if the diffuser has been out of
   Bluetooth reach for an hour.

## Boost

Turn the **Boost** switch on to start and off to end early. **Boost ends**
shows the planned end time during the boost. Set the length and level for the
next boost on the device under **Configure → Settings**. See
[Boost settings and schedule rules](../README.md#boost).

The Bubble popup already includes both entities. For another dashboard, add
these rows to a Home Assistant Entities card and substitute your device's IDs.

```yaml
type: entities
show_header_toggle: false
entities:
  - entity: switch.replace_me_boost
  - entity: sensor.replace_me_boost_ends
```

When Boost ends, it attempts to restore Scenting, intensity and schedule
hours. A manual change to minute-level times or multiple slots blocks intensity
and hour restoration. If the hours changed and either the saved or current
window runs overnight, the hours stay pending. Boost can still restore the
level on a single whole-hour slot. It attempts to restore Scenting even if the
schedule cannot be restored. If retries cannot confirm the restored device
settings, the persistent notification shows the saved and reported settings and prompts
manual correction. Use the AromaTech app to restore the saved schedule when
one of these edits blocks recovery.

### Migrating from the 0.7.0 boost package

1. Let any running package boost end or cancel it. Check that the diffuser is
   back to its normal Scenting state, intensity and schedule.
2. Remove `/config/packages/ambience-boost.yaml` and its dashboard button.
3. Restart Home Assistant before using built-in Boost.

## Tips

- **Scenting on is not continuous spraying.** The device sprays in cycles set
  by the intensity level, and only inside its schedule window.
- **Intensity is part of the schedule.** Changing it rewrites the schedule on
  the device, and the integration confirms the new value before reporting
  success.
- **Keep the Bluetooth connection free.** Each poll connects briefly and then
  disconnects, so the diffuser does not permanently hold one of a proxy's few
  connection slots. Longer heartbeat intervals (Options) mean fewer
  connections.
