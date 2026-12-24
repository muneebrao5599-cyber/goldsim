"""Make a year of MADE-UP gold prices, so GoldSim can be tried without MetaTrader.   python scripts/make_sample_data.py

The prices are a random walk. They are not market data and say nothing about real gold.
For real history from your own MT5 demo account, use scripts/export_m1.py and scripts/build_data.py instead.
"""
import sys; sys.path.insert(0, ".")
from pathlib import Path
import numpy as np
import pandas as pd
from goldsim.timeframes import TIMEFRAMES, resample

YEAR, START_PRICE = 2026, 3000.0
DATA = Path("data")


def make(seed=7):
    t = pd.date_range(f"{YEAR}-01-02", f"{YEAR}-12-18 21:59", freq="min")
    day, hour = t.day_of_week, t.hour
    # Open Sunday 23:00 to Friday 22:00 UTC, with a break from 22:00 to 23:00 every day
    t = t[(hour != 22) & (day != 5) & ~((day == 6) & (hour < 23)) & ~((day == 4) & (hour >= 22))]
    rng = np.random.default_rng(seed)
    clock = t.hour.to_numpy() + t.minute.to_numpy() / 60
    busy = 0.6 + 0.9 * np.exp(-((clock - 14.5) / 4.0) ** 2)      # busiest around the New York open
    close = START_PRICE * np.exp(np.cumsum(rng.normal(0, 0.00012, len(t)) * busy))
    open_ = np.concatenate([[START_PRICE], close[:-1]])
    wick = np.abs(rng.normal(0, 0.00009, (2, len(t)))) * busy * close
    df = pd.DataFrame({"open": open_, "high": np.maximum(open_, close) + wick[0], "low": np.minimum(open_, close) - wick[1], "close": close},
                      index=t.rename("time")).round(3)
    df["volume"] = (rng.gamma(4, 25, len(t)) * busy).astype("uint64") + 1
    df["spread"] = np.full(len(t), 200, dtype="int32")
    return df


if __name__ == "__main__":
    if (DATA / "xauusd_m1.parquet").exists() and "--replace" not in sys.argv:
        sys.exit("Price data already exists in data/. Add --replace to overwrite it with made-up prices.")
    DATA.mkdir(exist_ok=True)
    m1 = make()
    m1.reset_index().to_parquet(DATA / "xauusd_m1_server.parquet", index=False)
    for tf in TIMEFRAMES:
        resample(m1, tf).to_parquet(DATA / f"xauusd_{tf.lower()}.parquet")
    (DATA / "SAMPLE_PRICES.txt").write_text("The prices in this folder are made up by scripts/make_sample_data.py.\n", encoding="utf-8")
    print(f"Made {len(m1):,} minutes of made-up prices, {m1.index[0]} to {m1.index[-1]}.")
