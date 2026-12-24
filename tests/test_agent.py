"""Claude operating the practice account: actions are read from the answer and carried out within the limits."""
import pytest
from goldsim import agent
from goldsim.trading import Broker, DEFAULT_CFG
from goldsim.memory import Memory, uid


class Fake:
    def __init__(s): s.bid, s.ask, s.t, s.listener = 3000.00, 3000.20, 1_700_000_000, None
    def quote(s): return s.t, s.bid, s.ask


def mk(tmp_path):
    f = Fake(); return f, Broker(f, dict(DEFAULT_CFG, balance=10000)), Memory(tmp_path / "d.json")


ANSWER = 'I will buy 0.02 lots.\n```actions\n[{"do":"open","side":"buy","lots":0.02,"sl":2990,"tp":3020}]\n```'


def test_parse_and_strip():
    assert agent.parse(ANSWER) == [{"do": "open", "side": "buy", "lots": 0.02, "sl": 2990, "tp": 3020}]
    assert agent.strip(ANSWER) == "I will buy 0.02 lots."
    assert agent.parse("no block here") == [] and agent.parse("```actions\nnot json\n```") == []
    assert agent.parse('```actions\n{"do":"close_all"}\n```') == [{"do": "close_all"}]                 # a single object is fine too
    many = "```actions\n[" + ",".join(['{"do":"close_all"}'] * 9) + "]\n```"
    assert len(agent.parse(many)) == agent.MAX_ACTIONS


def test_open_modify_partial_close_and_memory(tmp_path):
    f, b, m = mk(tmp_path)
    r = agent.execute(agent.parse(ANSWER), b, 0.10, m, "buy 0.02 now", ANSWER, "M5")
    assert r[0]["ok"] and "opened @ 3000.2" in r[0]["text"]
    p = next(iter(b.positions.values())); assert (p["lots"], p["sl"], p["tp"]) == (0.02, 2990, 3020)
    m.scan(f, b, None); d = m.decisions[uid(p)]
    assert d["source"] == "claude" and d["why"] == "Told Claude: buy 0.02 now" and d["tf"] == "M5"
    f.bid, f.ask = 3010.0, 3010.2                                                                       # price moved up, now breakeven is allowed
    r = agent.execute([{"do": "modify", "trade_id": p["id"], "sl": 3000.2}], b, 0.10)                  # breakeven; TP not mentioned -> kept
    assert r[0]["ok"] and (p["sl"], p["tp"]) == (3000.2, 3020)
    agent.execute([{"do": "modify", "trade_id": p["id"], "tp": None}], b, 0.10); assert p["tp"] is None   # explicit null removes TP
    r = agent.execute([{"do": "close", "trade_id": p["id"], "lots": 0.01}], b, 0.10)
    assert r[0]["ok"] and "P/L +9.80" in r[0]["text"] and len(b.positions) == 1                      # (3010 - 3000.2) x 0.01 lot x 100 oz
    rest = next(iter(b.positions.values())); assert rest["lots"] == pytest.approx(0.01)


def test_limits_errors_pending_and_close_all(tmp_path):
    f, b, m = mk(tmp_path)
    r = agent.execute([{"do": "open", "side": "buy", "lots": 0.5}], b, 0.10)
    assert not r[0]["ok"] and "above your limit" in r[0]["text"] and not b.positions
    r = agent.execute([{"do": "open", "side": "up", "lots": 0.01}, {"do": "close", "trade_id": 5}, {"do": "fly"},
                       {"do": "open", "side": "sell", "lots": 0.01}], b, 0.10)
    assert [x["ok"] for x in r] == [False, False, False, True]                                          # one bad action does not stop the rest
    r = agent.execute([{"do": "pending", "type": "limit", "side": "buy", "price": 2950, "lots": 0.01}], b, 0.10)
    oid = next(iter(b.pendings)); assert r[0]["ok"] and "placed @ 2950" in r[0]["text"]
    assert agent.execute([{"do": "modify_pending", "order_id": oid, "price": 2940}], b, 0.10)[0]["ok"] and b.pendings[oid]["price"] == 2940
    assert agent.execute([{"do": "cancel", "order_id": oid}], b, 0.10)[0]["ok"] and not b.pendings
    agent.execute([{"do": "open", "side": "buy", "lots": 0.01}], b, 0.10)
    r = agent.execute([{"do": "close_all"}], b, 0.10)
    assert r[0]["ok"] and "2 trade(s) closed" in r[0]["text"] and not b.positions


def test_settings_file(tmp_path):
    fp = tmp_path / "ct.json"
    assert agent.load_settings(fp) == agent.DEFAULT
    s = agent.save_settings({"mode": "confirm", "max_lots": 500}, fp); assert s == {"mode": "confirm", "max_lots": 200.0}
    assert agent.load_settings(fp)["mode"] == "confirm"
    with pytest.raises(ValueError): agent.save_settings({"mode": "yolo"}, fp)
    assert agent.save_settings({"max_lots": 0}, fp)["max_lots"] == 0.01


def test_describe_is_readable():
    assert agent.describe({"do": "open", "side": "sell", "lots": 0.03, "sl": 3010}) == "Open SELL 0.03 lots at market SL 3010"
    assert agent.describe({"do": "modify", "trade_id": 7, "sl": 1, "tp": None}) == "Change trade #7: SL 1, TP removed"
    assert agent.describe({"do": "close_all"}) == "Close ALL open trades"


def test_distances_from_entry_stay_valid_when_price_moved(tmp_path):
    f, b, m = mk(tmp_path)
    f.bid, f.ask = 3050.0, 3050.2                                            # the market moved since Claude read the chart
    r = agent.execute([{"do": "open", "side": "buy", "lots": 0.01, "sl_usd": 6.0, "tp_usd": 12.0}], b, 0.10)
    p = next(iter(b.positions.values())); assert r[0]["ok"] and (p["sl"], p["tp"]) == (3044.2, 3062.2)
    r = agent.execute([{"do": "open", "side": "sell", "lots": 0.01, "sl_usd": 5.0, "tp_usd": 10.0}], b, 0.10)
    q = [x for x in b.positions.values() if x["side"] == "sell"][0]; assert r[0]["ok"] and (q["sl"], q["tp"]) == (3055.0, 3040.0)
    assert agent.describe({"do": "open", "side": "buy", "lots": 0.01, "sl_usd": 6, "tp_usd": 12}) == "Open BUY 0.01 lots at market SL 6 USD from entry TP 12 USD from entry"
