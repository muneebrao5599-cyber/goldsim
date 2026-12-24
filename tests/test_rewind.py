"""Going back in time: the market must look exactly like it did before, with no future data visible."""
import pandas as pd
from goldsim.replay import ReplayEngine

def ts(s): return int(pd.Timestamp(s).timestamp())

def test_rewind_restores_same_market():
    e = ReplayEngine(); e.start(ts("2026-03-18 17:55")); e.pause()
    q0, c0 = e.quote(), e.candles("M1", 50)
    e.jump(600); assert e.t == ts("2026-03-18 17:55") + 600
    e.rewind(600)
    assert e.t == ts("2026-03-18 17:55")
    assert e.quote() == q0 and e.candles("M1", 50) == c0          # identical prices, and nothing newer than 'now'
    assert max(c["time"] for c in e.candles("M1", 50)) <= e.t

def test_rewind_never_before_data_start():
    e = ReplayEngine(); e.start(ts("2026-03-18 17:55")); e.pause(); e.rewind(10 ** 10)
    assert e.t == e.data_start

def test_rewind_keeps_older_trade_and_removes_newer_one():
    from goldsim.trading import Broker
    b = Broker(ReplayEngine())
    base = {"side": "buy", "lots": 0.01, "commission": 0.5, "swap": 0.0, "margin": 1.0}
    b.positions = {1: dict(base, id=1, open_time=100), 2: dict(base, id=2, open_time=500)}
    b.pendings = {3: {"id": 3, "time": 600}}
    start = b.balance
    b.rewind_to(300)
    assert list(b.positions) == [1] and b.pendings == {}
    assert b.balance == start + 0.5              # only the newer trade's commission comes back
