"""Replay engine ("time machine").

Plays past M1 candles forward in simulated real time.  Key rules:
  * The simulated clock `t` (unix seconds, broker server time = UTC) only moves forward.
  * Everything handed to the chart is computed ONLY from data older than `t`:
      - completed candles: periods that have fully ended before `t`
      - the forming candle: finished M1 bars before the current minute + a partial live bar
  * The live (current-minute) bar is revealed second by second.  Its path is generated from
    that minute's O/H/L/C, so inside the minute we know where it will end up (unavoidable when
    we only have M1 data) but the user is never shown more than the seconds already played.
"""
import copy
import time
from pathlib import Path
import numpy as np
import pandas as pd

TF_SECONDS = {"M1": 60, "M5": 300, "M15": 900, "M30": 1800, "H1": 3600, "H4": 14400, "D1": 86400}
POINT = 0.001            # XAUUSDm price step (3 digits)
GAP_SKIP_MINUTES = 5     # missing stretch longer than this = market closed -> jump to reopen
SEC_PER_MIN = 60


def tick_path(o: float, h: float, l: float, c: float, seed: int) -> np.ndarray:
    """60 one-second prices for one minute: starts at open, ends EXACTLY at close at second 59,
    touches high and low once each (in a plausible order) and never leaves [low, high].
    Deterministic for a given seed, so a replay of the same minute is always identical."""
    n = SEC_PER_MIN
    if h - l < 1e-9:
        return np.full(n, c)
    rng = np.random.default_rng(seed)
    # which extreme comes first? Up-minutes more often dip first, down-minutes spike first.
    low_first = rng.random() < (0.6 if c >= o else 0.4)
    if o == l and o != h:   low_first = True
    elif o == h and o != l: low_first = False
    elif c == h and c != l: low_first = True
    elif c == l and c != h: low_first = False
    x1, x2 = (l, h) if low_first else (h, l)
    ta = 0 if x1 == o else int(rng.integers(2, 31))
    tb = 58 if x2 == c else int(rng.integers(ta + 6, 57))
    tb = min(tb, 58)
    ta = min(ta, tb - 1) if tb > 0 else ta
    xs = np.array([0, ta, tb, 59], dtype=float)
    ys = np.array([o, x1, x2, c], dtype=float)
    order = np.argsort(xs, kind="stable")
    base = np.interp(np.arange(n), xs[order], ys[order])
    # random-walk noise that is pinned to zero at every control point (brownian bridge)
    walk = np.cumsum(rng.normal(0, 1, n))
    noise = np.zeros(n)
    knots = sorted(set([0, ta, tb, 59]))
    for a, b in zip(knots[:-1], knots[1:]):
        seg = walk[a:b + 1] - walk[a]
        seg = seg - np.linspace(0, seg[-1], b - a + 1)
        noise[a:b + 1] = seg
    peak = np.abs(noise).max() or 1.0
    path = base + noise / peak * 0.15 * (h - l)
    path = np.clip(path, l, h)
    for t_i, v in zip(xs.astype(int), ys):      # force the exact control points
        path[t_i] = v
    return np.round(path, 3)


