"""Phase 4 tests: account types, leverage, spread model, slippage, delay, swap. Uses the real replay engine."""
import numpy as np, pandas as pd, pytest
from goldsim.replay import ReplayEngine
from goldsim.rules import MarketRules, load_json
from goldsim.trading import Broker, load_cfg, TradeError
from goldsim.account import AccountManager

def ts(s): return int(pd.Timestamp(s).timestamp())

@pytest.fixture(scope="module")
def env(tmp_path_factory):
    e = ReplayEngine(); r = MarketRules(load_json("config/rules.json"), e.m1["t"])
    b = Broker(e, load_cfg(), r)
    m = AccountManager(e, b, r, user_path=str(tmp_path_factory.mktemp("cfg") / "user.json"))
    return e, r, b, m

def setup(env, when, **settings):
    e, r, b, m = env
    base = dict(balance=100000, account_type="Standard", leverage=200, spread_mode="fixed", fixed_spread=0.20,
                slippage="off", delay="off", swap=False); base.update(settings)
    m.apply(base, reset=True); r.set_events([], [])
    e.start(ts(when)); e.running = False; b.reset(base["balance"])
    return e, r, b, m

def test_account_types_commission_and_spread(env):
    e, r, b, m = setup(env, "2026-03-18 14:00", account_type="Raw Spread", fixed_spread=None)   # type's own fixed spread 0.06
    q = e.quote(); assert q[2] - q[1] == pytest.approx(0.06)
    p = b.place("buy", 1.0); row = b.close_position(p["id"])
    assert row["commission"] == pytest.approx(-7.0)                          # 3.5 per side x 2
    assert b.balance == pytest.approx(100000 - 0.06 * 100 - 7.0)             # spread cost + commission
    e, r, b, m = setup(env, "2026-03-18 14:00", account_type="Standard", fixed_spread=None)
    p = b.place("buy", 1.0); b.close_position(p["id"]); assert b.balance == pytest.approx(100000 - 0.20 * 100)   # no commission

@pytest.mark.parametrize("lev", [2, 5, 100, 500, 1000, 2000, "unlimited"])
def test_leverage_options_margin(env, lev):
    e, r, b, m = setup(env, "2026-03-18 14:00", leverage=lev)
    p = b.place("buy", 0.10); expect = 0.10 * 100 * p["open_price"] / (10 ** 9 if lev == "unlimited" else lev)
    assert p["margin"] == pytest.approx(expect, rel=1e-9)

def test_leverage_rejects_too_big_for_low_leverage(env):
    e, r, b, m = setup(env, "2026-03-18 14:00", leverage=2, balance=1000)
    with pytest.raises(TradeError, match="Not enough money"): b.place("buy", 0.1)

def test_variable_spread_model(env):
    e, r, b, m = setup(env, "2026-03-18 14:00", spread_mode="variable", account_type="Standard")
    fn = e.spread_fn
    mid = fn(np.array([ts("2026-03-18 14:00")]), 0)[0]                        # NY morning, liquid
    roll = fn(np.array([ts("2026-03-18 21:03")]), 0)[0]                       # NY 17:00 (EDT) + 3 min
    night = fn(np.array([ts("2026-03-18 22:30")]), 0)[0]
    assert mid == pytest.approx(0.20, abs=0.05) and roll >= 3 * mid and night > mid
    reopen = int(r.reopen_t[r.reopen_t > ts("2026-03-01")][0]); assert fn(np.array([reopen + 60]), 0)[0] >= 2 * mid
    secs = np.arange(ts("2026-03-18 14:00"), ts("2026-03-18 14:00") + 3600)
    v = fn(secs, 0); assert v.min() >= 0.10 and v.max() < 0.35                  # Standard floor, only modest wobble
    assert (fn(secs, 0) == v).all()                                           # deterministic
    z, *_ = (setup(env, "2026-03-18 14:00", account_type="Zero", spread_mode="variable")); assert z.spread_fn(secs, 0).min() == 0.0

def test_fixed_spread_override_and_state(env):
    e, r, b, m = setup(env, "2026-03-18 14:00", spread_mode="fixed", fixed_spread=0.33)
    _, bid, ask = e.quote(); assert ask - bid == pytest.approx(0.33)

def test_news_widens_spread_cuts_leverage_and_scales_slippage(env):
    e, r, b, m = setup(env, "2026-03-18 12:50", spread_mode="variable")
    r.set_events([ts("2026-03-18 13:00")], ["high"])
    quiet = e.spread_fn(np.array([ts("2026-03-18 12:30")]), 0)[0]
    news = e.spread_fn(np.array([ts("2026-03-18 13:01")]), 0)[0]; assert news >= 6 * quiet
    e.t = float(ts("2026-03-18 12:50")); b.t = int(e.t); assert b._leverage() == 100        # 15 min before a high-impact event
    e.t = float(ts("2026-03-18 13:30")); b.t = int(e.t); assert b._leverage() == 200        # all clear again
    assert r.slippage_mult(ts("2026-03-18 13:01")) == 5.0 and r.slippage_mult(ts("2026-03-18 14:30")) == 1.0

