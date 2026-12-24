"""Export XAUUSDm M1 history from the logged-in MT5 demo terminal to Parquet (read-only).
Times are saved exactly as the broker server reports them ("server time"); see data/README_data.txt."""
import MetaTrader5 as mt5, pandas as pd, datetime as dt, sys
from pathlib import Path
SYM = "XAUUSDm"; OUT = "data/xauusd_m1_server.parquet"
if not mt5.initialize(): sys.exit(mt5.last_error())
mt5.symbol_select(SYM, True)
r = mt5.copy_rates_from_pos(SYM, mt5.TIMEFRAME_M1, 0, 5_000_000)
tick = mt5.symbol_info_tick(SYM)
print("last tick server time:", dt.datetime.fromtimestamp(tick.time, dt.timezone.utc), "| PC UTC now:", dt.datetime.now(dt.timezone.utc))
mt5.shutdown()
df = pd.DataFrame(r)
df["time"] = pd.to_datetime(df["time"], unit="s")          # naive = broker server clock
df = df.rename(columns={"tick_volume": "volume"})[["time","open","high","low","close","volume","spread"]]
df = df.drop_duplicates("time").sort_values("time").reset_index(drop=True)
df.to_parquet(OUT, index=False)
Path("data/SAMPLE_PRICES.txt").unlink(missing_ok=True)      # real prices from here on
print("saved", len(df), "rows", df.time.min(), "->", df.time.max())
