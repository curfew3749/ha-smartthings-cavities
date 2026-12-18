# SmartThings Extra Cavities

A small Home Assistant custom integration that adds the **extra cavities of multi-cavity
SmartThings appliances**, such as the second oven or Flex Duo sections of a Samsung oven,
which the built-in SmartThings integration doesn't create entities for.

It has its own **read-only SmartThings connection** (OAuth plus a live event stream), so
door and state changes arrive as fast as they do in the built-in integration, without
polling. It works alongside the built-in SmartThings integration, and links its devices to
the appliances that one created.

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

Requires Home Assistant 2026.12 or newer.

## Connect to SmartThings

Since December 15, 2026, SmartThings only allows API access from accounts with a
**SmartThings Developer Plan**, which the built-in integration needs too. This integration
uses one more of the plan's app installs and a small share of its monthly API calls: a few
calls per appliance when Home Assistant starts, then the event stream.

1. Create a [personal access token](https://account.smartthings.com/tokens) with the
   **Apps** scopes selected. It's only valid for 24 hours, and you only need it once.
2. Go to **Settings → Devices & services → Add integration → SmartThings Extra Cavities**
   and paste the token. The integration uses it once to create an OAuth app called
   *Home Assistant Extra Cavities* in your SmartThings account, and doesn't store it.
3. Sign in to SmartThings and allow access. The app only asks for read access to devices
   and locations, plus the event stream (`r:devices:*`, `r:locations:*`, `sse`).

If you'd rather create the OAuth app yourself, add it under
**Settings → Devices & services → ⋮ → Application credentials** before step 2, with the
redirect URI `https://my.home-assistant.io/redirect/oauth` and the scopes above.

If your account has several SmartThings locations, the integration uses the first one.

### Upgrading from 0.1.x

0.1.x borrowed the built-in integration's connection. After updating, Home Assistant
shows a **Reauthentication required** notice for SmartThings Extra Cavities. Open it and
follow the steps above. Your entities and devices are kept.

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

On setup it signs in with its own OAuth token, lists the devices in your SmartThings
location, fetches the status of those that have components besides `main`, and opens its
own SmartThings event subscription for live updates. It shares nothing with the built-in
SmartThings integration; it only looks up that integration's appliance devices in Home
Assistant's device registry, to link its own devices to them.

## Development

```bash
pip install -r requirements_test.txt
PYTHONPATH=. pytest tests
```

The tests simulate a Samsung oven with `main`, `cavity-02` and `cavity-03`, check the
entities and device links, send a door-open push event and check the subscription is
cleaned up on unload. They also run the setup flow, from personal access token to OAuth
sign-in, and check that 0.1.x entries ask you to sign in.

## Disclaimer

This project isn't affiliated with Samsung, SmartThings or Home Assistant. MIT licensed.
