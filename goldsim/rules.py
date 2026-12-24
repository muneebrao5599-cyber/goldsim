"""Market-behaviour rules (spread widening, news effects, swap times) driven by config/rules.json.

Everything here is an APPROXIMATION of how a broker like Exness behaves.  All numbers are in the
config file so you can change them.  The functions are vectorised over numpy arrays of unix seconds.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf8"))


class MarketRules:
    def __init__(self, rules, m1_times):
        self.cfg = rules
        sp = rules["spread"]
        self.hour_mult = np.array([sp["hour_multiplier_utc"].get(str(h), 1.0) for h in range(24)])
        # New York 17:00 every day (DST-aware) -> UTC seconds.  Used for rollover spread and swap.
        days = pd.date_range("2017-04-20", "2028-01-01", freq="D")
        ny_h = rules["swap"]["ny_hour"]
        local = (days + pd.Timedelta(hours=ny_h)).tz_localize("America/New_York")
        self.roll_t = local.tz_convert("UTC").tz_localize(None).values.astype("datetime64[s]").astype("int64")
        self.roll_dow = np.asarray(days.dayofweek)
        # weekend / holiday re-opens = first M1 bar after a gap longer than 12 hours
        self.set_bars(m1_times)
        self.set_events([], [])

    def set_bars(self, m1_times):
        mt = np.asarray(m1_times)
        self.reopen_t = mt[1:][np.diff(mt) > 12 * 3600]

    # ------------------------------------------------------------------ news
    def set_events(self, times, impacts):
        """times: unix seconds, impacts: 'high' | 'medium' | 'low' (same length)."""
        order = np.argsort(times) if len(times) else []
        self.ev_t = np.asarray(times, dtype="int64")[order] if len(times) else np.array([], dtype="int64")
        self.ev_imp = np.asarray(impacts, dtype=object)[order] if len(times) else np.array([], dtype=object)

    def _news_scan(self, secs, key_mult, key_before, key_after):
        """Largest multiplier of any event whose [before, after] window contains each second."""
        out = np.ones(len(secs))
        n = self.cfg["news"]
        if not (n.get("enabled", True) and len(self.ev_t)):
            return out
        for imp in ("high", "medium", "low"):
            r = n[imp]; m = r[key_mult]
            if not m or m <= 1: continue
            ts = self.ev_t[self.ev_imp == imp]
            if not len(ts): continue
            i = np.searchsorted(ts, secs)                      # next event at/after each second
            for j in (i - 1, i):
                ok = (j >= 0) & (j < len(ts)); jj = np.clip(j, 0, len(ts) - 1)
                d = secs - ts[jj]                              # >0 = after the event
                inside = ok & (d >= -r[key_before] * 60) & (d <= r[key_after] * 60)
                out = np.where(inside, np.maximum(out, m), out)
        return out

    # ------------------------------------------------------------------ spread
    def spread_multiplier(self, secs):
        secs = np.asarray(secs, dtype="int64")
        mult = self.hour_mult[(secs // 3600) % 24].astype(float)
        sp = self.cfg["spread"]; spike = np.ones(len(secs))
        if sp["rollover"]["enabled"]:
            r = sp["rollover"]; i = np.searchsorted(self.roll_t, secs)
            for j in (i - 1, i):
                jj = np.clip(j, 0, len(self.roll_t) - 1); d = secs - self.roll_t[jj]
                inside = (d >= -r["minutes_before"] * 60) & (d <= r["minutes_after"] * 60) & (self.roll_dow[jj] < 5)
                spike = np.where(inside, np.maximum(spike, r["multiplier"]), spike)
        if sp["weekend_open"]["enabled"] and len(self.reopen_t):
            w = sp["weekend_open"]; i = np.searchsorted(self.reopen_t, secs, side="right") - 1
            d = secs - self.reopen_t[np.clip(i, 0, len(self.reopen_t) - 1)]
            inside = (i >= 0) & (d >= 0) & (d <= w["minutes"] * 60)
            taper = 1 + (w["multiplier"] - 1) * (1 - d / (w["minutes"] * 60 + 1e-9))   # fades back to normal
            spike = np.where(inside, np.maximum(spike, taper), spike)
        spike = np.maximum(spike, self._news_scan(secs, "spread_multiplier", "spread_minutes_before", "spread_minutes_after"))
        return mult * spike

    def jitter(self, secs):
        """Deterministic pseudo-random wobble in [-jitter, +jitter], changing every 10 seconds."""
        h = ((np.asarray(secs, dtype="int64") // 10) * 2654435761) & 0xFFFFFFFF
        return (h / 2 ** 32 - 0.5) * 2 * self.cfg["spread"]["jitter"]

    # ------------------------------------------------------------------ slippage / leverage / swap
    def slippage_mult(self, t):
        return float(self._news_scan(np.array([int(t)]), "slippage_multiplier", "spread_minutes_before", "spread_minutes_after")[0])

    def leverage_cap(self, t):
        """Maximum leverage allowed at time t (None = no cap) – reduced around high-impact news."""
        n = self.cfg["news"]
        if not (n.get("enabled", True) and len(self.ev_t)):
            return None
        cap = None
        for imp in ("high", "medium", "low"):
            r = n[imp]
            if not r.get("max_leverage"): continue
            ts = self.ev_t[self.ev_imp == imp]
            d = t - ts
            if np.any((d >= -r["leverage_minutes_before"] * 60) & (d <= r["leverage_minutes_after"] * 60)):
                cap = r["max_leverage"] if cap is None else min(cap, r["max_leverage"])
        return cap

    def swap_events(self, t_after, t_upto):
        """Rollover moments in (t_after, t_upto] on weekdays: list of (unix_time, is_triple_day)."""
        lo, hi = np.searchsorted(self.roll_t, [t_after, t_upto], side="right")
        tr = self.cfg["swap"]["triple_weekday"]
        return [(int(self.roll_t[i]), bool(self.roll_dow[i] == tr)) for i in range(lo, hi) if self.roll_dow[i] < 5]
