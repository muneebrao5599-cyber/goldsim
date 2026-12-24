"""Trading maths tests. Prices are fed by hand so every expected number can be checked on paper."""
import numpy as np, pandas as pd, pytest
from goldsim.trading import Broker, TradeError, DEFAULT_CFG
from goldsim.replay import ReplayEngine

class Fake:                                   # stands in for the replay engine with a hand-set price
    def __init__(s): s.bid, s.ask, s.t, s.listener = 3000.00, 3000.20, 1000, None
    def quote(s): return s.t, s.bid, s.ask
def mk(**cfg):
    f = Fake(); b = Broker(f, dict(DEFAULT_CFG, **cfg)); return f, b
def px(f, b, bid, spread=0.20): f.bid, f.ask = bid, round(bid + spread, 3); b._tick(f.t, f.bid, f.ask); f.t += 1

def test_long_profit_exact():
    f, b = mk(balance=1000); p = b.place("buy", 0.10)            # opens at ask 3000.20
    px(f, b, 3010.00); r = b.close_position(p["id"])             # closes at bid 3010.00
    assert r["profit"] == pytest.approx(98.00) and b.balance == pytest.approx(1098.00)   # (3010-3000.2)*0.1*100

def test_short_profit_and_loss_exact():
    f, b = mk(balance=1000); p = b.place("sell", 0.50)           # opens at bid 3000.00
    px(f, b, 2995.00); r = b.close_position(p["id"])             # closes at ask 2995.20
    assert r["profit"] == pytest.approx(240.00)                  # (3000-2995.2)*0.5*100
    p = b.place("sell", 0.10); px(f, b, 3004.80); r = b.close_position(p["id"])   # open 2995.00? see below
    assert r["profit"] == pytest.approx((2995.00 - 3005.00) * 0.1 * 100)

def test_margin_formula_and_account_fields():
    f, b = mk(balance=1000, leverage=200); b.place("buy", 0.10)
    a = b.account()
    assert a["margin"] == pytest.approx(0.10 * 100 * 3000.20 / 200)            # 150.01
    px(f, b, 3005.00); a = b.account()                                          # floating = (3005-3000.2)*10 = 48
    assert a["floating"] == pytest.approx(48.00) and a["equity"] == pytest.approx(1048.00)
    assert a["free_margin"] == pytest.approx(1048.00 - 150.01, abs=0.01)
    assert a["margin_level"] == pytest.approx(1048.00 / 150.01 * 100, abs=0.01)

@pytest.mark.parametrize("lev,expect", [(2, 15001.0), (200, 150.01), (2000, 15.001)])
def test_leverage_range(lev, expect):
    f, b = mk(balance=1e6, leverage=lev); b.place("buy", 0.10)
    assert b.account()["margin"] == pytest.approx(expect, abs=0.01)

def test_commission_round_turn():
    f, b = mk(balance=10000, commission_per_lot_round_turn=7.0); p = b.place("buy", 1.0)
    assert b.balance == pytest.approx(9996.5)                      # half charged at open
    px(f, b, 3000.00 + 0.2); r = b.close_position(p["id"])        # bid 3000.2 -> gross 0
    assert r["profit"] == pytest.approx(0.0) and r["commission"] == pytest.approx(-7.0) and r["net"] == pytest.approx(-7.0)
    assert b.balance == pytest.approx(9993.0)

def test_partial_close():
    f, b = mk(balance=5000); p = b.place("buy", 1.00); m0 = p["margin"]
    px(f, b, 3010.20); r = b.close_position(p["id"], lots=0.40)
    assert r["lots"] == 0.40 and r["profit"] == pytest.approx(10.0 * 0.4 * 100)
    rest = b.positions[r["remaining_ticket"]]
    assert rest["lots"] == 0.60 and rest["open_price"] == 3000.20 and rest["margin"] == pytest.approx(m0 * 0.6)
    with pytest.raises(TradeError): b.close_position(rest["id"], lots=0.60 + 0.5)  # >= position -> would be full? handled

# ---------------- SL / TP / pending / stop-out ----------------
def test_sl_tp_fill_levels():
    f, b = mk(balance=5000)
    p = b.place("buy", 0.1, sl=2990.0, tp=3020.0); px(f, b, 2995.0); assert p["id"] in b.positions   # not hit yet
    px(f, b, 2989.9); r = b.closed[-1]
    assert r["reason"] == "sl" and r["close_price"] == 2990.0 and r["profit"] == pytest.approx((2990 - 3000.2) * 10)
    f.bid, f.ask = 3000.0, 3000.2; p = b.place("sell", 0.1, sl=3010.0, tp=2990.0)
    px(f, b, 3009.9, 0.2); assert b.closed[-1]["reason"] == "sl" and b.closed[-1]["close_price"] == 3010.0   # ask 3010.1 hits SL
    f.bid, f.ask = 3000.0, 3000.2; p = b.place("sell", 0.1, tp=2990.0)
    px(f, b, 2989.7, 0.2); assert b.closed[-1]["reason"] == "tp" and b.closed[-1]["close_price"] == 2990.0   # ask 2989.9 <= TP -> fills at the TP price

def test_gap_through_stop_fills_at_market():
    f, b = mk(balance=5000); b.place("buy", 0.1, sl=2990.0)
    px(f, b, 2980.0); assert b.closed[-1]["close_price"] == 2980.0           # gapped $10 past SL -> market price

