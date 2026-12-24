"""The snapshot sent to Claude must never contain prices from after the simulated time."""
import re, pandas as pd
from datetime import datetime, timezone
from goldsim.replay import ReplayEngine
from goldsim.trading import Broker, load_cfg
from goldsim.news import NewsCalendar
from goldsim import assistant

def test_snapshot_has_no_future_candles_and_shows_account():
    t0 = int(pd.Timestamp("2026-03-18 17:55").timestamp())
    e = ReplayEngine(); e.start(t0); e.pause()
    s = assistant.snapshot(e, Broker(e, load_cfg()), NewsCalendar(), {"tf": "M5"}, [])
    now = datetime.fromtimestamp(t0, timezone.utc)
    assert "2026-03-18 17:55:00 UTC" in s and "ACCOUNT: balance" in s and "OPEN TRADES: none" in s
    for m in re.finditer(r"^(\d\d)-(\d\d) (\d\d):(\d\d) ", s, re.M):          # every intraday candle line: time <= now
        d = datetime(2026, int(m[1]), int(m[2]), int(m[3]), int(m[4]), tzinfo=timezone.utc)
        assert d <= now, m[0]


def test_cli_env_drops_parent_claude_settings(monkeypatch):
    """Settings passed on by a parent Claude session must not reach the claude program (they hide the user's sign-in)."""
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://x"); monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "1")
    monkeypatch.setenv("CLAUDECODE", "1"); monkeypatch.setenv("CLAUDE_CONFIG_DIR", "C:/cfg"); monkeypatch.setenv("GOLDSIM_X", "y")
    env = assistant.cli_env()
    assert not any(k in env for k in ("ANTHROPIC_BASE_URL", "CLAUDE_CODE_SESSION_ID", "CLAUDECODE"))
    assert env["CLAUDE_CONFIG_DIR"] == "C:/cfg" and env["GOLDSIM_X"] == "y" and "PATH" in {k.upper() for k in env}


def test_fundamentals_use_only_data_up_to_the_simulated_time():
    t0 = int(pd.Timestamp("2026-03-18 17:55").timestamp())
    e = ReplayEngine(); e.start(t0); e.pause(); cal = NewsCalendar()
    f = assistant.fundamentals(e, cal, t0, "H1")
    assert "FUNDAMENTALS AS OF 2026-03-18 17:55" in f and "horizon: short swing" in f and "LATEST US DATA" in f
    now = datetime.fromtimestamp(t0, timezone.utc)
    dates = re.findall(r"\((\d{4}-\d\d-\d\d)\)", f.split("RELEASES IN")[0])        # every "(2026-03-12)" release date is not in the future
    assert len(dates) > 20
    for d in dates: assert datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=timezone.utc) <= now, d
    for m in re.finditer(r"^  (\d{4}-\d\d-\d\d \d\d:\d\d) ", f.split("RELEASES IN")[1].split("UPCOMING")[0], re.M):
        assert datetime.strptime(m[1], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc) <= now, m[0]
    nxt = cal.df[cal.df["t"] > t0].iloc[0]                                              # the next release's actual value is never shown
    up = f.split("UPCOMING")[1]
    assert nxt["event"] in up and "actual" not in up
    # a later timeframe looks further back and ahead
    assert "LAST 120 DAYS" in assistant.fundamentals(e, cal, t0, "D1") and "LAST 7 DAYS" in assistant.fundamentals(e, cal, t0, "M1")


def _trade(tk, side, op, cp, ot, ct, net, sl0=None, sl=None, risk=None, reason="manual"):
    return {"ticket": tk, "side": side, "lots": 0.01, "open_price": op, "open_time": ot, "close_price": cp, "close_time": ct, "sl": sl, "tp": None,
            "sl0": sl0, "tp0": None, "net": net, "reason": reason, "balance_after": 1000 + net, "risk": risk, "r": (net / risk if risk else None)}


