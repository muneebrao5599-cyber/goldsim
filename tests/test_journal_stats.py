"""Phase 6 tests: statistics maths, R multiples, equity curve, journal files, and session save/load."""
import json, numpy as np, pandas as pd, pytest
from goldsim.stats import compute_stats
from goldsim.journal import Journal, JournalError
from goldsim.replay import ReplayEngine
from goldsim.rules import MarketRules, load_json
from goldsim.trading import Broker, load_cfg
from goldsim.account import AccountManager

def ts(s): return int(pd.Timestamp(s).timestamp())

def row(net, open_t, close_t=None, risk=None):
    return {"net": net, "profit": net, "commission": 0.0, "swap": 0.0, "open_time": ts(open_t), "close_time": ts(close_t or open_t) + 600,
            "r": round(net / risk, 2) if risk else None}

def test_statistics_exact_numbers():
    closed = [row(100, "2026-03-16 09:00", risk=50), row(-50, "2026-03-16 14:00", risk=50), row(60, "2026-03-17 09:30"),
              row(-20, "2026-03-18 21:00"), row(10, "2026-03-18 21:30")]                    # Mon, Mon, Tue, Wed, Wed
    eq = [(1, 1000, 1000), (2, 1100, 1100), (3, 1050, 1050), (4, 1110, 1110), (5, 1090, 1090), (6, 1100, 1100)]
    s = compute_stats(closed, eq, 1000, "UTC")
    assert (s["trades"], s["wins"], s["losses"], s["win_rate"]) == (5, 3, 2, 60.0)
    assert s["net_profit"] == 100.0 and s["gross_profit"] == 170.0 and s["gross_loss"] == 70.0
    assert s["profit_factor"] == 2.43 and s["avg_win"] == 56.67 and s["avg_loss"] == -35.0 and s["risk_reward"] == 1.62
    assert s["expectancy"] == 20.0 and s["largest_win"] == 100 and s["largest_loss"] == -50
    assert s["max_consec_wins"] == 1 and s["max_consec_losses"] == 1
    assert s["max_drawdown"] == 50.0 and s["max_drawdown_pct"] == pytest.approx(50 / 1100 * 100, abs=0.01)
    assert s["avg_r"] == pytest.approx((2.0 - 1.0) / 2) and s["trades_with_sl"] == 2
    wd = {b["name"]: b for b in s["by_weekday"]}; assert wd["Monday"]["trades"] == 2 and wd["Monday"]["net"] == 50 and wd["Wednesday"]["net"] == -10
    hr = {b["key"]: b for b in s["by_hour"]}; assert hr[9]["trades"] == 2 and hr[9]["net"] == 160 and hr[14]["win_rate"] == 0.0
    k = compute_stats(closed, eq, 1000, "Asia/Karachi")                                    # +5 hours: 21:00 UTC Wed -> 02:00 Thu
    assert {b["name"]: b["trades"] for b in k["by_weekday"]}["Thursday"] == 2 and {b["key"]: b["trades"] for b in k["by_hour"]}[14] == 2

def test_statistics_empty_and_all_wins():
    assert compute_stats([], [], 1000)["trades"] == 0
    s = compute_stats([row(10, "2026-03-16 09:00")], [(1, 1000, 1010)], 1000)
    assert s["profit_factor"] == float("inf") and s["max_drawdown"] == 0.0 and s["risk_reward"] is None

def test_journal_files_and_safety(tmp_path):
    j = Journal(str(tmp_path)); j.set_note(100001, "FOMO entry"); assert j.note(100001) == "FOMO entry" and Journal(str(tmp_path)).note(100001) == "FOMO entry"
    import base64; png = "data:image/png;base64," + base64.b64encode(b"\x89PNG-fake").decode()
    j.save_shot(100001, png); assert j.has_shot(100001) and j.shot_path(100001).read_bytes() == b"\x89PNG-fake"
    for bad in ("hello", "data:text/html;base64,AAAA", "data:image/jpeg;base64," + "A" * 3_000_000): 
        with pytest.raises(JournalError): j.save_shot(5, bad)
    for name in ("../evil", "a/b", "", "_current", "x" * 50): 
        with pytest.raises(JournalError): j.load_session(name)
    j.reset(); assert j.note(100001) == "" and not j.has_shot(100001)

@pytest.fixture(scope="module")
def env(tmp_path_factory):
    e = ReplayEngine(); r = MarketRules(load_json("config/rules.json"), e.m1["t"]); b = Broker(e, load_cfg(), r)
    m = AccountManager(e, b, r, user_path=str(tmp_path_factory.mktemp("cfg") / "u.json"))
    return e, b, m, tmp_path_factory

def fresh(env, when, **extra):
    e, b, m, _ = env
    m.apply(dict(balance=50000, account_type="Standard", leverage=200, spread_mode="fixed", fixed_spread=0.2, slippage="off", delay="off", swap=False, **extra), reset=True)
    e.start(ts(when)); e.running = False; b.reset(50000); return e, b, m

