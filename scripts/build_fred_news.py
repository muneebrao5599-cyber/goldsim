"""Build data/news/fred.csv from the St. Louis Fed's FRED / ALFRED web service (free personal API key).

Run:   set FRED_API_KEY=your_key   then   python scripts/build_fred_news.py
The key is read from the environment ONLY - it is never written to any file.

How it works: for every series we ask FRED for ALL VINTAGES (output_type=2).  A vintage date is a day on
which the series changed, i.e. a release day.  For each release day we read the data exactly as it looked
THAT day, so `actual` is the first-published number and `previous` is the prior period as revised at release
(the same way NFP is reported: new level minus revised prior level).  FORECASTS are not available from any free
source - that column stays empty unless you import your own CSV.

Times: all these releases come out at 08:30 New York time (converted to UTC, DST-aware).  Rare exceptions exist.
"""
import json, os, sys, time, urllib.request
import numpy as np
import pandas as pd

KEY = os.environ.get("FRED_API_KEY")
if not KEY:
    sys.exit("Set FRED_API_KEY first (see the top of this file).")
START_EVENTS = pd.Timestamp("2017-04-20")           # a little before the M1 data starts
END = pd.Timestamp.today().strftime("%Y-%m-%d")

def get(path, **q):
    q.update(api_key=KEY, file_type="json")
    url = "https://api.stlouisfed.org/fred/" + path + "?" + "&".join(f"{a}={b}" for a, b in q.items())
    for attempt in range(3):
        try:
            return json.loads(urllib.request.urlopen(url, timeout=120).read())
        except Exception as e:
            if attempt == 2: raise
            time.sleep(3)

def vintages(series):
    """DataFrame: rows = observation dates, columns = vintage (release) dates, values as first/then known."""
    j = get("series/observations", series_id=series, observation_start="2015-12-01", realtime_start="2017-01-01",
            realtime_end=END, output_type=2)
    rows = j["observations"]
    df = pd.DataFrame(rows).set_index("date")
    df.index = pd.to_datetime(df.index)
    df.columns = [pd.Timestamp(c.split("_")[-1]) for c in df.columns]
    return df.apply(pd.to_numeric, errors="coerce").sort_index(axis=1)

# name, series, transform, number format, impact
SPECS = [
    ("Non-Farm Payrolls",           "PAYEMS",   "diff",  lambda x: f"{x:+,.0f}K", "high"),
    ("Unemployment Rate",           "UNRATE",   "level", lambda x: f"{x:.1f}%",   "high"),
    ("CPI m/m",                     "CPIAUCSL", "pct",   lambda x: f"{x:+.1f}%",  "high"),
    ("Core CPI m/m",                "CPILFESL", "pct",   lambda x: f"{x:+.1f}%",  "high"),
    ("CPI y/y",                     "CPIAUCNS", "yoy",   lambda x: f"{x:.1f}%",   "high"),
    ("PPI m/m",                     "PPIFIS",   "pct",   lambda x: f"{x:+.1f}%",  "medium"),
    ("Retail Sales m/m",            "RSAFS",    "pct",   lambda x: f"{x:+.1f}%",  "medium"),
    ("PCE Price Index m/m",         "PCEPI",    "pct",   lambda x: f"{x:+.1f}%",  "medium"),
    ("Core PCE Price Index m/m",    "PCEPILFE", "pct",   lambda x: f"{x:+.1f}%",  "medium"),
    ("GDP q/q annualized",          "A191RL1Q225SBEA", "gdp", lambda x: f"{x:.1f}%", "high"),
    ("Unemployment Claims",         "ICSA",     "claims", lambda x: f"{x/1000:,.0f}K", "medium"),
]

def value(kind, col, obs_date):
    """The headline number for observation `obs_date` as known in vintage column `col`."""
    s = col.dropna()
    if obs_date not in s.index: return None
    i = s.index.get_loc(obs_date)
    if kind in ("level", "gdp", "claims"): return float(s.iloc[i])
    if i < 1: return None
    if kind == "diff": return float(s.iloc[i] - s.iloc[i - 1])
    if kind == "pct": return float((s.iloc[i] / s.iloc[i - 1] - 1) * 100)
    if kind == "yoy":
        back = obs_date - pd.DateOffset(years=1)
        return float((s.iloc[i] / s.loc[back] - 1) * 100) if back in s.index else None

def ny_830_to_utc(d):
    return (pd.Timestamp(d.date()) + pd.Timedelta(hours=8, minutes=30)).tz_localize("America/New_York").tz_convert("UTC").tz_localize(None)

out = []
for name, series, kind, fmt, impact in SPECS:
    print(f"{name:28s} {series:16s}", end=" ", flush=True)
    df = vintages(series); n0 = len(out)
    prev_latest, prev_vals, est = None, {}, {}
    for v in df.columns:
        col = df[v].dropna()
        if col.empty: continue
        latest = col.index[-1]
        new_obs = prev_latest is None or latest > prev_latest
        changed = (kind == "gdp" and not new_obs and prev_vals.get(latest) is not None and abs(col.loc[latest] - prev_vals[latest]) > 1e-9)
        if v >= START_EVENTS and (new_obs or changed) and prev_latest is not None:
            actual = value(kind, df[v], latest)
            prev_obs = col.index[-2] if len(col) > 1 else None
            previous = value(kind, df[v], prev_obs) if prev_obs is not None else None
            label, imp = name, impact
            if kind == "gdp":
                k = est.get(latest, 0) + 1; est[latest] = k
                if k > 3: prev_latest, prev_vals = latest, col.to_dict(); continue
                label = f"GDP q/q annualized ({['advance', '2nd estimate', '3rd estimate'][k - 1]})"
                imp = "high" if k == 1 else "medium"
            if actual is not None:
                out.append({"time_utc": ny_830_to_utc(v).strftime("%Y-%m-%d %H:%M:%S"), "event": label, "currency": "USD", "impact": imp,
                            "forecast": "", "previous": fmt(previous) if previous is not None else "", "actual": fmt(actual),
                            "source": f"FRED {series} first release, period {latest:%Y-%m}"})
        elif kind == "gdp" and new_obs:
            est[latest] = est.get(latest, 0) + 1
        prev_latest, prev_vals = latest, col.to_dict()
    print(len(out) - n0, "events")

# Fed funds target rate for FOMC decisions (actual = new upper bound, previous = old)
fo = pd.read_csv("data/news/fomc.csv", dtype=str, keep_default_na=False)
r = get("series/observations", series_id="DFEDTARU", observation_start="2016-12-01", realtime_start=END, realtime_end=END)["observations"]
rate = pd.Series({pd.Timestamp(o["date"]): float(o["value"]) for o in r if o["value"] != "."})
n_fomc = 0
for _, row in fo.iterrows():
    t = pd.Timestamp(row["time_utc"]); d = pd.Timestamp(t.date())
    if t > pd.Timestamp.today(): continue
    before = rate[rate.index <= d]; after = rate[rate.index >= d + pd.Timedelta(days=1)]
    if before.empty or after.empty: continue
    out.append({**row.to_dict(), "previous": f"{before.iloc[-1]:.2f}%", "actual": f"{after.iloc[0]:.2f}%",
                "source": "federalreserve.gov (date) + FRED DFEDTARU (upper target)"}); n_fomc += 1
print("FOMC rows with rates:", n_fomc)

res = pd.DataFrame(out).drop_duplicates(["time_utc", "event"]).sort_values("time_utc")
res.to_csv("data/news/fred.csv", index=False)
print("saved", len(res), "events to data/news/fred.csv", res.time_utc.iloc[0], "->", res.time_utc.iloc[-1])