def test_habits_find_mistakes_and_hide_future_trades():
    now = 1_700_000_000
    closed = [_trade(1, "buy", 2000.0, 1990.0, now - 7200, now - 6000, -10, sl0=1995.0, sl=1985.0, risk=5.0, reason="sl"),    # SL widened
              _trade(2, "buy", 1991.0, 1980.0, now - 5900, now - 5000, -11, reason="manual"),                                # 100 s after a loss
              _trade(3, "sell", 1985.0, 1975.0, now - 4000, now - 3000, +10, sl0=1990.0, sl=1990.0, risk=5.0, reason="tp"),
              _trade(4, "sell", 7777.77, 7000.0, now + 100, now + 900, +50, sl0=7800.0, sl=7800.0, risk=22.0)]              # closed in the "future"
    h = assistant.habits(closed, now, {"1": "moved my stop, bad idea", "4": "FUTURE NOTE"})
    assert "all 4 closed trades" in h and "win rate 50%" in h
    assert "stop loss moved further away after entry in 1 trade" in h
    assert "Re-entry within 15 min after a loss" in h and "moved my stop, bad idea" in h
    assert "7777" not in h and "FUTURE NOTE" not in h and "#4" not in h and "1 trade(s) come from later simulated dates" in h
    assert "no closed trades yet" in assistant.habits([], now)


def test_snapshot_contains_fundamentals_and_habits():
    t0 = int(pd.Timestamp("2026-03-18 17:55").timestamp())
    e = ReplayEngine(); e.start(t0); e.pause()
    s = assistant.snapshot(e, Broker(e, load_cfg()), NewsCalendar(), {"tf": "H4"}, [], {})
    assert "FUNDAMENTALS AS OF" in s and "horizon: swing" in s and "YOUR TRADING HISTORY: no closed trades yet" in s


class _FakeProc:
    def __init__(self, lines, rc=0): self.stdin = __import__("io").StringIO(); self.stdout = iter(lines); self.rc = rc
    def poll(self): return self.rc
    def wait(self, timeout=None): return self.rc
    def kill(self): pass


def _ev(text): return '{"type":"stream_event","event":{"type":"content_block_delta","delta":{"type":"text_delta","text":%s}}}\n' % __import__("json").dumps(text)


def test_stream_yields_pieces_in_order(monkeypatch):
    monkeypatch.setattr(assistant, "status", lambda force=False: {"ready": True, "backend": "cli"}); monkeypatch.setattr(assistant, "find_cli", lambda: "claude")
    lines = ['{"type":"system"}\n', _ev("Bias is "), "not json\n", _ev("bullish."), '{"type":"stream_event","event":{"type":"message_stop"}}\n', '{"type":"result","is_error":false,"result":"Bias is bullish."}\n']
    monkeypatch.setattr(assistant.subprocess, "Popen", lambda *a, **k: _FakeProc(lines))
    assert list(assistant.call_stream("sys", "prompt")) == ["Bias is ", "bullish."]


def test_stream_reports_errors_and_empty_answers(monkeypatch):
    import pytest
    monkeypatch.setattr(assistant, "status", lambda force=False: {"ready": True, "backend": "cli"}); monkeypatch.setattr(assistant, "find_cli", lambda: "claude")
    monkeypatch.setattr(assistant.subprocess, "Popen", lambda *a, **k: _FakeProc(['{"type":"result","is_error":true,"result":"Not logged in"}\n'], 1))
    with pytest.raises(RuntimeError, match="Not logged in"): list(assistant.call_stream("s", "p"))
    monkeypatch.setattr(assistant.subprocess, "Popen", lambda *a, **k: _FakeProc([]))
    with pytest.raises(RuntimeError): list(assistant.call_stream("s", "p"))
    monkeypatch.setattr(assistant, "status", lambda force=False: {"ready": False, "detail": "not signed in", "fix": ""})
    with pytest.raises(RuntimeError, match="not signed in"): list(assistant.call_stream("s", "p"))