class ReplayEngine:
    def __init__(self, data_dir="data", clock=time.monotonic, news_csv="data/news.csv"):
        self.clock = clock                      # injectable so tests can fake wall time
        self.data_dir = Path(data_dir)
        self.m1 = self._load(Path(data_dir) / "xauusd_m1.parquet")
        self.tf = {k: self._load(Path(data_dir) / f"xauusd_{k.lower()}.parquet") for k in TF_SECONDS}
        self.data_start, self.data_end = int(self.m1["t"][0]), int(self.m1["t"][-1])
        self.news = self._load_news(news_csv)
        self.t = float(self.data_start)
        self.speed, self.running, self.finished, self.started = 1.0, False, False, False
        self._wall = self.clock()
        self._cache_key, self._cache_path = None, None
        self.events = []                        # notices for the UI ("market closed, skipped to ...")
        self.listener = None                    # broker hook: listener(t_old, t_new) after the clock moves
        # spread model: (array of unix seconds, base spread in $) -> array of spreads in $. Phase 4 replaces it.
        self.spread_fn = lambda secs, base: np.maximum(base, 0.01) + 0 * np.asarray(secs, dtype=float)

    def reload(self):
        """Read the price files again (new days were added). The clock, the trades and everything else stay where they are."""
        self._sync()
        m1 = self._load(self.data_dir / "xauusd_m1.parquet")
        tf = {k: self._load(self.data_dir / f"xauusd_{k.lower()}.parquet") for k in TF_SECONDS}
        self.m1, self.tf = m1, tf
        self.data_start, self.data_end = int(m1["t"][0]), int(m1["t"][-1])
        self.finished, self._cache_key = False, None
        self._wall = self.clock()

    def fork(self):
        """A second, independent clock over the same loaded price data (one per session tab; the data is not copied)."""
        e = copy.copy(self)
        e.t, e.speed, e.running, e.finished, e.started = float(e.data_start), 1.0, False, False, False
        e.events, e.listener, e._cache_key, e._cache_path, e._wall = [], None, None, None, e.clock()
        return e

    def adopt_data(self, other):
        """Use the price data `other` has just reloaded; this clock stays where it is."""
        self._sync()
        self.m1, self.tf, self.data_start, self.data_end = other.m1, other.tf, other.data_start, other.data_end
        self.finished, self._cache_key, self._wall = False, None, self.clock()

    # ---------- loading ----------
    @staticmethod
    def _load(path):
        d = pd.read_parquet(path)
        out = {"t": (d.index.values.astype("datetime64[s]").astype("int64"))}
        for col in ("open", "high", "low", "close", "volume", "spread"):
            out[col] = d[col].to_numpy(dtype="float64")
        return out

    @staticmethod
    def _load_news(path):
        p = Path(path)
        if not p.exists():
            return np.array([], dtype="int64")
        df = pd.read_csv(p)
        col = "time_utc" if "time_utc" in df.columns else df.columns[0]
        return np.sort(pd.to_datetime(df[col]).values.astype("datetime64[s]").astype("int64"))

    # ---------- clock control ----------
    def _sync(self):
        now = self.clock()
        if self.running and not self.finished:
            self._move(self.t + (now - self._wall) * self.speed)
        self._wall = now

    def _move(self, new_t):
        """Move the clock forward (never backward) and handle the end of data / market closures."""
        if new_t <= self.t:
            return
        old = self.t
        self.t = new_t
        self._resolve()
        if self.t >= self.data_end + SEC_PER_MIN:
            self.t, self.running, self.finished = float(self.data_end + SEC_PER_MIN - 1), False, True
            self.events.append("End of available data reached.")
        if self.listener:                       # let the broker replay every second we just passed
            self.listener(old, self.t)

    def tick_stream(self, t0, t1):
        """Yield (seconds, bids, asks) arrays for every whole second s with floor(t0) < s <= floor(t1),
        one chunk per M1 bar.  These are exactly the prices the chart showed (same tick_path)."""
        s_lo, s_hi = int(t0) + 1, int(t1)
        if s_lo > s_hi:
            return
        mt = self.m1["t"]
        k0 = int(np.searchsorted(mt, (s_lo // 60) * 60, "left"))
        k1 = int(np.searchsorted(mt, (s_hi // 60) * 60, "right"))
        for k in range(k0, k1):
            m = int(mt[k]); lo, hi = max(s_lo, m), min(s_hi, m + 59)
            if lo > hi:
                continue
            path = self._path(k, m)
            secs = np.arange(lo, hi + 1)
            bids = path[lo - m:hi - m + 1]
            yield secs, bids, bids + self.spread_fn(secs, self.m1["spread"][k] * POINT)

    def _path(self, k, m):
        if self._cache_key != m:
            m1 = self.m1
            self._cache_path = tick_path(m1["open"][k], m1["high"][k], m1["low"][k], m1["close"][k], m)
            self._cache_key = m
        return self._cache_path

    def quote(self):
        """(unix_now, bid, ask) at the current simulated second."""
        self._sync()
        k, rev, kk = self._live()
        if rev is not None:
            bid, base = float(rev[-1]), float(self.m1["spread"][k]) * POINT
        else:
            last = max(kk - 1, 0)
            bid, base = float(self.m1["close"][last]), float(self.m1["spread"][last]) * POINT
        spread = float(self.spread_fn(np.array([int(self.t)]), base)[0])
        return int(self.t), round(bid, 3), round(bid + spread, 3)

    def _bar_index(self, minute_start):
        k = int(np.searchsorted(self.m1["t"], minute_start, "left"))
        has = k < len(self.m1["t"]) and self.m1["t"][k] == minute_start
        return k, has

    def _resolve(self):
        """If the clock sits in a long hole in the data (weekend, holiday) jump to the next bar."""
        m = int(self.t // 60) * 60
        k, has = self._bar_index(m)
        if has or k >= len(self.m1["t"]) or k == 0:
            return
        missing_min = (self.m1["t"][k] - m) / 60       # minutes of no data from here
        before_min = (m - self.m1["t"][k - 1]) / 60    # how long the hole has already lasted
        if missing_min + before_min > GAP_SKIP_MINUTES:
            ts = pd.Timestamp(int(self.m1["t"][k]), unit="s")
            self.events.append(f"Market closed - skipped to reopen at {ts:%Y-%m-%d %H:%M} (server/UTC)")
            self.t = float(self.m1["t"][k])

    def start(self, start_ts: int):
        """Begin a replay at a server-time unix timestamp (seconds)."""
        self.t = float(max(self.data_start, min(int(start_ts), self.data_end)))
        self.start_t = int(self.t)                  # remembered so a session can be replayed from its beginning
        self.finished, self.running, self.started = False, True, True
        self.events = []
        self._resolve()
        self._wall = self.clock()

    def restore(self, t, speed, start_t, running=False):
        """Put the clock back exactly where a saved session left it (paused unless told otherwise)."""
        self.t, self.speed, self.start_t = float(t), float(speed), int(start_t)
        self.running, self.finished, self.started, self.events = bool(running), False, True, []
        self._cache_key = None; self._wall = self.clock()

    def seek(self, ts: int):
        """Test helper: jump the clock without time passing (forward only)."""
        self._move(float(ts))

    def pause(self):  self._sync(); self.running = False
    def resume(self):
        if not self.finished: self._sync(); self.running = True; self._wall = self.clock()
    def set_speed(self, s: float):
        self._sync(); self.speed = max(0.1, float(s))

    def jump(self, seconds: float):
        self._sync(); self._move(self.t + seconds); self._wall = self.clock()

    def rewind(self, seconds: float):
        """Move the clock BACK (the chart shows the past again). The server only allows this when it cannot corrupt the account."""
        self._sync(); t = max(float(self.data_start), self.t - float(seconds))
        self.t, self.finished = t, False; self._cache_key = None; self._resolve(); self._wall = self.clock()

    def jump_to_next_news(self, lead_seconds=60):
        """Jump to `lead_seconds` before the next news event (None if there is none)."""
        self._sync()
        i = int(np.searchsorted(self.news, self.t + lead_seconds + 1, "left"))
        if i >= len(self.news):
            return None
        self._move(float(self.news[i] - lead_seconds)); self._wall = self.clock()
        return int(self.news[i])

    # ---------- live minute ----------
    def _live(self):
        """Return (bar_index or None, revealed price array up to the current second)."""
        m = int(self.t // 60) * 60
        k, has = self._bar_index(m)
        if not has:
            return None, None, k
        sec = min(int(self.t - m), 59)
        return k, self._path(k, m)[:sec + 1], k

    # ---------- public views ----------
    def state(self):
        _, bid, ask = self.quote()
        _, rev, _ = self._live()
        ev, self.events = self.events, []
        return {"now": int(self.t), "now_iso": f"{pd.Timestamp(int(self.t), unit='s'):%Y-%m-%d %H:%M:%S}",
                "bid": bid, "ask": ask, "spread": round(ask - bid, 3),
                "speed": self.speed, "running": self.running, "finished": self.finished,
                "started": self.started, "market_open": rev is not None, "events": ev,
                "data_start": self.data_start, "data_end": self.data_end}

    def candles(self, tf: str, count: int = 1000):
        """Last `count` candles of timeframe `tf` as of the current simulated time (no future)."""
        self._sync()
        per, t = TF_SECONDS[tf], self.t
        d = self.tf[tf]
        n_done = int(np.searchsorted(d["t"], t - per, "right"))   # periods that fully ended
        lo = max(0, n_done - count)
        rows = [(int(d["t"][i]), d["open"][i], d["high"][i], d["low"][i], d["close"][i], d["volume"][i])
                for i in range(lo, n_done)]
        forming = self._forming(per)
        if forming:
            rows.append(forming)
        return [{"time": r[0], "open": r[1], "high": r[2], "low": r[3], "close": r[4], "volume": r[5]}
                for r in rows[-count:]]

    def _forming(self, per):
        m = int(self.t // 60) * 60
        ps = int(self.t // per) * per
        m1 = self.m1
        i0 = int(np.searchsorted(m1["t"], ps, "left"))
        i1 = int(np.searchsorted(m1["t"], m, "left"))        # finished minutes only (< current minute)
        o = h = l = c = None; v = 0.0
        if i1 > i0:
            o, h, l, c = m1["open"][i0], m1["high"][i0:i1].max(), m1["low"][i0:i1].min(), m1["close"][i1 - 1]
            v = m1["volume"][i0:i1].sum()
        k, rev, _ = self._live()
        if rev is not None:
            po, ph, pl, pc = m1["open"][k], rev.max(), rev.min(), rev[-1]
            vol = m1["volume"][k] * len(rev) / 60.0
            if o is None: o, h, l = po, ph, pl
            else: h, l = max(h, ph), min(l, pl)
            c, v = pc, v + vol
        if o is None:
            return None
        return (ps, float(o), float(h), float(l), float(c), float(v))
