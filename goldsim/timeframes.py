"""Single source of truth: M1 candles -> every other timeframe, plus time-zone helpers.

All stored times are BROKER SERVER TIME, which we verified equals UTC (Exness).
Only the display layer converts to another zone (e.g. Pakistan, UTC+5).
"""
import pandas as pd

DATA_START = pd.Timestamp("2017-05-01")          # real M1 coverage starts here (user widened from 2026)
TIMEFRAMES = {"M1": "1min", "M5": "5min", "M15": "15min", "M30": "30min",
              "H1": "1h", "H4": "4h", "D1": "1D"}

# Display zones the chart can switch between (IANA names; Asia/Karachi has no DST = UTC+5)
DISPLAY_ZONES = {"UTC (Exness server)": "UTC", "Pakistan (UTC+5)": "Asia/Karachi",
                 "London": "Europe/London", "New York": "America/New_York"}

def load_m1(path="data/xauusd_m1_server.parquet") -> pd.DataFrame:
    """Load the raw export, drop the unusable 2014-2016 stray bars, index by time."""
    df = pd.read_parquet(path)
    df = df[df["time"] >= DATA_START].drop_duplicates("time").sort_values("time")
    return df.set_index("time")

def resample(m1: pd.DataFrame, tf: str) -> pd.DataFrame:
    """Build a higher timeframe from M1. Empty periods (market closed) are dropped, never invented.
    Candles are stamped with their OPEN time, aligned to the server clock (D1 = server day)."""
    if tf == "M1":
        return m1.copy()
    agg = {"open": "first", "high": "max", "low": "min", "close": "last",
           "volume": "sum", "spread": "last"}
    out = m1.resample(TIMEFRAMES[tf], label="left", closed="left").agg(agg)
    return out.dropna(subset=["open"])

def to_display(index: pd.DatetimeIndex, zone_label: str) -> pd.DatetimeIndex:
    """Convert server-time (UTC) timestamps to a display zone for labels only."""
    return index.tz_localize("UTC").tz_convert(DISPLAY_ZONES[zone_label])

def from_display(ts: pd.Timestamp, zone_label: str) -> pd.Timestamp:
    """Convert a time the user typed in a display zone back to server time (naive UTC)."""
    t = ts.tz_localize(DISPLAY_ZONES[zone_label]) if ts.tzinfo is None else ts
    return t.tz_convert("UTC").tz_localize(None)
