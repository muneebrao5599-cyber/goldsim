"""Add the newest XAUUSD minute bars from your MT5 DEMO terminal to the price files (read-only on MT5).

Run by the server in its own process (python -m goldsim.updater), so it never disturbs live mode. It only ADDS bars:
the history already saved stays as it is. MT5 must be installed and logged in to the demo account (it is started if closed).
The last line printed is JSON: {"ok":..., "added":..., "last":..., "error":...}
"""
import json, sys, datetime as dt
from pathlib import Path
import pandas as pd
from .timeframes import load_m1, resample, TIMEFRAMES

SYMBOL = "XAUUSDm"
COLS = ["time", "open", "high", "low", "close", "volume", "spread"]
MAX_HOLE = pd.Timedelta(days=4)                 # longer than any weekend + holiday: MT5 history not synced yet


def merge(old, new, now):
    """old + new bars (naive UTC 'time' column). The minute still forming is left out. Returns (merged, bars_added)."""
    new = new[new["time"] < pd.Timestamp(now).floor("min")]
    if new.empty: return old, 0
    last = old["time"].max()
    later = new[new["time"] > last]
    if later.empty: return old, 0
    if later["time"].min() - last > MAX_HOLE:
        raise RuntimeError(f"MT5 gave no bars between {last} and {later['time'].min()} - open MT5, let the chart load, then try again")
    out = pd.concat([old, later[COLS]], ignore_index=True).drop_duplicates("time").sort_values("time").reset_index(drop=True)
    return out, len(out) - len(old)


def write(df, path, index):
    tmp = Path(str(path) + ".tmp"); df.to_parquet(tmp, index=index); tmp.replace(path)      # never a half-written file


def build(data_dir):
    m1 = load_m1(str(Path(data_dir) / "xauusd_m1_server.parquet"))
    for tf in TIMEFRAMES: write(resample(m1, tf), Path(data_dir) / f"xauusd_{tf.lower()}.parquet", True)


def fetch(since):
    """Closed and forming M1 bars from the demo terminal since `since` (naive UTC)."""
    import time, MetaTrader5 as mt5
    if not mt5.initialize(timeout=60000): raise RuntimeError(f"Could not reach MetaTrader 5: {mt5.last_error()}. Open MT5 and log in to your demo account.")
    try:
        a = mt5.account_info()
        if a is None or a.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO: raise RuntimeError("MT5 is not logged in to a DEMO account - nothing was read.")
        mt5.symbol_select(SYMBOL, True)
        start = since.to_pydatetime().replace(tzinfo=dt.timezone.utc)
        for _ in range(4):                       # right after MT5 starts, history may still be loading
            r = mt5.copy_rates_range(SYMBOL, mt5.TIMEFRAME_M1, start, dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=1))
            if r is not None and len(r) > 1: break
            time.sleep(5)
    finally: mt5.shutdown()
    if r is None or not len(r): return pd.DataFrame(columns=COLS)
    df = pd.DataFrame(r); df["time"] = pd.to_datetime(df["time"], unit="s")
    return df.rename(columns={"tick_volume": "volume"})[COLS]


def run(data_dir="data", fetcher=fetch, now=None):
    raw = Path(data_dir) / "xauusd_m1_server.parquet"
    old = pd.read_parquet(raw)
    new = fetcher(old["time"].max() - pd.Timedelta(hours=1))
    out, added = merge(old, new, now or dt.datetime.now(dt.timezone.utc).replace(tzinfo=None))
    if added: write(out, raw, False)
    m1 = Path(data_dir) / "xauusd_m1.parquet"
    if added or not m1.exists() or pd.read_parquet(m1).index[-1] < out["time"].max(): build(data_dir)   # also repairs an interrupted update
    return {"ok": True, "added": added, "last": str(out["time"].max())}


if __name__ == "__main__":
    try: res = run()
    except Exception as ex: res = {"ok": False, "added": 0, "error": str(ex)}
    print(json.dumps(res)); sys.exit(0 if res["ok"] else 1)
