"""Build one Parquet file per timeframe from M1. Run via run.bat or: python scripts/build_data.py"""
import sys; sys.path.insert(0, ".")
from goldsim.timeframes import load_m1, resample, TIMEFRAMES
m1 = load_m1()
print(f"M1: {len(m1):,} bars {m1.index.min()} -> {m1.index.max()}")
for tf in TIMEFRAMES:
    d = resample(m1, tf); d.to_parquet(f"data/xauusd_{tf.lower()}.parquet")
    print(f"{tf:>3}: {len(d):>9,} candles")