def test_r_multiple_and_equity_curve(env):
    e, b, m = fresh(env, "2026-03-18 12:00")
    _, bid, ask = e.quote(); p = b.place("buy", 0.5, sl=round(ask - 5, 3), tp=round(ask + 3, 3))
    assert p["sl0"] == round(ask - 5, 3)
    e.jump(2 * 3600)
    if not b.closed: b.close_position(p["id"])
    c = b.closed[0]; assert c["risk"] == pytest.approx(5 * 0.5 * 100, abs=0.01) and c["r"] == pytest.approx(c["net"] / c["risk"], abs=0.01)
    assert len(b.equity_curve) >= 3 and all(b.equity_curve[i][0] <= b.equity_curve[i + 1][0] for i in range(len(b.equity_curve) - 1))
    s = compute_stats(b.closed, b.equity_curve, b.start_balance); assert s["max_drawdown"] >= 0 and s["trades"] == 1

def test_equity_sampled_every_minute_while_in_trade(env):
    e, b, m = fresh(env, "2026-03-18 12:00"); _, bid, ask = e.quote(); b.place("buy", 0.1); n0 = len(b.equity_curve); e.jump(600)
    assert len(b.equity_curve) - n0 >= 9

def test_session_continue_equals_uninterrupted_run(env, tmp_path):
    e, b, m = fresh(env, "2026-05-12 12:25"); j = Journal(str(tmp_path / "a"))
    def play(e, b):
        _, bid, ask = e.quote(); b.place("buy", 0.3, sl=round(ask - 6, 3), tp=round(ask + 7, 3)); b.place("sell", 0.2, order_type="limit", price=round(bid + 4, 3))
    # A: straight through 3 hours
    play(e, b); e.jump(3 * 3600); a = (round(b.balance, 2), [(c["reason"], c["close_price"], c["close_time"]) for c in b.closed], len(b.positions), len(b.pendings))
    # B: play 40 min, save, wander off for a while, load, finish the remaining time
    e, b, m = fresh(env, "2026-05-12 12:25"); play(e, b); e.jump(40 * 60); j.set_note(100001, "my note")
    j.save_session("Mine 1", e, b, m.settings, [{"type": "hline"}]); t_saved = int(e.t); bal_saved = b.balance
    e.jump(2 * 3600); b.close_all()                                                        # keep playing after the save (different result)
    st = j.load_session("Mine 1"); e.restore(st["engine"]["t"], st["engine"]["speed"], st["engine"]["start_t"]); b.from_state(st["broker"]); j.adopt("Mine 1", st)
    assert int(e.t) == t_saved and b.balance == bal_saved and j.note(100001) == "my note" and st["drawings"] == [{"type": "hline"}]
    e.jump(3 * 3600 - 40 * 60)
    assert (round(b.balance, 2), [(c["reason"], c["close_price"], c["close_time"]) for c in b.closed], len(b.positions), len(b.pendings)) == a
    assert j.list_sessions()[0]["name"] == "Mine 1"
    j.delete_session("Mine 1"); assert j.list_sessions() == []

def test_restart_mode_replays_same_day_from_beginning(env, tmp_path):
    e, b, m = fresh(env, "2026-05-12 12:25"); j = Journal(str(tmp_path / "b"))
    _, bid, ask = e.quote(); b.place("buy", 0.2); e.jump(1800); j.save_session("Day", e, b, m.settings, [])
    st = j.load_session("Day"); e.start(st["engine"]["start_t"]); e.running = False; b.reset(st["settings"]["balance"]); j.reset()
    assert int(e.t) == ts("2026-05-12 12:25") and b.balance == 50000 and not b.closed and not b.positions and j.notes == {}

def test_autosave_roundtrip_and_offline_catchup(env, tmp_path):
    """Close the program with a trade open and an SL inside the gap: after restoring, the SL has filled."""
    e, b, m = fresh(env, "2026-05-12 12:25"); j = Journal(str(tmp_path / "auto"))
    _, bid, ask = e.quote(); b.place("buy", 0.3, sl=round(ask - 6, 3), tp=round(ask + 7, 3)); e.jump(300); j.set_note(100001, "n")
    j.autosave(e, b, m.settings); st = j.load_autosave(); assert st and not (tmp_path / "auto" / "_autosave" / "state.tmp").exists()
    e.running = False
    # straight run for reference
    e.jump(3 * 3600); ref = (round(b.balance, 2), [(c["reason"], c["close_time"]) for c in b.closed])
    # "restart": a new broker/engine state from the autosave, then 3 hours pass while the program is off
    e.restore(st["engine"]["t"], st["engine"]["speed"], st["engine"]["start_t"]); b.from_state(st["broker"])
    e._move(e.t + 3 * 3600)
    assert (round(b.balance, 2), [(c["reason"], c["close_time"]) for c in b.closed]) == ref and len(b.closed) >= 1
