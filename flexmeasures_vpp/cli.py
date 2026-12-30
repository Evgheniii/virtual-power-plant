"""``flexmeasures vpp ...`` commands.

    add-market      create the asset and price sensor for a day-ahead market
    import-prices   download day-ahead prices into the market's price sensor
    add-boiler      register a boiler: asset with its tank parameters and sensors
    schedule        plan each boiler's heating against the prices
    listen          record meter readings and tank temperatures from MQTT
    dispatch        switch each boiler on or off according to its schedule
"""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone

import click
import timely_beliefs as tb
from flask import current_app
from sqlalchemy import select

from flexmeasures.data import db
from flexmeasures.data.models.generic_assets import GenericAsset, GenericAssetType
from flexmeasures.data.models.time_series import Sensor
from timely_beliefs import TimedBelief
from flexmeasures.data.services.data_sources import get_or_create_source
from flexmeasures.data.services.scheduling import make_schedule
from flexmeasures.data.services.utils import get_asset_or_sensor_ref
from flexmeasures.data.utils import save_to_db
from flexmeasures.utils.time_utils import server_now

from flexmeasures_vpp import vpp_bp
from flexmeasures_vpp import boiler as boiler_model
from flexmeasures_vpp import devices
from flexmeasures_vpp.prices import MARKETS, fetch_day

BOILER_TYPE = "boiler"
MARKET_TYPE = "day-ahead market"
SOURCE_NAME = "VPP plugin"
STEP = timedelta(minutes=15)


# Helpers --------------------------------------------------------------------------------------


def _asset_type(name: str) -> GenericAssetType:
    asset_type = db.session.execute(select(GenericAssetType).filter_by(name=name)).scalar_one_or_none()
    if asset_type is None:
        asset_type = GenericAssetType(name=name)
        db.session.add(asset_type)
        db.session.flush()
    return asset_type


def _sensor(asset: GenericAsset, name: str) -> Sensor:
    sensor = db.session.execute(
        select(Sensor).filter_by(generic_asset_id=asset.id, name=name)
    ).scalar_one_or_none()
    if sensor is None:
        raise click.ClickException(f"Asset {asset.id} ({asset.name}) has no sensor called '{name}'.")
    return sensor


def _add_sensor(asset: GenericAsset, name: str, unit: str, resolution: timedelta, **attributes) -> Sensor:
    sensor = Sensor(
        name=name,
        unit=unit,
        event_resolution=resolution,
        generic_asset=asset,
        timezone=asset.attributes.get("timezone", "Europe/Chisinau"),
        attributes=attributes,
    )
    db.session.add(sensor)
    return sensor


def _boilers(asset_ids: tuple[int, ...] = ()) -> list[GenericAsset]:
    query = select(GenericAsset).join(GenericAssetType).filter(GenericAssetType.name == BOILER_TYPE)
    if asset_ids:
        query = query.filter(GenericAsset.id.in_(asset_ids))
    return list(db.session.execute(query.order_by(GenericAsset.id)).scalars())


def _market_sensor(code: str) -> Sensor:
    market = MARKETS[code]
    sensor = db.session.execute(
        select(Sensor)
        .join(GenericAsset)
        .join(GenericAssetType)
        .filter(GenericAssetType.name == MARKET_TYPE, GenericAsset.name == market.operator)
        .filter(Sensor.name == "day-ahead price")
    ).scalar_one_or_none()
    if sensor is None:
        raise click.ClickException(f"No price sensor for {market.operator} yet: run 'flexmeasures vpp add-market --market {code}'.")
    return sensor


def _source():
    return get_or_create_source(SOURCE_NAME, source_type="script")


def _save(beliefs: list[TimedBelief]) -> str:
    if not beliefs:
        return "nothing to save"
    by_sensor: dict[int, list[TimedBelief]] = {}
    for belief in beliefs:
        by_sensor.setdefault(belief.sensor.id, []).append(belief)
    status = save_to_db([tb.BeliefsDataFrame(group) for group in by_sensor.values()])
    db.session.commit()
    return status


def _search(sensor: Sensor, start: datetime, end: datetime):
    """One value per event: each scheduling run is its own data source, and the newest plan wins."""
    return sensor.search_beliefs(
        event_starts_after=start, event_ends_before=end, most_recent_beliefs_only=True, one_deterministic_belief_per_event=True
    )


def _latest_value(sensor: Sensor, before: datetime, max_age: timedelta) -> float | None:
    bdf = _search(sensor, before - max_age, before)
    if bdf.empty:
        return None
    return float(bdf.sort_index(level="event_start")["event_value"].iloc[-1])


