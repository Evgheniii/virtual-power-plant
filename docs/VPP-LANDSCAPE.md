# Virtual power plants: open-source code, Flexa/Enpal/Entrix, and European competitors

Research done on 9 December 2026 for the planned virtual power plant (VPP) project, an aggregator
that pools flexible devices (starting with electric boilers) and runs them as one unit. It sits next
to [EU-AGGREGATION-RULES.md](EU-AGGREGATION-RULES.md), which covers the legal side.

Sources are listed at the end. The open-source review is based on GitHub searches and the projects'
READMEs only: no code was read or run. Company figures (capacity, customers, revenue) are mostly the
companies' own claims or trade-press reports of them; where sources disagree, this is marked.

## 1. The short answer

- **Don't write the scheduling core from scratch.** FlexMeasures (Python, Apache-2.0, Dutch,
  EU-focused) already schedules batteries, EVs and heating/cooling against prices and has a plugin
  system. It is the best base found. Its catch: it is Flask, not Django.
- **Reuse open protocol libraries** for the links to devices and to the grid: S2 (`s2-python`) for
  devices reporting their flexibility, OpenADR (`openleadr-python`) for grid signals, OCPP
  (`mobilityhouse/ocpp`) if EV chargers come later.
- **Nobody covers Moldova or Romania in code.** OPEM/OPCOM prices, the zigbee2mqtt/ESP32 device link,
  a boiler tank model and Moldova's market rules have to be written. That is the original part of the
  project, and boiler-monitor already has some of it.
- **The closest commercial model is Flexa** (a joint venture of Enpal, which owns access to household
  devices, and Entrix, which trades). The closest model *for boilers* is **Voltalis** in France
  (hundreds of MW of electric heaters and hot-water tanks). **tiko**, which did boilers in
  Switzerland and France, reportedly shut down in February 2026.
- **Romania is filling up** with Czech and Finnish aggregators (Delta Green, Nano Energies, Capalo AI),
  but none focus on boilers. **No aggregator was found in Moldova.**

## 2. Open-source code on GitHub

### Full VPP platforms