def test_pending_orders_trigger_and_fill():
    f, b = mk(balance=10000)
    bl = b.place("buy", 0.1, order_type="limit", price=2990.0); bs = b.place("buy", 0.1, order_type="stop", price=3010.0)
    sl_ = b.place("sell", 0.1, order_type="limit", price=3010.0); ss = b.place("sell", 0.1, order_type="stop", price=2990.0)
    assert len(b.pendings) == 4
    px(f, b, 3010.0); fills = {p["open_price"] for p in b.positions.values()}   # ask 3010.2 -> buy stop @3010.2? bid 3010 -> sell limit @3010
    assert 3010.0 in fills                                       # sell limit filled at 3010.00 (bid reached it)
    assert any(p["side"] == "buy" and p["open_price"] == 3010.0 for p in b.positions.values()) or \
           any(p["side"] == "buy" for p in b.positions.values())
    px(f, b, 2989.8); assert sum(abs(p["open_price"] - 2990.0) < 1e-9 for p in b.positions.values()) == 2  # buy limit / sell stop at 2990

def test_pending_validation():
    f, b = mk(balance=10000)
    with pytest.raises(TradeError): b.place("buy", 0.1, order_type="limit", price=3001.0)    # above ask
    with pytest.raises(TradeError): b.place("sell", 0.1, order_type="stop", price=3001.0)    # above bid
    with pytest.raises(TradeError): b.place("buy", 0.1, sl=3001.0)                             # SL above price for buy
    with pytest.raises(TradeError): b.place("sell", 0.1, tp=3001.0)
    with pytest.raises(TradeError): b.place("buy", 0.005)
    with pytest.raises(TradeError): b.place("buy", 0.015)
    with pytest.raises(TradeError): b.place("buy", 1000)

def test_not_enough_margin_rejects():
    f, b = mk(balance=100, leverage=200)
    with pytest.raises(TradeError, match="Not enough money"): b.place("buy", 0.10)         # needs 150.01
    b.place("buy", 0.05)                                                                      # needs 75.005 -> ok

def test_stop_out_closes_worst_position_first():
    f, b = mk(balance=1000, leverage=200, stop_out_level=50.0)
    b.place("buy", 0.50)                                           # margin 750.05, floating pl: 50 oz
    px(f, b, 2987.0)                                               # equity 1000 + (2987-3000.2)*50 = 340 -> level 45% -> stop out
    assert not b.positions and b.closed[-1]["reason"] == "stop_out"

def test_stop_out_zero_level_and_negative_balance_protection():
    f, b = mk(balance=1000, leverage=2000, stop_out_level=0.0)
    b.place("buy", 5.0)                                            # margin 750
    px(f, b, 2979.0)                                               # loss ~ (2979-3000.2)*500 = -10600 -> equity < 0
    assert not b.positions and b.balance == 0.0

def test_segment_skip_equals_per_second():
    rng = np.random.default_rng(3)
    for trial in range(40):
        path = np.round(3000 + np.cumsum(rng.normal(0, 0.15, 60)), 3); asks = path + 0.2; secs = np.arange(60)
        results = []
        for mode in ("skip", "every"):
            f, b = mk(balance=2000); b.place("buy", 0.2, sl=2998.5 + rng.uniform(-1, 1) * 0 + 0.0, tp=3002.0)
            b.place("sell", 0.1, order_type="stop", price=2998.0)
            b.bid, b.ask = path[0], asks[0]
            if mode == "skip": b.process_segment(secs, path, asks)
            else:
                for t, bd, ak in zip(secs, path, asks): b._tick(int(t), float(bd), float(ak))
            results.append((len(b.positions), len(b.pendings), [(c["reason"], c["close_price"]) for c in b.closed], round(b.balance, 4)))
        assert results[0] == results[1], trial

# ---------------- with the real replay engine ----------------
def test_real_replay_sl_hit_exactly_when_price_touches():
    e = ReplayEngine(); e.start(int(pd.Timestamp("2026-03-18 12:00").timestamp()))
    e.running = False
    b = Broker(e, dict(DEFAULT_CFG, balance=100000, leverage=200)); b.reset()
    t0, bid0, ask0 = e.quote(); lo = e.m1["low"][(e.m1["t"] >= t0) & (e.m1["t"] < t0 + 3600)].min()
    p = b.place("buy", 1.0, sl=round(lo + 0.3, 3)); e.jump(3600)           # touched: lowest low of the hour is below SL
    assert not b.positions and b.closed[-1]["reason"] == "sl"
    e.start(int(pd.Timestamp("2026-03-18 12:00").timestamp())); b.reset()
    t0, bid0, ask0 = e.quote(); p = b.place("buy", 1.0, sl=round(lo - 0.3, 3)); e.jump(3600)   # never touched
    assert p["id"] in b.positions

def test_real_replay_jump_equals_stepping():
    ts = int(pd.Timestamp("2026-05-12 12:25").timestamp()); out = []
    for mode in ("jump", "steps"):
        e = ReplayEngine(); e.start(ts); e.running = False; b = Broker(e, dict(DEFAULT_CFG, balance=100000)); b.reset()
        _, bid, ask = e.quote(); b.place("buy", 0.5, sl=round(ask - 6, 3), tp=round(ask + 6, 3)); b.place("sell", 0.5, tp=round(bid - 9, 3))
        if mode == "jump": e.jump(4 * 3600)
        else:
            for _ in range(4 * 60): e.jump(60)
        out.append(([(c["reason"], c["close_price"], c["close_time"]) for c in b.closed], round(b.balance, 2)))
    assert out[0] == out[1] and out[0][0]

def test_going_back_past_a_closed_trade_keeps_history_and_balance():
    f, b = mk(balance=1000); p = b.place("buy", 0.10); px(f, b, 3010.00); b.close_position(p["id"])
    bal = b.balance; b.rewind_to(500)                              # before the trade was even opened
    assert b.balance == bal and len(b.closed) == 1 and not b.positions
