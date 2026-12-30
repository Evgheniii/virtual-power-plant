from datetime import date, datetime, timedelta, timezone

from flexmeasures_vpp.prices import MARKETS, parse_opcom_csv, parse_opem_csv

UTC = timezone.utc


def test_opem_hours_start_at_local_midnight():
    text = '\ufeffInterval,Price,Volume\n1,"1,234.50",10\n2,"987.00",12\n'
    points = parse_opem_csv(text, date(2026, 12, 9))
    # Chisinau is UTC+2 in winter
    assert [p.start for p in points] == [datetime(2026, 12, 8, 22, tzinfo=UTC), datetime(2026, 12, 8, 23, tzinfo=UTC)]
    assert [p.price for p in points] == [1234.5, 987.0]
    assert all(p.duration == timedelta(hours=1) for p in points)


def test_opem_dst_day_has_23_hours():
    # 29 March 2026: clocks go forward, so hour 3 starts at 01:00 UTC (not 02:00 local + offset)
    text = "\n".join(f'{h},"{h}.0",1' for h in range(1, 24))
    points = parse_opem_csv(text, date(2026, 3, 29))
    assert len(points) == 23
    assert points[0].start == datetime(2026, 3, 28, 22, tzinfo=UTC)
    assert points[-1].start + points[-1].duration == datetime(2026, 3, 29, 21, tzinfo=UTC)


def test_opcom_quarter_hours():
    text = '"Zone","Interval","Price","Volume","Resolution"\n"Romania","1","100.5","5","PT15M"\n"Romania","2","90","5","PT15M"\n"Other","1","1","1","PT15M"\n'
    points = parse_opcom_csv(text, date(2026, 12, 9))
    assert [p.start for p in points] == [datetime(2026, 12, 8, 22, tzinfo=UTC), datetime(2026, 12, 8, 22, 15, tzinfo=UTC)]
    assert [p.price for p in points] == [100.5, 90.0]
    assert points[0].duration == timedelta(minutes=15)


def test_market_urls():
    assert MARKETS["md"].url_for(date(2026, 12, 9)).endswith("Data=2026-12-09&lang=en")
    assert "/9/12/2026/" in MARKETS["ro"].url_for(date(2026, 12, 9))
    assert MARKETS["md"].unit == "MDL/MWh"
