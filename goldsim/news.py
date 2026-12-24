"""News calendar: loads data/news/*.csv, serves it WITHOUT leaking the future, and imports user CSVs.

CSV columns (only time_utc and event are required):
    time_utc  event  currency  impact(high|medium|low)  forecast  previous  actual  source
Files: fomc.csv (Fed website), fred.csv (FRED/ALFRED), custom.csv (your own import; wins over the others
for the same time + event).  Times are UTC.

No-leak rules: an event's `actual` and `previous` are only returned once its release time has passed.
Before that the calendar shows only what a real calendar shows ahead of time: name, time, impact and a
forecast (if you imported one).
"""
import io
from pathlib import Path
import numpy as np
import pandas as pd

COLUMNS = ["time_utc", "event", "currency", "impact", "forecast", "previous", "actual", "source"]
IMPACTS = ("high", "medium", "low")
TEMPLATE = ("time_utc,event,currency,impact,forecast,previous,actual,source\n"
            "2026-03-06 13:30:00,Non-Farm Payrolls,USD,high,160K,143K,151K,my own notes\n"
            "2026-03-12 12:30:00,CPI m/m,USD,high,0.3%,0.4%,0.2%,my own notes\n")


class NewsError(ValueError):
    pass


class NewsCalendar:
    def __init__(self, folder="data/news"):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.load()

    def load(self):
        frames = []
        for name in ("fomc.csv", "fred.csv", "custom.csv"):          # later files win on duplicates
            p = self.folder / name
            if p.exists() and p.stat().st_size:
                d = pd.read_csv(p, dtype=str, keep_default_na=False)
                d["_prio"] = {"fomc.csv": 0, "fred.csv": 1, "custom.csv": 2}[name]
                frames.append(d)
        if not frames:
            self.df = pd.DataFrame(columns=COLUMNS + ["t"])
            return
        d = pd.concat(frames, ignore_index=True)
        for c in COLUMNS:
            if c not in d: d[c] = ""
        d["t"] = pd.to_datetime(d["time_utc"]).values.astype("datetime64[s]").astype("int64")
        d = d.sort_values(["_prio"]).drop_duplicates(["t", "event"], keep="last").sort_values("t").reset_index(drop=True)
        d["impact"] = d["impact"].str.lower().where(d["impact"].str.lower().isin(IMPACTS), "medium")
        self.df = d[COLUMNS + ["t"]]

    # ------------------------------------------------------------------ views
    @property
    def times(self):
        return self.df["t"].to_numpy(dtype="int64")

    def jump_times(self, min_impact="medium"):
        keep = ["high"] if min_impact == "high" else ["high", "medium"]
        return self.df.loc[self.df["impact"].isin(keep), "t"].to_numpy(dtype="int64")

    def released(self, now, limit=400, since=None):
        """Events whose time has passed (full details), newest last."""
        d = self.df[self.df["t"] <= now]
        if since is not None: d = d[d["t"] >= since]
        return d.tail(limit).to_dict("records")

    def upcoming(self, now, horizon_days=7, limit=10):
        """Future events as a real calendar shows them: name/time/impact/forecast only. actual/previous stay hidden."""
        d = self.df[(self.df["t"] > now) & (self.df["t"] <= now + horizon_days * 86400)].head(limit)
        return [{"t": r.t, "time_utc": r.time_utc, "event": r.event, "currency": r.currency, "impact": r.impact,
                 "forecast": r.forecast, "previous": "", "actual": "", "source": r.source} for r in d.itertuples()]

    def released_count(self, now):
        return int(np.searchsorted(self.times, now, "right"))

    def next_event(self, now):
        i = int(np.searchsorted(self.times, now, "right"))
        if i >= len(self.df): return None
        r = self.df.iloc[i]
        return {"t": int(r["t"]), "event": r["event"], "impact": r["impact"]}

    # ------------------------------------------------------------------ import
    def import_csv(self, text):
        """Merge a user CSV into custom.csv. Returns (rows_added, warnings)."""
        try:
            d = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)
        except Exception as e:
            raise NewsError(f"Could not read the CSV: {e}")
        d.columns = [c.strip().lower() for c in d.columns]
        for need in ("time_utc", "event"):
            if need not in d.columns: raise NewsError(f"Missing column '{need}'. Required: time_utc, event")
        for c in COLUMNS:
            if c not in d: d[c] = ""
        warn, good = [], []
        for i, r in d.iterrows():
            try:
                ts = pd.Timestamp(r["time_utc"])
                if ts.tzinfo is not None: ts = ts.tz_convert("UTC").tz_localize(None)
            except Exception:
                warn.append(f"row {i + 2}: bad time '{r['time_utc']}' (use YYYY-MM-DD HH:MM:SS in UTC)"); continue
            if not str(r["event"]).strip():
                warn.append(f"row {i + 2}: empty event name"); continue
            imp = str(r["impact"]).strip().lower()
            if imp not in IMPACTS:
                if imp: warn.append(f"row {i + 2}: impact '{imp}' not high/medium/low, using medium")
                imp = "medium"
            good.append({"time_utc": ts.strftime("%Y-%m-%d %H:%M:%S"), "event": str(r["event"]).strip(), "currency": r["currency"] or "USD",
                         "impact": imp, "forecast": r["forecast"], "previous": r["previous"], "actual": r["actual"], "source": r["source"] or "custom import"})
        if not good: raise NewsError("No usable rows. " + "; ".join(warn[:3]))
        new = pd.DataFrame(good, columns=COLUMNS)
        p = self.folder / "custom.csv"
        if p.exists() and p.stat().st_size:
            old = pd.read_csv(p, dtype=str, keep_default_na=False)
            new = pd.concat([old, new]).drop_duplicates(["time_utc", "event"], keep="last")
        new.sort_values("time_utc").to_csv(p, index=False)
        self.load()
        return len(good), warn
