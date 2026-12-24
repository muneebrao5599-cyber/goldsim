"""News calendar tests: no future leakage of actual/previous, CSV import, news effects on spread/leverage/slippage."""
import numpy as np, pandas as pd, pytest
from goldsim.news import NewsCalendar, NewsError
from goldsim.rules import MarketRules, load_json
from goldsim.replay import ReplayEngine

def ts(s): return int(pd.Timestamp(s).timestamp())

@pytest.fixture()
def cal(tmp_path):
    (tmp_path / "fomc.csv").write_text("time_utc,event,currency,impact,forecast,previous,actual,source\n"
        "2026-03-18 18:00:00,FOMC Interest Rate Decision,USD,high,,,,fed\n"
        "2026-03-20 12:30:00,Test Future Event,USD,medium,1.1%,0.9%,SECRET-ACTUAL,file\n"
        "2026-03-10 12:30:00,Past Event,USD,low,1%,2%,3%,file\n")
    return NewsCalendar(str(tmp_path))

def test_future_actuals_never_returned(cal):
    now = ts("2026-03-19 00:00")
    assert all(e["t"] <= now for e in cal.released(now))
    up = cal.upcoming(now)
    assert up and up[0]["event"] == "Test Future Event"
    assert up[0]["actual"] == "" and up[0]["previous"] == "" and up[0]["forecast"] == "1.1%"      # forecast is public in advance
    assert "SECRET-ACTUAL" not in str(up) and "SECRET-ACTUAL" not in str(cal.released(now))
    after = ts("2026-03-20 12:30")                                                               # at release time it appears
    assert cal.released(after)[-1]["actual"] == "SECRET-ACTUAL"

def test_every_time_released_equals_prefix(cal):
    for now in (ts("2026-03-01"), ts("2026-03-18 18:00"), ts("2026-04-01")):
        n = cal.released_count(now); assert len(cal.released(now)) == n and all(cal.times[:n] <= now) and all(cal.times[n:] > now)

def test_import_validation_and_override(cal):
    n, warn = cal.import_csv("time_utc,event,impact,forecast\n2026-03-18 18:00:00,FOMC Interest Rate Decision,high,4.50%\nbad time,x,high,\n2026-04-02 12:30:00,Jobless Claims,weird,210K\n")
    assert n == 2 and len(warn) == 2
    r = [e for e in cal.released(ts("2026-03-19")) if e["event"].startswith("FOMC")][0]
    assert r["forecast"] == "4.50%" and r["source"] == "custom import"                           # custom wins on same time+event
    assert cal.upcoming(ts("2026-03-30"))[0]["impact"] == "medium"                               # bad impact -> medium
    with pytest.raises(NewsError): cal.import_csv("foo,bar\n1,2")
    with pytest.raises(NewsError): cal.import_csv("time_utc,event\nnope,x")
    n2, _ = cal.import_csv("time_utc,event\n2026-04-02 12:30:00,Jobless Claims\n"); assert len(cal.df) == 4   # FOMC overridden + new claims row; same key replaced, not duplicated

def test_real_fomc_calendar_is_sane():
    c = NewsCalendar()
    f = c.df[c.df["event"].str.contains("FOMC")]
    assert len(f) >= 80 and f["time_utc"].str[11:16].isin(["18:00", "19:00"]).all()             # 14:00 New York = 18:00 / 19:00 UTC
    assert "2026-03-18 18:00:00" in set(f["time_utc"]) and "2018-08-01 18:00:00" in set(f["time_utc"])

def test_news_effects_on_spread_leverage_slippage_with_real_dates():
    e = ReplayEngine(); r = MarketRules(load_json("config/rules.json"), e.m1["t"]); c = NewsCalendar()
    r.set_events(c.times, c.df["impact"].to_numpy())
    f = ts("2026-03-18 18:00")                                                                     # FOMC decision
    quiet = r.spread_multiplier(np.array([ts("2026-03-18 14:00")]))[0]
    at = r.spread_multiplier(np.array([f + 60]))[0]; before = r.spread_multiplier(np.array([f - 120]))[0]; late = r.spread_multiplier(np.array([f + 40 * 60]))[0]
    assert at >= 8 * quiet * 0.95 and before >= 6 * quiet and late < 3 * quiet                    # wide around it, normal again later
    assert r.leverage_cap(f - 10 * 60) == 100 and r.leverage_cap(f + 5 * 60) == 100 and r.leverage_cap(f + 30 * 60) is None
    assert r.slippage_mult(f + 30) == 5.0 and r.slippage_mult(f + 3600) == 1.0
    r.cfg["news"]["enabled"] = False                                                               # master switch
    assert r.leverage_cap(f) is None and r.slippage_mult(f) == 1.0
    r.cfg["news"]["enabled"] = True

def test_next_news_jump_uses_calendar():
    e = ReplayEngine(); c = NewsCalendar(); e.news = c.jump_times()
    e.start(ts("2026-03-18 12:00")); e.running = False
    nxt = int(e.news[e.news > ts("2026-03-18 12:00") + 61][0])                                   # first high/medium event after the start
    assert e.jump_to_next_news(60) == nxt and e.t == nxt - 60
    assert e.jump_to_next_news(60) > nxt                                                         # asking again moves on to the following one

def test_real_data_values_and_no_leak_around_nfp():
    c = NewsCalendar()
    nfp = ts("2018-06-01 12:30")
    before = c.upcoming(nfp - 120, horizon_days=1)
    row = [e for e in before if e["event"] == "Non-Farm Payrolls"][0]
    assert row["actual"] == "" and row["previous"] == ""                                       # hidden until released
    assert not any(e["t"] > nfp - 120 for e in c.released(nfp - 120))
    after = [e for e in c.released(nfp + 60) if e["event"] == "Non-Farm Payrolls"][-1]
    assert after["actual"] == "+223K" and after["previous"] == "+159K"                         # May 2018 payrolls, as first published
    cpi = [e for e in c.released(ts("2018-06-12 13:00")) if e["event"] == "CPI y/y"][-1]; assert cpi["actual"] == "2.8%"
    f = [e for e in c.released(ts("2018-06-13 19:00")) if e["event"].startswith("FOMC")][-1]; assert (f["previous"], f["actual"]) == ("1.75%", "2.00%")
    g = [e for e in c.released(ts("2018-04-27 13:00")) if e["event"].startswith("GDP")][-1]; assert g["event"].endswith("(advance)") and g["actual"] == "2.3%"