| Project | Stars | Stack / licence | What it gives you | Fit |
|---|---|---|---|---|
| [FlexMeasures](https://github.com/FlexMeasures/flexmeasures) | 220 | Python (Flask), Apache-2.0, active | Scheduling and forecasting engine for many kinds of flexible asset, including batteries, EVs and heating/cooling. API, web UI, plugins (e.g. ENTSO-E prices). Maintained by Seita (Netherlands). | **Best.** EU-focused, handles storage and heating, built to be extended. |
| [vinerya/virtual-power-plant](https://github.com/vinerya/virtual-power-plant) | 97 | FastAPI + Next.js, MIT, beta | The most complete platform: fleet registry, dispatch optimiser (Pyomo + HiGHS), operator console, OCPP, OpenADR, MQTT/Modbus, demand-response orchestrator, billing. | **Partial.** US-centric (US tariff database, net metering, IEEE 2030.5), focused on batteries, solar and EVs; no heat storage seen. Beta, one maintainer. |
| [Miguel-Mo/der-flex](https://github.com/Miguel-Mo/der-flex), [Miniks040506/voltweave](https://github.com/Miniks040506/voltweave) | ~1 | Python / Java | Small experimental VPP prototypes (S2/PEBC sessions; telemetry → dispatch → settlement). | Ideas only. |

### Building blocks

| Project | Stars | Licence | Use |
|---|---|---|---|
| [flexiblepower/s2-python](https://github.com/flexiblepower/s2-python) | 27 | Apache-2.0 | The EU **S2** standard (EN 50491-12-2) for a device to describe its flexibility. The device↔platform protocol. |
| [OpenLEADR/openleadr-python](https://github.com/OpenLEADR/openleadr-python) | 161 | Apache-2.0 | **OpenADR 2.0b**, if a grid operator or market sends demand-response signals. |
| [mobilityhouse/ocpp](https://github.com/mobilityhouse/ocpp) | 1,055 | MIT | Control of EV chargers. |
| [davidusb-geek/emhass](https://github.com/davidusb-geek/emhass) | 765 | MIT | Home-level optimisation for Home Assistant. A site could run it and report flexibility upward. |
| [home-assistant/core](https://github.com/home-assistant/core) | 92,792 | Apache-2.0 | Home automation hub; many device integrations. |
| [OpenSTEF/openstef](https://github.com/OpenSTEF/openstef) | 187 | MPL-2.0 | Short-term load forecasting. |
| [PyPSA/PyPSA](https://github.com/PyPSA/PyPSA) | 2,276 | MIT | Power system modelling, for studies rather than operations. |
| [OpenEMS/openems](https://github.com/OpenEMS/openems) | 1,658 | AGPL-3.0 | Mature energy management system, but Java, and AGPL obliges publishing changes. Not recommended as a base. |

### What has to be written regardless

- Price feeds from OPEM (Moldova) and OPCOM (Romania); the sister project [boiler-monitor](https://github.com/Evgheniii/boiler-monitor) already has them.
- The device link over zigbee2mqtt and the ESP32 temperature sensor.
- A model of the boiler tank (temperature, heat loss, hot-water use) so the scheduler knows how far
  each boiler can be shifted.
- Moldova's market rules and products (see EU-AGGREGATION-RULES.md).

## 3. Flexa, Enpal and Entrix

**Enpal: the device fleet.**
- Berlin. Germany's largest seller of home solar to households; sells bundles of solar, batteries,
  wallboxes, smart meters and heat pumps, often on rental or financing.
- 2025 revenue about €1.1 bn; reports 130,000+ customers and 30,000+ heat pumps installed since 2023.
- Funds hardware by securitising customer loans (e.g. €367 m with M&G, July 2026).
- In June 2026 it began opening its infrastructure to other market players (only the headline was
  checked).

**Entrix: trading and optimisation.**
- Munich. Owns no assets; AI software trades batteries on day-ahead, intraday and balancing markets.
- Reports 3 GW / 8.5 GWh of batteries under contract; raised €43 m in March 2026 (investors include
  Enpal, Allianz and BNP Paribas' Solar Impulse fund).
- Active in Germany, Poland, Italy, Spain and Portugal; offices in Munich, Warsaw, Milan, Madrid.

**Flexa: the joint VPP.**
- Announced June 2024, launched November 2024. Enpal majority, Entrix minority.
- Trades the flexibility of batteries, solar, heat pumps and EV chargers in Enpal homes, starting with
  home batteries on the intraday market.
- Size estimates disagree: about 1,000 homes at launch; a Polish report later cited about 400 MW and
  40,000 customers; Flexa's own site claims over 2 GW and 70,000 customers. None independently
  confirmed.
- Led by Sébastien Schikora (ex-Tesla home batteries) and Vjekoslav Salapic (co-founder of GridX).

**Lessons.** The model is one party owning access to devices, one party with trading skills, and a
joint venture between them. In this project the boiler fleet plays Enpal's role and the platform
plays Flexa's. All three are closed-source, so there is no code to reuse.

## 4. Other European competitors

### Residential VPPs (Germany and Northern Europe)

| Company | Country | What it does | Scale (company claims) |
|---|---|---|---|
| 1KOMMA5° | Germany | Installs solar, batteries and heat pumps; runs them as a VPP with its "Heartbeat AI" software. Closest Enpal rival. | 500 MW to 1 GW (sources differ); target 20 GW by 2030 |
| sonnen (Shell) | Germany | Home batteries, qualified for Germany's primary control reserve | Recent growth mostly in Texas |
| Tibber + Kiwigrid | Norway / Germany | Dynamic-price retailer; Kiwigrid launched a pan-European VPP platform in June 2026 with Tibber as first partner | — |
| Kraken (Octopus) | UK | VPP software licensed to utilities; enercity (Germany) started one with it in May 2026 | — |
| Sympower | Netherlands | Aggregates industrial and residential flexibility across Europe | 3+ GW |

Not re-checked in this research: Next Kraftwerke (Germany, Shell-owned) and GridBeyond (Ireland).

### Water heaters and electric heating

- **Voltalis (France).** Fits a box to electric heaters and hot-water tanks and briefly cuts their use
  when the grid needs it. 10-year state contract for 721 MW; €215 m project financing in 2024; target
  10 GW by 2035. Presented at the Energy Community, which covers Moldova. The closest proof that a
  boiler and heating VPP can reach hundreds of MW.
- **tiko (Switzerland, Engie).** Boilers and heat pumps. Reportedly ceased operations on 3 February
  2026; the one outlet found says the model leaned heavily on subsidies. A warning against depending
  on a single support scheme.
- **Mixergy (UK).** Smart hot-water tanks usable for flexibility. No current information found.

### Eastern Europe

| Company | Base | Activity |
|---|---|---|
| Delta Green | Czechia | Entering Romania in 2026; home batteries, EVs, heat pumps, air conditioners |
| Nano Energies | Czechia | Independent aggregator licence in Romania since December 2023, via a local subsidiary |
| Flexumers | Romania | Consumer demand flexibility |
| 2VPower | Galați, Romania | VPP and energy-management platform |
| Capalo AI | Finland | VPP platform (Zeus) in Poland, Romania and others; balancing and trading services |
| Energo-Pro | Bulgaria | Aggregation through its own VPP, including mFRR |
| Entrix | Germany | Warsaw office; see section 3 |

No aggregator was found in Moldova.

## 5. What this means for the project

1. **Base:** build on FlexMeasures as the scheduling engine. Decide between writing FlexMeasures
   plugins (most reuse, drop Django) or keeping a Django app that calls FlexMeasures as a separate
   service.
2. **Protocols:** S2 to devices, OpenADR if grid signals arrive, OCPP only if EV chargers are added.
3. **Market:** Moldova first. The law exists, the practical layer is missing, and there is no
   competitor yet. Romania is second, but already contested.
4. **Model:** Voltalis shows boilers and electric heating can scale; tiko shows the risk of relying on
   one subsidy or contract. Stack several revenue sources: day-ahead price shifting, balancing,
   and any grid-operator programme.
5. **Partners:** the trading and platform companies (Entrix, Capalo, Kiwigrid, Kraken) could supply
   market access or software rather than only compete.

## Sources

Open source
- [GitHub search (repositories, sorted by stars), 9 December 2026](https://github.com/search?q=virtual+power+plant&type=repositories&s=stars)
- READMEs of the repositories linked in section 2

Flexa, Enpal, Entrix
- [pv magazine: Enpal, Entrix reveal plans for Europe's biggest VPP](https://www.pv-magazine.com/2024/06/14/enpal-entrix-reveal-plans-for-europes-biggest-vpp)
- [ESS News: Enpal, Entrix announce Europe's largest VPP](https://www.ess-news.com/?p=1401)
- [ESS News: Enpal launches virtual power plant](https://www.ess-news.com/2024/11/05/germanys-enpal-announces-launch-of-virtual-power-plant/)
- [ZfK: Enpal startet virtuelles Kraftwerk mit Flexa](https://www.zfk.de/unternehmen/nachrichten/enpal-startert-virtuelles-kraftwerk-mit-flexa)
- [Solarserver: Enpal startet neues virtuelles Kraftwerk](https://www.solarserver.de/2024/11/05/enpal-startet-neues-virtuelles-kraftwerk/)
- [Osborne Clarke: Flexa GmbH establishment](https://osborneclarke.com/news/osborne-clarke-advises-flexa-gmbh-establishment-first-virtual-power-plant-household-customers)
- [Gramwzielone: prosumer VPP reached 400 MW](https://www.gramwzielone.pl/?p=20348300)
- [flexa.energy](https://flexa.energy/about)
- [Tech.eu: Entrix raises €43M, 3 GW portfolio](https://tech.eu/2026/03/25/entrix-raises-eur43m-as-contracted-battery-storage-portfolio-reaches-3gw/)
- [ESS News: Entrix €43M, Iberian growth](https://www.ess-news.com/2026/03/26/entrix-secures-e43-million-investment-eyes-growth-for-flexibility-services-in-iberian-market/)
- [Munich Startup: Entrix reaches 3 GW](https://www.munich-startup.de/en/news/entrix-reaches-3-gw-storage-additional-e43-million-for-europes-flexibility-market)
- [Solarserver: Enpal 2025 revenue €1.1 bn](https://www.solarserver.de/2026/01/29/enpal-erzielt-2025-umsatz-von-11-milliarden-euro/)
- [Solarserver: Enpal 30,000+ heat pumps](https://www.solarserver.de/2026/11/20/enpal-waermepumpe-ueber-30-000-installationen-seit-2023/)
- [pv magazine: Enpal opens its infrastructure to other players](https://www.pv-magazine.de/2026/06/18/enpal-stellt-seine-infrastruktur-anderen-marktteilnehmern-zur-verfuegung/)
- [Enpal: €367 m securitisation with M&G](https://www.corporate.enpal.com/pressemitteilungen/enpal-and-m-g-investments-successfully-close-third-public-residential-solar-and-heat-pump-securitisation-with-eu367-million-offering)

Competitors
- [pv magazine: 1KOMMA5° connects 500 MW VPP](https://www.pv-magazine.com/press-releases/1komma5-connects-500-mw-to-europes-largest-virtual-power-plant-flexibility-as-a-solution-for-cost-reduction-and-grid-stabilit)
- [Innobu: VPPs and AI battery storage in Germany 2026](https://www.innobu.com/en/articles/virtual-power-plants-ai-battery-storage-germany-2026.html)
- [ESS News: Kiwigrid launches pan-European VPP platform](https://www.ess-news.com/2026/06/08/kiwigrid-launches-pan-european-vpp-platform/)
- [Kraken: enercity and Kraken VPP](https://www.kraken.tech/press-releases/enercity-and-kraken-virtual-power-plant)
- [Energy-Storage.news: sonnen](https://www.energy-storage.news/sonnen-residential-batteries-ready-to-compete-with-fossil-fuels-and-nuclear)
- [Codibly: VPP software and flexibility aggregators in Europe](https://codibly.com/blog/uncategorized/virtual-power-plant-software-flexibility-aggregators-europe)
- [Voltalis group](https://group.voltalis.com/en/voltalis)
- [Voltalis: French Tech Next40, June 2026](https://group.voltalis.com/en/empty/voltalis-confirms-its-place-in-the-french-tech-next40-120-10907)
- [Voltalis presentation at the Energy Community](https://www.energy-community.org/dam/jcr:2d2e1409-49bb-4279-b0eb-748c5ed71fec/251113%20Voltalis%20-%20IEA%20RES%20Integration%20and%20Active%20Consumers%20Presentation%20Oliver%20Sartor%20.pdf)
- [Kurrant: tiko shuts down in France](https://kurrant.com/kurrantly-news/engie-subsidiary-tiko-shuts-down-in-france-leaving-thousands-without-smart-heating-controls/)
- [The Diplomat: Delta Green targets Romania](https://www.thediplomat.ro/2026/05/15/czech-startup-delta-green-targets-romanias-flexibility-market-as-renewable-energy-growth-accelerates/)
- [EEPES 2026 paper: aggregator access in Eastern Europe](https://www.e3s-conferences.org/articles/e3sconf/pdf/2026/45/e3sconf_eepes2026_02005.pdf)
- [Balkan Green Energy News: aggregators](https://balkangreenenergynews.com/tag/aggregators/)
- [Energo-Pro: aggregation via its VPP](https://www.energo-pro.bg/en/novini/energo-pro-startira-uslugi-po-agregirane-chrez-svoyata-virtualna-elektrocentrala)
