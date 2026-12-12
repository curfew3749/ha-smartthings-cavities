# SmartThings Extra Cavities

A small Home Assistant custom integration that adds the **extra cavities of multi-cavity
SmartThings appliances**, such as the second oven or Flex Duo sections of a Samsung oven,
which the built-in SmartThings integration doesn't create entities for.

It uses your existing **built-in SmartThings integration**. It doesn't need its own login,
token or polling, because it reads from the same live SmartThings event stream, so door and
state changes arrive as fast as they do for the main cavity.

## The problem

SmartThings models an appliance as a set of *components*. A Samsung oven might report:

| Component | What it was on my oven (Samsung microwave combo over a Flex Duo wall oven) |
|---|---|
| `main` | Top unit (microwave / speed oven) |
| `cavity-02` | Bottom wall oven (its **upper** Flex section when the divider is in) |
| `cavity-03` | Bottom wall oven **lower** Flex section, plus the **divider** sensor |

The built-in integration creates entities for `main`, and only for a fixed list of extra
components (an oven's `cavity-01` cavity-status sensor, for example). Anything under
`cavity-02`, `cavity-03` and so on, including a second oven door, is skipped. The data is
there in SmartThings, so you can see it in the device's diagnostics download, but Home
Assistant never shows it.

## What this adds

For every non-`main` component of every SmartThings device, if it reports any of these:

| SmartThings capability / attribute | Entity |
|---|---|
| `samsungce.doorState` / `doorState` | Binary sensor **Door** (door class) |
| `custom.ovenCavityStatus` / `ovenCavityStatus` | Binary sensor **Divider** (on = Flex Duo divider inserted) |
| `ovenOperatingState` / `machineState` | Sensor **Machine state** (`ready`, `running`, `paused`) |
| `ovenOperatingState` / `ovenJobState` | Sensor **Job state** (`preheat`, `cooking`, …) |
| `ovenOperatingState` / `completionTime` | Sensor **Completion time** (timestamp) |
| `samsungce.ovenMode` / `ovenMode` | Sensor **Mode** (`Bake`, `ConvectionBake`, …) |

Each component becomes its own device (for example *Kitchen Oven Cavity 2*), linked to
the original appliance device with **Connected via**. Rename them to match your
appliance, for example *Wall Oven* and *Wall Oven Flex Lower*.

The `main` component is left to the built-in integration, and so is `cavity-01`'s cavity
status, which the built-in integration already provides, so nothing is duplicated.
Capabilities listed in a component's `custom.disabledCapabilities` are skipped.

## Install

**Marketplace:** Settings → Marketplace → search **SmartThings Extra Cavities** → Download →
restart Home Assistant. If it isn't in the catalog yet, use **Add from link** with this
repository's URL, category *Integration*.

**Manual:** copy `custom_components/smartthings_cavities` into your
`config/custom_components/` folder and restart.

Then go to **Settings → Devices & services → Add integration → SmartThings Extra Cavities**.
There's nothing to configure. The built-in SmartThings integration must already be set up.

Requires Home Assistant 2026.8 or newer, with the built-in SmartThings integration, which
uses SmartThings OAuth.

## Working out which cavity is which

Component names don't say what they physically are, and they differ between models.
Map yours by testing:

1. Open each door in turn and watch which **Door** sensor changes.
2. Start each section briefly and watch which **Machine state** changes to `running`.
3. Insert and remove the Flex divider, if you have one, and watch the **Divider** sensor.

**Settings → Devices → device → Activity** shows the changes with timestamps.

## Dashboard example

[`examples/wall-oven-card.yaml`](examples/wall-oven-card.yaml) is a
[button-card](https://github.com/custom-cards/button-card) tile. It shows the door state
when the oven is idle and each Flex section's status while cooking ("Upper cooking till 6:45 PM ·
Lower cooking"), and turns red while either section is running.

## How it works

On setup it takes the client and device list from the loaded SmartThings config entry and
subscribes to capability events for the extra components through the same client.
If SmartThings reloads, this integration reloads with it, retrying until SmartThings is back.

Because it depends on the built-in integration's internal data
(`entry.runtime_data.client` / `.devices`), a future Home Assistant release could break
it. If that happens, please open an issue.

## Development

```bash
pip install -r requirements_test.txt
PYTHONPATH=. pytest tests
```

The test simulates a Samsung oven with `main`, `cavity-02` and `cavity-03`, checks the
entities and device links, sends a door-open push event, and checks the reload when
SmartThings unloads.

## Disclaimer

This project isn't affiliated with Samsung, SmartThings or Home Assistant. MIT licensed.
