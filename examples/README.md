# Examples

Ideas for using the AromaTech Ambience integration, taken from a real setup.
Entity IDs assume the device is named **Ambience** (the default). If you
renamed it, adjust the IDs to match.

## What the integration gives you

The device page provides scenting, intensity, sound, light and basic schedule
controls, plus a diagnostics download for bug reports.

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
button, and guidance that changes with the refill status. The core-card example
above is still available.

<img src="images/dashboard-popup.png" alt="AromaTech Bubble popup with bottle, oil and days remaining, refill status and connection health" width="360">

The dashboard shows status only. Bottle changes, weighing and settings live on
the device: **Settings → Devices & services → AromaTech Ambience → Configure**
(see [Bottle management](../docs/BOTTLES.md)). The popup's guidance names the
Configure entry to use.

These examples target **integration 0.7.0**, plus Card-mod and
[Bubble Card](https://github.com/Clooos/Bubble-Card) installed as a dashboard
resource. The example was checked with Bubble Card 3.4.0. It omits Always on and
restore buttons because these writes are unavailable pending hardware validation.
Use the AromaTech app to manage unsupported schedules. Scenting remains the master
power switch. Previously installed dashboard YAML must be updated separately.

### Updating to 0.7.0

Replace your example YAML with this release's version, preserving your entity
mappings and popup hash. Updating the integration through HACS does not update
dashboard YAML.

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

## Boost before guests

[`ambience-boost.yaml`](ambience-boost.yaml) raises intensity for 90 minutes,
turns scenting on, and widens a same-day schedule window when needed.
A second tap or the timer ending restores the previous scenting state, intensity
and window, with up to three restore attempts and a notification if they still
differ.

Copy the file to `/config/packages/ambience-boost.yaml`. Replace every
`replace_me` entity ID, including those inside templates, with the corresponding
Scenting, Intensity, Schedule from and Schedule to entity IDs from your device
page. Keep the package's timer, restore-point and script IDs as written.

If packages are not enabled yet, merge this into `configuration.yaml`, keeping
one `homeassistant:` section and adding `packages` beneath it:

```yaml
homeassistant:
  packages: !include_dir_named packages
```

Check the configuration and restart Home Assistant to load the package. Set
`boost_intensity` at the top of the script sequence to a level from 1–5 (default
5, the maximum), and change the timer's `duration` to adjust the boost length.

Use this with one existing whole-hour timed schedule. The weekday switches and
Schedule enabled setting stay unchanged, so a disabled schedule still prevents
spraying. The widened window never extends past 23:00; a boost started after
23:00 cannot spray. Manual changes during a boost are overwritten when it ends.

Add this core button card to your dashboard. It shows the boost timer's state;
tapping it starts or cancels the boost.

```yaml
type: button
entity: timer.ambience_boost
name: Boost before guests
icon: mdi:rocket-launch
show_state: true
tap_action:
  action: perform-action
  perform_action: script.ambience_boost
```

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
