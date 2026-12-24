"""Replay engine tests. Run: python -m pytest -q
The key one poisons all future data with NaN: if anything leaked, the outputs would change."""
import copy, numpy as np, pandas as pd, pytest
from goldsim.replay import ReplayEngine, TF_SECONDS, tick_path

@pytest.fixture(scope="module")
def eng(): return ReplayEngine()
def ts(s): return int(pd.Timestamp(s).timestamp())
# sample dates spread over 2026: around typical big-event days, a quiet day, a Friday close
DATES = ["2026-01-09 13:25", "2026-03-18 17:55", "2026-05-12 12:25", "2026-08-21 20:40", "2026-11-04 09:00"]

def poisoned(e, t):
    """Copy of the engine where every M1 bar after the current minute, and every higher-TF
    candle that is not fully finished, is replaced by NaN."""
    p = copy.copy(e); p.m1 = {k: v.copy() for k, v in e.m1.items()}; p.tf = {}
    fut = p.m1["t"] > (int(t) // 60) * 60
    for col in ("open", "high", "low", "close", "volume", "spread"): p.m1[col][fut] = np.nan
    for k, d in e.tf.items():
        d2 = {c: v.copy() for c, v in d.items()}
        bad = d2["t"] + TF_SECONDS[k] > t        # candle still open or in the future
        for col in ("open", "high", "low", "close", "volume", "spread"): d2[col][bad] = np.nan
        p.tf[k] = d2
    p._cache_key = None
    return p

@pytest.mark.parametrize("date", DATES)
def test_no_future_leakage_all_timeframes(eng, date):
    rng = np.random.default_rng(1)
    e = copy.copy(eng); e.running = False; e.t = float(ts(date)); e._resolve()
    for _ in range(25):
        e.t += float(rng.integers(1, 5400)); e._resolve()
        p = poisoned(e, e.t)
        for tf in TF_SECONDS:
            real, pois = e.candles(tf, 300), p.candles(tf, 300)
            assert real == pois, f"{tf} changed when future data was poisoned at {e.t}"
            assert all(c["time"] <= e.t for c in real)               # no candle opens in the future
            assert all(np.isfinite(c["high"]) for c in real)
        assert e.state()["bid"] == p.state()["bid"]

def test_live_minute_reveals_gradually_and_reconciles(eng):
    e = copy.copy(eng); e.running = False
    start = ts("2026-03-18 17:55"); e.t = float(start)
    k = int(np.searchsorted(e.m1["t"], start))
    o, h, l, c = (e.m1[x][k] for x in ("open", "high", "low", "close"))
    e.t = float(start)                                   # second 0: only the open is known
    cd = e.candles("M1", 1)[-1]
    assert (cd["open"], cd["close"], cd["high"], cd["low"]) == (o, o, o, o)
    prev_h, prev_l = o, o
    for s in range(1, 60):                               # extremes only widen, stay inside the real H/L
        e.t = float(start + s); cd = e.candles("M1", 1)[-1]
        assert cd["high"] >= prev_h and cd["low"] <= prev_l and l <= cd["low"] and cd["high"] <= h
        prev_h, prev_l = cd["high"], cd["low"]
    assert (cd["open"], cd["high"], cd["low"], cd["close"]) == (o, h, l, c)   # second 59 == real bar
    e.t = float(start + 60)                              # next minute: that bar is now history, identical
    hist = e.candles("M1", 3)[-2]
    assert (hist["time"], hist["open"], hist["high"], hist["low"], hist["close"]) == (start, o, h, l, c)

def test_timeframe_forming_candle_matches_final(eng):
    e = copy.copy(eng); e.running = False
    hour = ts("2026-06-10 14:00")
    for tf in ("M5", "M15", "H1", "H4", "D1"):
        per = TF_SECONDS[tf]; end = (hour // per + 1) * per
        e.t = float(end - 1); last = e.candles(tf, 2)[-1]            # last second of the period
        e.t = float(end + 61); done = [c for c in e.candles(tf, 3) if c["time"] == last["time"]][0]
        for f in ("open", "high", "low", "close"):
            assert abs(last[f] - done[f]) < 1e-9, (tf, f, last[f], done[f])

def test_speed_and_pause_with_fake_clock():
    wall = [0.0]; e = ReplayEngine(clock=lambda: wall[0])
    e.start(ts("2026-03-18 17:55")); t0 = e.t
    wall[0] += 10; e.state(); assert abs(e.t - t0 - 10) < 1e-6          # 1x: 10 s -> 10 s
    e.set_speed(60); wall[0] += 10; e.state(); assert abs(e.t - t0 - 610) < 1e-6   # 60x
    e.pause(); t1 = e.t; wall[0] += 100; e.state(); assert e.t == t1    # paused: frozen
    e.resume(); e.set_speed(1); wall[0] += 5; e.state(); assert abs(e.t - t1 - 5) < 1e-6
    e.jump(3600); assert abs(e.t - t1 - 3605) < 1e-6

def test_weekend_is_skipped_not_replayed(eng):
    e = copy.copy(eng); e.running = False; e.events = []
    gaps = np.where(np.diff(e.m1["t"]) > 24 * 3600)[0]; i = gaps[3]
    e.t = float(e.m1["t"][i] + 30); e._resolve()                       # last minute before the weekend
    e._move(e.t + 120)                                                 # 2 minutes later -> market closed
    assert e.t == float(e.m1["t"][i + 1]) and any("skipped" in x for x in e.events)
    assert e.state()["market_open"]

def test_replay_is_deterministic(eng):
    a = tick_path(3000, 3003, 2998, 3001, 123456); b = tick_path(3000, 3003, 2998, 3001, 123456)
    assert (a == b).all() and a[0] == 3000 and a[59] == 3001 and a.max() == 3003 and a.min() == 2998

def test_tick_paths_always_valid(eng):
    m = eng.m1; idx = np.random.default_rng(5).integers(0, len(m["t"]), 3000)
    for k in idx:
        o, h, l, c = (m[x][k] for x in ("open", "high", "low", "close"))
        p = tick_path(o, h, l, c, int(m["t"][k]))
        assert p[0] == o and p[59] == c and p.max() == h and p.min() == l and len(p) == 60

def test_jump_to_next_news_and_no_backwards(eng):
    e = copy.copy(eng); e.running = False; e.news = np.array([ts("2026-03-18 18:00")]); e.t = float(ts("2026-03-18 12:00"))
    assert e.jump_to_next_news(60) == ts("2026-03-18 18:00") and e.t == ts("2026-03-18 17:59")
    before = e.t; e._move(before - 500); assert e.t == before
