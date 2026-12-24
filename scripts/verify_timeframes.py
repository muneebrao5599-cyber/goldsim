"""Compare OUR candles (built from M1) with MT5's own native candles. Read-only."""
import sys; sys.path.insert(0, ".")
import MetaTrader5 as mt5, pandas as pd
from goldsim.timeframes import *
mt5.initialize(); S = "XAUUSDm"
m1 = load_m1(); end = m1.index.max().floor("D")   # compare only completed days
tfmap = {"M5": mt5.TIMEFRAME_M5, "M15": mt5.TIMEFRAME_M15, "M30": mt5.TIMEFRAME_M30,
         "H1": mt5.TIMEFRAME_H1, "H4": mt5.TIMEFRAME_H4, "D1": mt5.TIMEFRAME_D1}
for tf, c in tfmap.items():
    n = {"D1": 2900}.get(tf, 100000)
    r = pd.DataFrame(mt5.copy_rates_from_pos(S, c, 1, n)); r["time"] = pd.to_datetime(r["time"], unit="s")
    nat = r.set_index("time")[["open","high","low","close"]]
    nat = nat[(nat.index >= DATA_START) & (nat.index < end)]
    ours = resample(m1, tf)[["open","high","low","close"]]; ours = ours[ours.index.isin(nat.index) | ours.index.isin(nat.index)]
    ours = ours[(ours.index >= nat.index.min()) & (ours.index < end)]
    j = nat.join(ours, how="outer", lsuffix="_mt5", rsuffix="_ours")
    only_mt5 = j.open_ours.isna().sum(); only_ours = j.open_mt5.isna().sum()
    both = j.dropna()
    diff = pd.concat([(both[f"{k}_mt5"]-both[f"{k}_ours"]).abs() for k in ("open","high","low","close")], axis=1).max(axis=1)
    print(f"{tf:>3}: native={len(nat):>6} ours={len(ours):>6} | only-in-MT5={only_mt5} only-in-ours={only_ours} | exact match={(diff<1e-6).mean():.2%} | max diff=${diff.max():.3f}")
mt5.shutdown()
# time zone round-trip test
t = pd.Timestamp("2024-03-15 09:30")                       # typed by user in Pakistan time
srv = from_display(t, "Pakistan (UTC+5)"); print("\nPakistan 09:30 ->", srv, "server | back:", to_display(pd.DatetimeIndex([srv]), "Pakistan (UTC+5)")[0])
