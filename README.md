# Pixelblaze for Home Assistant

Control [Pixelblaze](https://electromage.com/pixelblaze) LED controllers from Home Assistant. It talks to the device directly over your network and keeps one connection open, so a pattern changed on the Pixelblaze shows up right away.

> **Status:** tested with automated tests against a simulated Pixelblaze (firmware 3 and 4 behavior). It has not been confirmed on real hardware yet.

## What you get

| Entity | What it does |
| --- | --- |
| Light | On/off, brightness, and your saved patterns as effects |
| Pattern | A dropdown of saved patterns |
| Sequencer mode, Sequencer, Next pattern | Shuffle or playlist, play/pause, and skip |
| Brightness limit | The Pixelblaze's own limit, which applies to every app that controls it |
| Shuffle time, Crossfade | Sequencer timing |
| Frame rate | How fast the running pattern renders |

The controls of the running pattern become entities too: sliders, color pickers, toggles, number inputs and triggers. They are added the first time a pattern with that control runs, and are unavailable while other patterns run. You can turn this off in the integration's options.

## Install

Requires Home Assistant 2026.10 or later.

**With HACS:** open HACS, choose the three dots menu, then **Custom repositories**. Add `https://github.com/zpriddy/ha-pixelblaze` as an **Integration**, install Pixelblaze, and restart Home Assistant.

**By hand:** copy `custom_components/pixelblaze` into the `custom_components` folder of your Home Assistant configuration, and restart.

Then go to **Settings > Devices & services > Add integration** and choose **Pixelblaze**. Devices that were found are listed, or you can type an address.

Only one integration can use the name `pixelblaze`. Remove any other Pixelblaze integration first.

## Example

```yaml
automation:
  - alias: Bedroom curtain at sunset
    triggers:
      - trigger: sun
        event: sunset
    actions:
      - action: light.turn_on
        target:
          entity_id: light.curtain
        data:
          effect: Rainbow
          brightness_pct: 20
```

## Actions

All of them target the Pixelblaze light.

- `pixelblaze.set_variables` sets exported variables of the running pattern.
- `pixelblaze.get_variables` returns them.
- `pixelblaze.set_controls` sets several controls at once, by the names used in the pattern code.

```yaml
action: pixelblaze.set_controls
target:
  entity_id: light.curtain
data:
  controls:
    sliderSpeed: 0.4
    hsvPickerColor: [0.6, 1, 1]
```

## Good to know

- **Brightness and power supplies:** turning on goes back to the last brightness, or to 20% if none is known. To protect a small power supply, set **Brightness limit**.
- **After a power cut** the Pixelblaze starts with the brightness and pattern saved on the device. Changes to them from Home Assistant are not saved there, because frequent saving wears out its flash memory.
- **Firmware 3** has no separate off, so turning off sets the brightness to zero.
- **Changes made in the Pixelblaze editor**, other than switching patterns, can take up to a minute to appear.
- **Finding devices** uses UDP port 1889 and works only when Home Assistant is on the same network. If the address of a found device changes, the integration follows it.
- Playlists and patterns are edited on the Pixelblaze itself.

## Development

```sh
pip install -r requirements_test.txt
pytest
```

`python tests/fake_pixelblaze.py` runs the simulated Pixelblaze on port 81, so you can try the integration without hardware.

Not affiliated with ElectroMage. Protocol: [Pixelblaze Websockets API](https://electromage.com/docs/websockets-api).