def _floor(moment: datetime, step: timedelta = STEP) -> datetime:
    epoch = datetime(2000, 1, 1, tzinfo=timezone.utc)
    return epoch + ((moment - epoch) // step) * step


# Markets and prices ---------------------------------------------------------------------------


@vpp_bp.cli.command("add-market")
@click.option("--market", type=click.Choice(sorted(MARKETS)), required=True, help="md = OPEM (Moldova), ro = OPCOM (Romania)")
def add_market(market: str):
    """Create the asset and 'day-ahead price' sensor for a market (public, no account)."""
    m = MARKETS[market]
    asset = db.session.execute(
        select(GenericAsset).join(GenericAssetType).filter(GenericAssetType.name == MARKET_TYPE, GenericAsset.name == m.operator)
    ).scalar_one_or_none()
    if asset is not None:
        click.echo(f"{m.operator} already exists (asset {asset.id}).")
        return
    timezone_name = "Europe/Chisinau" if market == "md" else "Europe/Bucharest"
    asset = GenericAsset(
        name=m.operator,
        generic_asset_type=_asset_type(MARKET_TYPE),
        attributes={"description": m.description, "timezone": timezone_name},
    )
    db.session.add(asset)
    db.session.flush()
    sensor = _add_sensor(asset, "day-ahead price", m.unit, m.resolution)
    db.session.commit()
    click.secho(f"Created {m.operator} (asset {asset.id}) with price sensor {sensor.id} in {m.unit}.", fg="green")


@vpp_bp.cli.command("import-prices")
@click.option("--market", type=click.Choice(sorted(MARKETS)), required=True)
@click.option("--from", "from_day", type=click.DateTime(["%Y-%m-%d"]), help="First delivery day (default: today)")
@click.option("--to", "to_day", type=click.DateTime(["%Y-%m-%d"]), help="Last delivery day (default: tomorrow)")
@click.option("--file", "csv_file", type=click.File(encoding="utf-8-sig"), help="Read one day's CSV export from a file instead of downloading it (needs --from)")
def import_prices(market: str, from_day: datetime | None, to_day: datetime | None, csv_file):
    """Download day-ahead prices and save them to the market's price sensor."""
    m = MARKETS[market]
    sensor = _market_sensor(market)
    today = server_now().date()
    day: date = from_day.date() if from_day else today
    last: date = to_day.date() if to_day else today + timedelta(days=1)
    source = _source()
    beliefs = []
    if csv_file is not None:
        if from_day is None:
            raise click.UsageError("--file needs --from, the delivery day of the export.")
        last = day
    while day <= last:
        try:
            points = m.parse(csv_file.read(), day) if csv_file is not None else fetch_day(m, day)
        except OSError as e:
            click.secho(f"{day}: download failed ({e})", fg="yellow")
            points = []
        if not points:
            click.echo(f"{day}: no prices published (yet)")
        # Prices are known from the auction, held at noon local time the day before delivery
        published = datetime.combine(day - timedelta(days=1), datetime.min.time()).replace(tzinfo=timezone.utc) + timedelta(hours=11)
        for p in points:
            beliefs.append(
                TimedBelief(sensor=sensor, source=source, event_start=p.start, belief_time=min(published, p.start), event_value=p.price)
            )
        day += timedelta(days=1)
    click.echo(f"{len(beliefs)} prices: {_save(beliefs)}")


# Boilers --------------------------------------------------------------------------------------


@vpp_bp.cli.command("add-boiler")
@click.option("--name", required=True)
@click.option("--account-id", type=int, required=True, help="The customer's FlexMeasures account")
@click.option("--market", type=click.Choice(sorted(MARKETS)), default="md", show_default=True, help="Prices to schedule against")
@click.option("--plug", required=True, help="zigbee2mqtt device name or address of the smart plug, e.g. 0xa4c138e3cf2b1eba")
@click.option("--temperature-topic", default=None, help="MQTT topic of the tank sensor, e.g. esp32c3/boilertemperature")
@click.option("--litres", type=float, default=80.0, show_default=True)
@click.option("--heater-kw", type=float, default=2.0, show_default=True)
@click.option("--t-min", type=float, default=40.0, show_default=True, help="°C")
@click.option("--t-max", type=float, default=65.0, show_default=True, help="°C")
@click.option("--t-ambient", type=float, default=20.0, show_default=True, help="°C")
@click.option("--cooling-at-60", type=float, default=0.8, show_default=True, help="°C per hour")
@click.option("--latitude", type=float, default=None)
@click.option("--longitude", type=float, default=None)
def add_boiler(name, account_id, market, plug, temperature_topic, litres, heater_kw, t_min, t_max, t_ambient, cooling_at_60, latitude, longitude):
    """Register a boiler with its tank parameters, device addresses and sensors."""
    spec = boiler_model.BoilerSpec(litres, heater_kw, t_min, t_max, t_ambient, cooling_at_60)
    asset = GenericAsset(
        name=name,
        account_id=account_id,
        generic_asset_type=_asset_type(BOILER_TYPE),
        latitude=latitude,
        longitude=longitude,
        attributes={
            **spec.to_attributes(),
            "market": market,
            "plug": plug,
            "temperature_topic": temperature_topic,
            "timezone": "Europe/Chisinau" if market == "md" else "Europe/Bucharest",
        },
    )
    db.session.add(asset)
    db.session.flush()
    schedule = _add_sensor(asset, "heating schedule", "kW", STEP, consumption_is_positive=True)
    measured = _add_sensor(asset, "measured power", "kW", timedelta(0), consumption_is_positive=True)
    temperature = _add_sensor(asset, "tank temperature", "°C", timedelta(0))
    db.session.commit()
    click.secho(
        f"Created boiler '{name}' (asset {asset.id}): schedule sensor {schedule.id}, measured power {measured.id}, "
        f"tank temperature {temperature.id}. Usable heat {spec.usable_kwh:.2f} kWh between {t_min} and {t_max} °C.",
        fg="green",
    )


def _usage_forecast(asset: GenericAsset, spec: boiler_model.BoilerSpec, start: datetime, duration: timedelta, days: int = 7) -> list[tuple[datetime, float]]:
    """Expected hot-water draws per slot: the same slot's average consumption over the last days."""
    measured = _sensor(asset, "measured power")
    bdf = _search(measured, start - timedelta(days=days), start)
    if bdf.empty:
        return []
    series = bdf.reset_index().set_index("event_start")["event_value"].astype(float)
    # FlexMeasures returns times in the sensor's time zone; group and look up slots in UTC
    series.index = series.index.tz_convert("UTC")
    series = series.resample(STEP).mean().ffill()
    profile = series.groupby([series.index.hour, series.index.minute]).mean()
    temperatures = _search(_sensor(asset, "tank temperature"), start - timedelta(days=days), start)
    usual = float(temperatures["event_value"].median()) if not temperatures.empty else (spec.t_min + spec.t_max) / 2
    slots, kw = [], []
    slot = start
    while slot < start + duration:
        slots.append(slot)
        kw.append(float(profile.get((slot.hour, slot.minute), 0.0)))
        slot += STEP
    return list(zip(slots, boiler_model.hot_water_usage_kw(kw, spec, usual)))


@vpp_bp.cli.command("schedule")
@click.option("--asset-id", "asset_ids", type=int, multiple=True, help="Boiler(s) to schedule (default: all)")
@click.option("--start", type=click.DateTime(), default=None, help="UTC start (default: now, rounded down to 15 minutes)")
@click.option("--duration", type=int, default=24, show_default=True, help="Hours")
@click.option("--temperature", type=float, default=None, help="Tank temperature at the start, if no sensor reading is available")
@click.option("--full-by", default=None, help="Local time by which the tank must be full each day, e.g. 18:00")
@click.option("--keep-level/--no-keep-level", default=True, show_default=True, help="End the plan at least as warm as it starts")
@click.option("--dry-run", is_flag=True)
def schedule(asset_ids, start, duration, temperature, full_by, keep_level, dry_run):
    """Plan each boiler's heating in the cheapest slots that keep its tank between t_min and t_max."""
    start = _floor(start.replace(tzinfo=timezone.utc) if start else server_now())
    horizon = timedelta(hours=duration)
    for asset in _boilers(asset_ids):
        spec = boiler_model.BoilerSpec.from_attributes(asset.attributes)
        # The newest reading up to now (which may lie inside the current slot), or up to a later start
        t_now = _latest_value(_sensor(asset, "tank temperature"), max(start, server_now()), timedelta(hours=1))
        if t_now is None:
            t_now = temperature
        if t_now is None:
            click.secho(f"{asset.name}: no tank temperature in the last hour; assuming the tank is full.", fg="yellow")
            t_now = spec.t_max
        moments = []
        if full_by:
            from zoneinfo import ZoneInfo

            tz = ZoneInfo(asset.attributes.get("timezone", "Europe/Chisinau"))
            hh, mm = (int(x) for x in full_by.split(":"))
            local = start.astimezone(tz)
            for d in range(duration // 24 + 2):
                moment = datetime.combine(local.date() + timedelta(days=d), datetime.min.time(), tz).replace(hour=hh, minute=mm)
                if start < moment <= start + horizon:
                    moments.append(moment.astimezone(timezone.utc))
        model = boiler_model.flex_model(
            spec,
            t_now,
            STEP,
            usage=_usage_forecast(asset, spec, start, horizon),
            full_by=moments,
            end=start + horizon if keep_level else None,
        )
        power = _sensor(asset, "heating schedule")
        model["sensor"] = power.id
        context = {"consumption-price": {"sensor": _market_sensor(asset.attributes.get("market", "md")).id}}
        result = make_schedule(
            asset_or_sensor=get_asset_or_sensor_ref(power),
            start=start,
            end=start + horizon,
            resolution=STEP,
            belief_time=server_now(),
            flex_model=model,
            flex_context=context,
            scheduler_specs={"module": "flexmeasures.data.models.planning.storage", "class": "StorageScheduler"},
            dry_run=dry_run,
        )
        computed = sum(o["num-computed-beliefs"] for o in result["outputs"])
        recorded = sum(o["num-recorded-beliefs"] for o in result["outputs"])
        click.secho(f"{asset.name}: tank at {t_now:.1f} °C, computed {computed} slots, recorded {recorded}.", fg="green")


# Devices --------------------------------------------------------------------------------------


def _mqtt_client():
    import paho.mqtt.client as mqtt

    def setting(name: str, default=None):
        # flexmeasures.cfg first; environment variables as a fallback (FlexMeasures itself only
        # reads its own settings from the environment, not those of plugins)
        return current_app.config.get(name) or os.environ.get(name) or default

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    if setting("VPP_MQTT_USER"):
        client.username_pw_set(setting("VPP_MQTT_USER"), setting("VPP_MQTT_PASSWORD"))
    client.connect(setting("VPP_MQTT_HOST", "localhost"), int(setting("VPP_MQTT_PORT", 1883)), 60)
    return client


@vpp_bp.cli.command("listen")
def listen():
    """Record meter readings (as average power) and tank temperatures from MQTT. Runs until stopped."""
    routes: dict[str, tuple[str, GenericAsset]] = {}
    for asset in _boilers():
        routes[f"zigbee2mqtt/{asset.attributes['plug']}"] = ("meter", asset)
        if asset.attributes.get("temperature_topic"):
            routes[asset.attributes["temperature_topic"]] = ("temperature", asset)
    if not routes:
        raise click.ClickException("No boilers registered: run 'flexmeasures vpp add-boiler' first.")
    source = _source()
    last_reading: dict[int, devices.MeterReading] = {}
    app = current_app._get_current_object()

    def on_connect(client, userdata, flags, reason_code, properties=None):
        for topic in routes:
            client.subscribe(topic)
        click.echo(f"Listening to {len(routes)} topics")

    def on_message(client, userdata, msg):
        kind, asset = routes.get(msg.topic, (None, None))
        with app.app_context():
            asset = db.session.merge(asset)
            if kind == "meter":
                reading = devices.parse_zigbee2mqtt(msg.payload)
                if reading is None:
                    return
                previous = last_reading.get(asset.id)
                last_reading[asset.id] = reading
                kw = devices.average_power_kw(previous, reading) if previous else None
                if kw is not None:
                    _save([TimedBelief(sensor=_sensor(asset, "measured power"), source=source, event_start=reading.at, belief_time=reading.at, event_value=kw)])
            elif kind == "temperature":
                value = devices.parse_temperature(msg.payload)
                if value is not None:
                    now = server_now().replace(microsecond=0)
                    _save([TimedBelief(sensor=_sensor(asset, "tank temperature"), source=source, event_start=now, belief_time=now, event_value=value)])

    client = _mqtt_client()
    client.on_connect = on_connect
    client.on_message = on_message
    client.loop_forever()


@vpp_bp.cli.command("dispatch")
@click.option("--asset-id", "asset_ids", type=int, multiple=True, help="Boiler(s) to switch (default: all)")
@click.option("--dry-run", is_flag=True, help="Print the commands without sending them")
def dispatch(asset_ids, dry_run):
    """Switch each boiler on or off for the current 15-minute slot of its schedule (run every few minutes)."""
    now = server_now()
    slot = _floor(now)
    client = None if dry_run else _mqtt_client()
    for asset in _boilers(asset_ids):
        spec = boiler_model.BoilerSpec.from_attributes(asset.attributes)
        bdf = _search(_sensor(asset, "heating schedule"), slot, slot + STEP)
        if bdf.empty:
            # No plan: leave the boiler to its own thermostat rather than risk cold water
            command = "ON"
            reason = "no schedule for this slot, fallback to thermostat"
        else:
            planned = abs(float(bdf["event_value"].iloc[-1]))
            command = devices.command_for(planned, spec.heater_kw)
            reason = f"planned {planned:.2f} kW"
        topic, payload = devices.set_topic(asset.attributes["plug"]), devices.set_payload(command)
        click.echo(f"{asset.name}: {command} ({reason}) -> {topic} {payload}")
        if client is not None:
            client.publish(topic, payload, qos=1).wait_for_publish(timeout=10)
    if client is not None:
        client.disconnect()
