"""Decision memory: each trade's decision is remembered with its result, rewinds remove it, later-dated details stay hidden."""
import json, pandas as pd, pytest
from goldsim.trading import Broker, DEFAULT_CFG
from goldsim.memory import Memory, uid, context
from goldsim.replay import ReplayEngine
from goldsim.news import NewsCalendar


class Fake:
    def __init__(s): s.bid, s.ask, s.t, s.listener = 3000.00, 3000.20, 1_700_000_000, None
    def quote(s): return s.t, s.bid, s.ask


def mk(tmp_path):
    f = Fake(); b = Broker(f, dict(DEFAULT_CFG, balance=1000)); return f, b, Memory(tmp_path / "decisions.json")


def px(f, b, bid): f.bid, f.ask = bid, round(bid + 0.2, 3); f.t += 60; b._tick(f.t, f.bid, f.ask)


def test_decision_is_remembered_with_its_result(tmp_path):
    f, b, m = mk(tmp_path)
    p = b.place("buy", 0.10, sl=2990.20, tp=3020.20)
    m.intent(p["id"], "claude", "bounce from support", "M15", "BUY SL 2990.2 TP 3020.2"); m.scan(f, b, None)
    r = m.decisions[uid(p)]
    assert r["source"] == "claude" and r["why"] == "bounce from support" and r["tf"] == "M15" and not r["closed"] and r["context"]["rr"] == 2.0
    px(f, b, 3010.00); b.close_position(p["id"]); m.scan(f, b, None)
    r = m.decisions[uid(p)]
    assert r["closed"] and r["net"] == pytest.approx(98.0) and r["r"] == pytest.approx(98.0 / 100.0) and r["reason"] == "manual" and r["hold_min"] == 1
    saved = json.loads((tmp_path / "decisions.json").read_text())                       # on disk, survives a restart
    assert saved["decisions"][uid(p)]["net"] == pytest.approx(98.0)
    assert Memory(tmp_path / "decisions.json").decisions[uid(p)]["why"] == "bounce from support"


def test_partial_close_is_one_decision_and_rewind_removes_unfinished(tmp_path):
    f, b, m = mk(tmp_path)
    p = b.place("sell", 0.20); m.scan(f, b, None)
    px(f, b, 2990.00); b.close_position(p["id"], 0.10); m.scan(f, b, None)
    assert not m.decisions[uid(p)]["closed"]                                             # the rest is still running
    px(f, b, 2980.00); b.close_position(next(iter(b.positions))); m.scan(f, b, None)
    r = m.decisions[uid(p)]
    assert r["closed"] and r["lots"] == pytest.approx(0.20) and r["net"] == pytest.approx((3000 - 2990.2) * 10 + (3000 - 2980.2) * 10)
    q = b.place("buy", 0.10); m.scan(f, b, None); assert uid(q) in m.decisions
    del b.positions[q["id"]]; m.scan(f, b, None)                                         # what a rewind to before the entry does
    assert uid(q) not in m.decisions and uid(p) in m.decisions


def test_hotkey_and_own_sources_and_unseen_trades(tmp_path):
    f, b, m = mk(tmp_path)
    p = b.place("buy", 0.10); px(f, b, 3001.0); b.close_position(p["id"])               # closed before memory ever saw it open
    m.scan(f, b, None)
    r = m.decisions[uid(p)]
    assert r["closed"] and r["source"] == "own" and r["context"] is None


def _rec(i, t, net, side="buy", vs="with", sess="London", lesson=None, src="own"):
    return {"uid": f"u{i}", "ticket": i, "side": side, "lots": 0.1, "entry": 2000 + i, "open_time": t - 600, "sl0": 1990, "tp0": 2020,
            "source": src, "why": "", "context": {"vs_h1_trend": vs, "session": sess, "trend_H1": "up", "trend_H4": "up", "trend_M15": "up", "rr": 2.0},
            "closed": True, "net": net, "close_time": t, "exit": 2001, "reason": "tp" if net > 0 else "sl", "r": None, "hold_min": 10, "lesson": lesson}


def test_summary_groups_matches_now_and_hides_later_dates(tmp_path):
    m = Memory(tmp_path / "d.json"); now = 1_700_000_000
    for r in [_rec(1, now - 9000, +20, lesson="Waiting for the pullback worked."), _rec(2, now - 8000, -10, vs="against", lesson="Fighting the H1 trend lost."),
              _rec(3, now - 7000, +15, src="claude"), _rec(4, now + 5000, +99, lesson="SECRET FUTURE LESSON")]:
        m.decisions[r["uid"]] = r
    s = m.summary(now, {"vs_h1_trend": "with", "session": "London"}, {"vs_h1_trend": "against", "session": "London"})
    assert "4 remembered decisions" in s and "With the H1 trend: 3 trade(s), win rate 100%" in s and "Against the H1 trend: 1 trade(s), win rate 0%" in s
    assert "Ideas from Claude's suggestions: 1 trade(s)" in s
    assert "If you BUY now (with the H1 trend, London session): similar past decisions -> 3 trade(s)" in s
    assert "If you SELL now" in s and "none yet" in s
    assert "Waiting for the pullback worked." in s and "Fighting the H1 trend lost." in s
    assert "SECRET FUTURE LESSON" not in s and "2004" not in s and "1 decision(s) from later simulated dates" in s
    assert "empty so far" in Memory(tmp_path / "x.json").summary(now)


def test_lessons_are_written_in_background_only_for_trades_closed_by_now(tmp_path):
    import time
    m = Memory(tmp_path / "d.json"); f = Fake(); now = f.t
    m.decisions["a"] = _rec(1, now - 100, -5); m.decisions["b"] = _rec(2, now + 100, +5)          # b closes "later": no lesson yet
    seen = []
    def call(system, prompt): seen.append(prompt); return "  Entered against the trend.\nWait for the H1 turn.  "
    m.write_lessons(f, {"1": "felt rushed"}, call)
    for _ in range(50):
        if not m._busy: break
        time.sleep(0.05)
    assert m.decisions["a"]["lesson"] == "Entered against the trend. Wait for the H1 turn." and m.decisions["b"]["lesson"] is None
    assert len(seen) == 1 and "felt rushed" in seen[0] and "-5.00 USD" in seen[0]
    m.data["auto_lessons"] = False; m.decisions["a"]["lesson"] = None; m.write_lessons(f, {}, call); assert len(seen) == 1   # switched off
    m.data["auto_lessons"] = True
    def bad(system, prompt): raise RuntimeError("not signed in")
    m.write_lessons(f, {}, bad)
    for _ in range(50):
        if not m._busy: break
        time.sleep(0.05)
    assert m.decisions["a"]["lesson"] is None and m._fail_until > time.time()                     # waits 5 min before trying again


def test_context_is_built_from_data_up_to_now():
    t0 = int(pd.Timestamp("2026-03-18 17:55").timestamp())
    e = ReplayEngine(); e.start(t0); e.pause()
    c = context(e, NewsCalendar(), "buy", 3000, 2990, 3030)
    assert c["session"] == "New York" and c["trend_H1"] in ("up", "down", "sideways") and c["rr"] == 3.0
    assert c["vs_h1_trend"] in ("with", "against", "sideways") and c["min_to_news"] is None or c["min_to_news"] >= 0
    assert c["min_since_news"] is None or c["min_since_news"] >= 0