def test_slippage_off_exact_small_and_realistic_bounded(env):
    for mode, cap in (("off", 0.0), ("small", 0.08), ("realistic", 0.40)):
        e, r, b, m = setup(env, "2026-03-18 14:00", slippage=mode)
        _, bid, ask = e.quote(); diffs = []
        for k in range(30):
            e.jump(30); _, bid, ask = e.quote(); p = b.place("buy", 0.01); diffs.append(p["open_price"] - ask); b.close_position(p["id"])
        assert max(abs(d) for d in diffs) <= cap + 1e-9, mode
        if mode == "off": assert all(d == 0 for d in diffs)
        else: assert any(d != 0 for d in diffs) and any(d > 0 for d in diffs) and any(d < 0 for d in diffs)

def test_slippage_is_deterministic_and_sl_slips_adversely(env):
    runs = []
    for _ in range(2):
        e, r, b, m = setup(env, "2026-03-18 12:00", slippage="realistic")
        _, bid, ask = e.quote(); p = b.place("buy", 0.1, sl=round(ask - 2, 3)); e.jump(3 * 3600)
        runs.append([(c["reason"], c["close_price"]) for c in b.closed])
    assert runs[0] == runs[1] and runs[0][0][0] == "sl" and runs[0][0][1] <= round(ask - 2, 3)

def test_execution_delay_fills_later_at_later_price(env):
    e, r, b, m = setup(env, "2026-03-18 14:00", delay="realistic")
    t0, bid, ask = e.quote(); res = b.place("buy", 0.1)
    assert res["queued"] and 1 <= res["exec_in"] <= 3 and not b.positions
    e.jump(6)
    p = list(b.positions.values())[0]
    assert p["open_time"] == t0 + res["exec_in"]
    asks = {int(s): a for secs, bids, asks_ in e.tick_stream(t0 - 1, t0 + 6) for s, a in zip(secs, asks_)}
    assert p["open_price"] == pytest.approx(asks[p["open_time"]])            # filled at the price of that later second

def test_swap_wednesday_triple_thursday_single_short_zero(env):
    e, r, b, m = setup(env, "2026-03-18 20:00", swap=True)                   # Wednesday; NY 17:00 EDT = 21:00 UTC
    p = b.place("buy", 0.10); s = b.place("sell", 0.10); bal = b.balance; e.jump(3 * 3600)
    assert b.positions[p["id"]]["swap"] == pytest.approx(-477.8 * 0.1 * 0.10 * 3)       # -14.334 (triple day)
    assert b.positions[s["id"]]["swap"] == 0.0 and b.balance == pytest.approx(bal - 14.334)
    e, r, b, m = setup(env, "2026-03-19 20:00", swap=True); p = b.place("buy", 0.10); e.jump(3 * 3600)    # Thursday
    assert b.positions[p["id"]]["swap"] == pytest.approx(-477.8 * 0.1 * 0.10)
    e, r, b, m = setup(env, "2026-03-18 20:00", swap=False); p = b.place("buy", 0.10); e.jump(3 * 3600)
    assert b.positions[p["id"]]["swap"] == 0.0

def test_swap_over_weekend_equals_stepping_and_ends_in_closed_record(env):
    res = []
    for mode in ("jump", "steps"):
        e, r, b, m = setup(env, "2026-03-20 20:00", swap=True); p = b.place("buy", 0.10)
        end = ts("2026-03-24 12:00")                                          # Tuesday 12:00 UTC
        if mode == "jump": e.jump(end - e.t)
        else:
            while e.t < end: e.jump(min(3600, end - e.t))
        res.append((round(b.balance, 4), round(b.positions[p["id"]]["swap"], 4)))
    assert res[0] == res[1] and res[0][1] == pytest.approx(-477.8 * 0.1 * 0.1 * 2)   # Friday + Monday rollovers, no weekend charge
    row = b.close_position(p["id"]); assert row["swap"] == pytest.approx(-9.556, abs=0.01)

def test_changing_settings_validates_and_resets_balance_only_when_changed(env):
    e, r, b, m = setup(env, "2026-03-18 14:00", balance=5000)
    b.place("buy", 0.1); m.apply({"leverage": 500}); assert len(b.positions) == 1           # live change keeps positions
    m.apply({"balance": 7000}); assert not b.positions and b.balance == 7000                  # new balance = new account
    from goldsim.account import SettingsError
    for bad in ({"leverage": 3}, {"account_type": "Gold"}, {"slippage": "wild"}, {"balance": 0}, {"fixed_spread": -1}):
        with pytest.raises(SettingsError): m.apply(bad)
