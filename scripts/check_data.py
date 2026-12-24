"""Quality report for the M1 export: coverage per year, gaps, weekend gap, bad candles, spread."""
import pandas as pd, numpy as np
df = pd.read_parquet("data/xauusd_m1_server.parquet")
t = df.time
print("Rows:", len(df), "| range:", t.min(), "->", t.max())
print("\nBars per year (full year of 24x5 ~ 360k):"); print(df.groupby(t.dt.year).size().to_string())
# bad candles
bad = {
 "high < max(open,close,low)": (df.high < df[["open","close","low"]].max(axis=1)),
 "low > min(open,close,high)": (df.low > df[["open","close","high"]].min(axis=1)),
 "zero/neg price": (df[["open","high","low","close"]] <= 0).any(axis=1),
 "NaN": df[["open","high","low","close"]].isna().any(axis=1),
 "flat bar (O=H=L=C)": (df.open==df.high)&(df.high==df.low)&(df.low==df.close),
}
print("\nBad candle counts:"); [print(f"  {k}: {int(v.sum())}") for k,v in bad.items()]
rng = df.high - df.low
jump = (df.open - df.close.shift()).abs()
print(f"  M1 range > $15: {(rng>15).sum()} | open-vs-prev-close jump > $10 (excluding weekend): see below")
big = df[(rng>15)].head(8); print(big[["time","open","high","low","close"]].to_string(index=False))
# gaps
gap = t.diff().dt.total_seconds().div(60)
g = df.assign(gap=gap, prev=t.shift())
gaps = g[g.gap>1]
wk = gaps[gaps.gap>=60*24]   # >= 1 day
intra = gaps[(gaps.gap>5)&(gaps.gap<60*24)]
print(f"\nGaps > 1 min: {len(gaps)} | weekend/holiday-sized (>=24h): {len(wk)} | mid-session gaps 5min..24h: {len(intra)}")
wd = wk.copy(); wd["prev_dow"]=wd.prev.dt.day_name(); wd["gap_h"]=(wd.gap/60).round(1)
print("Typical weekend gap (hours) median:", wd.gap_h.median(), "| close->open weekday of week close:", wd.prev_dow.value_counts().to_dict())
print("\nLongest mid-session gaps:"); print(intra.sort_values("gap",ascending=False).head(12)[["prev","time","gap"]].rename(columns={"prev":"gap_from","time":"gap_to","gap":"minutes"}).to_string(index=False))
print("\nMid-session gaps per year:"); print(intra.groupby(intra.time.dt.year).size().to_string())
# server-time sanity: weekly open hour (Sunday/Monday first bar) should be constant for UTC servers w/o DST
wo = wk.time.dt.hour*60 + wk.time.dt.minute
print("\nWeek-open first bar (minute of day) by year, most common:")
print(wk.assign(m=wo, y=wk.time.dt.year).groupby("y").m.agg(lambda s: s.mode().iat[0]).to_string())
print("Week-open weekdays:", wk.time.dt.day_name().value_counts().to_dict())
print("\nSpread column (points, 0.001): median per year"); print(df.groupby(t.dt.year).spread.median().to_string())
print("Price range:", df.low.min(), df.high.max())
