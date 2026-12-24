"""Persistent account (ledger) and live-engine tests."""
import numpy as np, pandas as pd, pytest, json
from goldsim.ledger import Ledger
from goldsim.replay import ReplayEngine
from goldsim.rules import MarketRules, load_json
from goldsim.trading import Broker, load_cfg

def ts(s): return int(pd.Timestamp(s).timestamp())

@pytest.fixture(scope="module")
def eng():
    return ReplayEngine()

def make(eng, when="2026-05-12 12:25", bal=1000):
    r = MarketRules(load_json("config/rules.json"), eng.m1["t"]); b = Broker(eng, load_cfg(), r); b.reset(bal)
    eng.spread_fn = lambda secs, base: np.full(len(np.atleast_1d(secs)), 0.2)
    eng.start(ts(when)); eng.running = False; return b

def test_balance_changes_on_close_and_ledger_saved_every_close(eng, tmp_path):
    b = make(eng); led = Ledger(str(tmp_path / "ledger.json")); b.on_change = lambda: led.save(b)
    b.place("buy", 0.1); eng.jump(600); b.close_all()
    assert b.balance != 1000 and len(b.closed) == 1
    saved = json.loads((tmp_path / "ledger.json").read_text())
    assert saved["balance"] == b.balance and len(saved["closed"]) == 1                   # written immediately on the close
    b2 = make(eng); assert Ledger(str(tmp_path / "ledger.json")).load(b2) and b2.balance == b.balance and len(b2.closed) == 1

def test_new_session_keeps_account(eng):
    b = make(eng); b.place("buy", 0.1); eng.jump(600); b.close_all(); bal, n, sess = b.balance, len(b.closed), b.session
    b.new_session(); assert b.balance == bal and len(b.closed) == n and b.session == sess + 1 and not b.positions
    b.place("sell", 0.1); eng.jump(300); b.close_all(); assert b.closed[-1]["sess"] == sess + 1 and len(b.closed) == n + 1

def test_ledger_survives_corrupt_file_with_backup(eng, tmp_path):
    b = make(eng); led = Ledger(str(tmp_path / "l.json")); b.place("buy", 0.1); eng.jump(300); b.close_all(); led.save(b); b.place("buy", 0.1); eng.jump(300); b.close_all(); led.save(b)
    (tmp_path / "l.json").write_text("{broken")                                           # simulate a crash while writing
    b3 = make(eng); assert led.load(b3) and len(b3.closed) == 1                           # falls back to the previous good copy
    assert [r["n"] for r in led.history(b)] == [1, 2]

def test_live_engine_interface_and_clear_error_without_mt5(monkeypatch):
    import goldsim.live as L
    e = L.LiveEngine(); monkeypatch.setattr(L, "mt5", None)
    from goldsim.trading import TradeError
    with pytest.raises(TradeError): e.start()
    for fn in (e.pause, e.resume, e.jump):
        with pytest.raises(TradeError): fn()

def test_live_engine_real_mt5_if_available():
    import goldsim.live as L
    if L.mt5 is None or not L.mt5.initialize(): pytest.skip("MT5 terminal not running")
    e = L.LiveEngine(); e.start(); t, bid, ask = e.quote()
    assert ask > bid > 100 and abs(t - pd.Timestamp.now(tz="UTC").timestamp()) < 6 * 3600 * 24     # real, current prices
    c = e.candles("M5", 50); assert len(c) > 10 and c[-1]["time"] <= t and all(c[i]["time"] < c[i + 1]["time"] for i in range(len(c) - 1))
    n = sum(len(s) for s, _, _ in e.tick_stream(t - 300, t)); assert n == 300                           # one price for every second
