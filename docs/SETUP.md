# Setting up and running the VPP plugin

The project is a [FlexMeasures](https://flexmeasures.readthedocs.io) plugin, `flexmeasures_vpp`.
FlexMeasures stores the data and computes the schedules; the plugin adds what is specific to
boilers in Moldova and Romania, as `flexmeasures vpp ...` commands.

## How it fits together

| Part | Where | What it does |
|---|---|---|
| Prices | `flexmeasures_vpp/prices.py`, `vpp add-market`, `vpp import-prices` | Downloads OPEM (MDL/MWh, hourly) or OPCOM (EUR/MWh, 15 min) day-ahead prices into a price sensor. Ported from boiler-monitor. |
| Boiler model | `flexmeasures_vpp/boiler.py` | Turns a tank (litres, heater kW, allowed temperatures, cooling rate) into a FlexMeasures storage flex-model. |
| Boilers | `vpp add-boiler` | Creates a "boiler" asset with its tank parameters, smart plug and sensor topic, and three sensors: `heating schedule`, `measured power`, `tank temperature`. |
| Scheduling | `vpp schedule` | For each boiler: latest tank temperature, expected hot-water use from the last 7 days, prices; FlexMeasures' StorageScheduler then picks the cheapest slots. |
| Devices | `flexmeasures_vpp/devices.py`, `vpp listen`, `vpp dispatch` | Records meter readings and tank temperatures from MQTT; switches each plug ON/OFF for the current slot. |

### The tank as a heat store

The state of charge is the heat in the tank above the air around it:
`litres x 4.186 x (T - T_ambient) / 3600` kWh. Measured that way, standby losses are proportional to
the stored heat, so they map exactly onto FlexMeasures' `storage-efficiency`: each 15-minute step keeps
`exp(-0.25 h / tau)`, with `tau = (60 - T_ambient) / cooling at 60 °C`. With the defaults (80 litres,
0.8 °C/h at 60 °C, 20 °C around) tau is 50 hours.

- `soc-min` and `soc-max` are the heat at `t_min` (default 40 °C) and `t_max` (default 65 °C).
- `soc-usage` is the expected hot-water draw per slot: the average consumption in that slot over the
  last 7 days, minus the standby loss at the tank's usual temperature (the loss is already in the
  storage efficiency).
- With `--keep-level` (the default) the plan must end at least as warm as it starts, so it can't save
  money by leaving the next day a cold tank. `--full-by 18:00` also makes the tank full at 18:00 local
  time.

### Sign convention

The `heating schedule` and `measured power` sensors count consumption as positive kW.

### Switching

`dispatch` switches the plug ON when the schedule plans at least half the heater's power in the
current 15-minute slot, OFF otherwise. When there is no schedule for the slot it switches ON, so the
boiler falls back to its own thermostat rather than leaving the household with cold water. It sends
zigbee2mqtt's standard command: `{"state": "ON"}` to `zigbee2mqtt/<plug>/set`.

## Installing

You need Python 3.10+, PostgreSQL and (for FlexMeasures' job queues and web UI) Redis.

```bash
python -m venv venv
venv/bin/pip install -e ".[test]"

# database
sudo -u postgres psql -c "create user vpp with password 'CHANGE-ME';" -c "create database vpp owner vpp;"

# configuration: copy and fill in (it is git-ignored)
cp flexmeasures.cfg.example ~/.flexmeasures.cfg

venv/bin/flexmeasures db upgrade
venv/bin/flexmeasures add initial-structure
venv/bin/flexmeasures add account --name "My household"     # prints the account id
```

## First boiler

```bash
venv/bin/flexmeasures vpp add-market --market md
venv/bin/flexmeasures vpp import-prices --market md       # today and tomorrow
venv/bin/flexmeasures vpp add-boiler --name "Home boiler" --account-id 1 \
    --plug 0xa4c138e3cf2b1eba --temperature-topic esp32c3/boilertemperature \
    --litres 80 --heater-kw 2 --t-min 40 --t-max 65 --cooling-at-60 0.8
```

`add-boiler` takes the tank parameters that boiler-monitor's smart schedule uses; "Use measured
values" there gives the cooling rate and highest temperature from the sensor readings.

To import a CSV export saved by hand (or older days): `vpp import-prices --market md --from
2026-12-30 --file opem-2026-12-30.csv`.

## Running

```bash
venv/bin/flexmeasures vpp listen        # long-running: records readings from MQTT
```

and from cron (times in the server's time zone):

```cron
# tomorrow's prices are published around 13:00 local time
30 13,15 * * *  cd /path/to/vpp && venv/bin/flexmeasures vpp import-prices --market md
# re-plan every hour from the newest tank temperature
5 * * * *       cd /path/to/vpp && venv/bin/flexmeasures vpp schedule --full-by 18:00
# switch the plugs at the start of each slot
*/15 * * * *    cd /path/to/vpp && venv/bin/flexmeasures vpp dispatch
```

Add `--dry-run` to `schedule` or `dispatch` to see what they would do without saving or switching.
The web UI (`flexmeasures run`) shows the assets, prices and schedules.

## Tests

```bash
venv/bin/pytest
```

The tests cover the price parsers (including a daylight-saving day), the tank physics and the MQTT
messages; they need no database.

## Tested so far

On 30 December 2026, in a test environment with PostgreSQL, Redis and a local Mosquitto broker:
prices imported from a file (the environment could not reach opem.md, so the prices were made up),
a boiler registered, 7 days of made-up readings, a 24-hour schedule computed (heating only in the
cheapest hours, tank kept between 40 and 65 °C, showers at 07:00 and 21:00 covered), `listen`
recording a meter reading and a temperature, and `dispatch` sending the plug command. Not yet tested
against real OPEM downloads, a real zigbee2mqtt plug or a real ESP32 sensor.

## Limits and next steps

- One plan per boiler; the fleet is not yet scheduled as one unit (e.g. against a fleet power limit
  or a balancing bid). FlexMeasures can schedule several devices of one site together; a fleet-level
  "portfolio" is the next step.
- Prices only: no household tariff, no balancing or capacity revenue yet.
- `dispatch` switches whole 15-minute slots; a planned 1 kW on a 2 kW heater means ON for the slot.
- The S2 protocol for devices is not used yet; devices are plain zigbee2mqtt plugs.
