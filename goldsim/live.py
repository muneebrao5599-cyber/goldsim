"""Live mode: real-time XAUUSD prices from your own MetaTrader 5 DEMO terminal (free, no API key, no password handled here).

It has the same interface as ReplayEngine, so the same paper-trading broker, news rules, journal and statistics work on live prices.
Requirements: MetaTrader 5 must be OPEN and logged in to your Exness demo account.  This code only READS prices; it never sends orders to MT5.

Prices are REAL ticks (real bid, real ask, real spread).  The broker checks SL/TP/limits on the last tick of every second.
If the program was closed while a live trade was open, the next start reads the missed ticks from MT5 history and fills SL/TP exactly as if it had stayed on.
"""
import time
from datetime import datetime, timezone
import numpy as np
import pandas as pd

try:
    import MetaTrader5 as mt5
except Exception:                      # package missing -> live mode simply reports it
    mt5 = None

from .trading import TradeError

TF_MT5 = {"M1": "TIMEFRAME_M1", "M5": "TIMEFRAME_M5", "M15": "TIMEFRAME_M15", "M30": "TIMEFRAME_M30",
          "H1": "TIMEFRAME_H1", "H4": "TIMEFRAME_H4", "D1": "TIMEFRAME_D1"}
STALE_SECONDS = 180                    # no new tick for 3 minutes = market closed


def _dt(t):
    return datetime.fromtimestamp(int(t), tz=timezone.utc)


class LiveEngine:
    live = True

    def __init__(self, symbol="XAUUSDm", clock=time.time):
        self.symbol, self.clock = symbol, clock
        self.running, self.finished, self.started, self.speed = True, False, False, 1.0
        self.events, self.listener, self.news = [], None, np.array([], dtype="int64")
        self.spread_fn = None           # live spreads are real, not modelled
        self.data_start, self.data_end = 0, 2 ** 31 - 1
        self.t, self.start_t = 0.0, 0
        self.bid = self.ask = None
        self._inited = False

    # ---------------------------------------------------------------- MT5 plumbing
    def _init(self):
        if mt5 is None:
            raise TradeError("Live mode needs the MetaTrader5 Python package (pip install MetaTrader5).")
        if not self._inited:
            if not mt5.initialize():
                raise TradeError(f"Cannot reach MetaTrader 5 ({mt5.last_error()}). Open MT5, log in to your Exness DEMO account, and try again.")
            if not mt5.symbol_select(self.symbol, True):
                raise TradeError(f"Symbol {self.symbol} not found in MT5 Market Watch.")
            self._inited = True

    def _tick(self):
        self._init()
        tk = mt5.symbol_info_tick(self.symbol)
        if tk is None or tk.bid <= 0:
            raise TradeError("No live price from MT5 yet. Is the terminal connected (bottom-right of MT5)?")
        return tk

    def start(self, _ts=None):
        tk = self._tick()
        self.t, self.start_t = float(tk.time), int(tk.time)
        self.bid, self.ask = float(tk.bid), float(tk.ask)
        self.started, self.running, self.finished, self.events = True, True, False, []

    def restore(self, t, speed=1, start_t=0, running=True):
        """Continue a live session after the program was closed: the next poll replays every missed tick through the broker."""
        self._init()
        self.t, self.start_t, self.started, self.running, self.events = float(t), int(start_t), True, True, []
        self.bid = self.ask = None

    def _poll(self):
        tk = self._tick()
        self.bid, self.ask = round(float(tk.bid), 3), round(float(tk.ask), 3)
        now = int(tk.time)
        if now > self.t:
            old, self.t = self.t, float(now)
            if self.listener:
                self.listener(old, self.t)

    # ---------------------------------------------------------------- same interface as ReplayEngine
    def quote(self):
        self._poll()
        return int(self.t), self.bid, self.ask

    def tick_stream(self, t0, t1):
        """Yield (seconds, bids, asks): the last real tick of every second in (t0, t1], in chunks of up to one hour."""
        s_lo, s_hi = int(t0) + 1, int(t1)
        last = None
        for a in range(s_lo, s_hi + 1, 3600):
            b = min(a + 3599, s_hi)
            ticks = mt5.copy_ticks_range(self.symbol, _dt(a - 3600), _dt(b + 1), mt5.COPY_TICKS_ALL)
            secs = np.arange(a, b + 1)
            if ticks is None or len(ticks) == 0:
                if last is None:
                    continue
                yield secs, np.full(len(secs), last[0]), np.full(len(secs), last[1])
                continue
            ticks = ticks[(ticks["bid"] > 0) & (ticks["ask"] > 0)]
            if len(ticks) == 0:
                continue
            tt = ticks["time"].astype("int64")
            idx = np.clip(np.searchsorted(tt, secs, side="right") - 1, 0, len(tt) - 1)     # last tick at or before each second
            bids, asks = ticks["bid"][idx].astype(float), ticks["ask"][idx].astype(float)
            last = (bids[-1], asks[-1])
            yield secs, bids, asks

    def state(self):
        self._poll()
        age = abs(self.clock() - self.t)
        ev, self.events = self.events, []
        return {"now": int(self.t), "now_iso": f"{pd.Timestamp(int(self.t), unit='s'):%Y-%m-%d %H:%M:%S}",
                "bid": self.bid, "ask": self.ask, "spread": round(self.ask - self.bid, 3), "speed": 1, "running": True, "finished": False,
                "started": self.started, "market_open": bool(age < STALE_SECONDS), "events": ev, "data_start": 0, "data_end": 2 ** 31 - 1, "mode": "live"}

    def candles(self, tf, count=1000):
        self._poll()
        r = mt5.copy_rates_from_pos(self.symbol, getattr(mt5, TF_MT5[tf]), 0, int(count))
        if r is None:
            return []
        return [{"time": int(x["time"]), "open": float(x["open"]), "high": float(x["high"]), "low": float(x["low"]),
                 "close": float(x["close"]), "volume": float(x["tick_volume"])} for x in r]

    # replay-only controls
    def _no(self, *a, **k):
        raise TradeError("Not available in live mode - live runs in real time. Switch to Replay to use this.")
    pause = resume = set_speed = jump = rewind = jump_to_next_news = seek = _no
