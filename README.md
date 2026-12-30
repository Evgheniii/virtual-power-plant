# virtual-power-plant

A virtual power plant (VPP) aggregator: it pools flexible household devices, starting with electric
boilers, and runs them as one unit on the electricity markets of Moldova and Romania.

The project is at the research stage. No code yet.

## Plan

- **Scheduling engine:** [FlexMeasures](https://github.com/FlexMeasures/flexmeasures), extended with
  our own parts rather than written from scratch.
- **Devices:** boilers controlled over zigbee2mqtt, with tank temperature from an ESP32 sensor, as in
  the sister project [boiler-monitor](https://github.com/Evgheniii/boiler-monitor). Devices describe
  their flexibility with the EU S2 standard.
- **Prices and markets:** day-ahead prices from OPEM (Moldova) and OPCOM (Romania); later, balancing
  markets and grid-operator programmes.

## Documents

| Document | What it covers |
|---|---|
| [docs/VPP-LANDSCAPE.md](docs/VPP-LANDSCAPE.md) | Open-source VPP code on GitHub, Flexa/Enpal/Entrix, and European competitors |
| [docs/EU-AGGREGATION-RULES.md](docs/EU-AGGREGATION-RULES.md) | EU rules on aggregation, Moldova's status, and seven EU countries |
