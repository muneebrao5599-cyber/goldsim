# GoldSim: gold trading practice simulator

Practise trading gold (XAU/USD) on past days, minute by minute, without risking real money. It runs on your own computer, in your browser.

![Practising on a replayed day](screenshots/goldsim-trade.png)

## Who it helps

- **Beginners** can learn what lots, margin, spread, stop loss and take profit do before using real money.
- **People who practise** can replay the same day again, test an idea, and see the result in numbers.
- **Anyone who repeats mistakes** can look back through a journal of every trade.

## What it does

- **Replay:** pick a date and time and trade it at 1x to 60x speed. The chart never shows a price from after the replay clock.
- **Orders:** market and pending orders, stop loss, take profit and partial close, by button or by dragging lines on the chart.
- **Costs:** spread, commission, swap, slippage, margin and stop-out, for several account types.
- **News:** US releases such as jobs, inflation and Fed decisions, with the result hidden until its release time.
- **Journal and statistics:** win rate, profit factor, drawdown, results by hour and weekday, and a chart picture for each trade.
- **Chart tools:** indicators, trend lines, Fibonacci tools, patterns and more.
- **Several sessions at once,** each with its own account, clock and history.
- **Ask Claude (optional):** ask about the chart in a chat panel. It needs your own Claude account. If you tell it to, it can place orders on the practice account.

![Statistics from the practice trades](screenshots/goldsim-stats.png)

## Try it

You need Python 3.12. In this folder, on Windows:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts\make_sample_data.py
.\run.bat
```

Then open http://localhost:8000, pick a date in 2026 and press **Start replay**.

The third command makes a year of **made-up prices**, so you can try everything straight away. The screenshots use them too.

### Real price history

Price history is not included, because it belongs to the broker. To use real prices, install MetaTrader 5, sign in to an Exness **demo** account, and run:

```powershell
.\.venv\Scripts\python.exe scripts\export_m1.py
.\.venv\Scripts\python.exe scripts\build_data.py
```

GoldSim only reads prices from MetaTrader. It never sends orders to it.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

The tests check profit, margin and swap against figures worked out by hand. They also replace all future prices and check that nothing on screen changes, so the replay cannot give away what happens next. They need the sample or real prices. One test uses MetaTrader if it is installed, and is skipped if not.

## How it is built

| Part | Contents |
| --- | --- |
| `goldsim/` | The engine and web API: Python, FastAPI, pandas |
| `web/` | The trading screen: JavaScript, HTML and CSS |
| `config/` | Account types, spread, news and slippage settings |
| `scripts/` | Price and news data tools |
| `tests/` | Automatic tests |

Developed with AI assistance. Charts are drawn with [Lightweight Charts](https://github.com/tradingview/lightweight-charts) by TradingView (Apache License 2.0). News dates and figures come from FRED and the Federal Reserve.

## Limits

- Movement inside each minute is generated, so the order of prices within a minute can differ from the real market.
- Spread, slippage and news effects are estimates, not a broker's exact figures.
- The news calendar covers US events only and has no forecasts.
- It is a practice tool, not financial advice. Doing well here does not mean you will do well with real money. It is not connected with Exness, MetaQuotes or TradingView.
