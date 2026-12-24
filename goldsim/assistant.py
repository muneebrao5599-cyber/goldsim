"""'Ask Claude' for the chart: builds a snapshot of what the simulator shows right now and sends your question with it to Claude.

Two ways to reach Claude (nothing else, nothing paid unless YOU switch it on):
  1. the Claude command-line program (`claude`), signed in with your own Claude account  -> no API key.
  2. an Anthropic API key in the environment variable ANTHROPIC_API_KEY                   -> billed per use by Anthropic.
The snapshot is built on the server from the replay engine, so it can never contain prices later than the simulated time.
"""
import glob, hashlib, json, os, shutil, subprocess, tempfile, time, urllib.request, urllib.error
from datetime import datetime, timezone
from pathlib import Path

PIP = 0.1            # 1 pip = 0.10 USD move in XAUUSD (1 lot = 100 oz, so 1 pip = 10 USD per lot)
TIMEOUT = 170

SYSTEM = """You are the trading assistant built into GoldSim, an offline practice simulator for XAUUSD (gold) that replays PAST market data with a simulated clock. The user is practising on a demo account.

Rules:
- Use ONLY the snapshot below. Treat the simulated time in the snapshot as "now". Do not use anything you know about what happened after that time, and never mention real-world outcomes after it.
- Be concrete: give actual price levels, distances in pips (1 pip = 0.10 USD) and the money at risk. For stop losses use the ATR and nearby swing highs/lows from the candles, and say WHY the level makes sense (e.g. beyond the last swing low + a buffer). Respect the spread and any news windows in the snapshot.
- Position size: lots = risk in USD / (stop distance in USD * 100). 1 lot = 100 oz. Use the account equity from the snapshot.
- Trading for the user: see "Operating the practice account" below. Without an actions block you change nothing, so never claim you did something you did not put in an actions block.
- Be short and practical (about 120-250 words unless asked for more). Use the user's language (English, Hindi or Hinglish - match them). No long disclaimers; one short line that this is practice analysis, not financial advice, is enough, and only when you give a trade idea.

Fundamental analysis:
- Give it for the SIMULATED date and the chart timeframe's horizon (see FUNDAMENTALS in the snapshot): a scalper on M5 needs today's data and the next releases; a D1 trader needs the rate path, inflation/jobs trend and the bigger gold trend.
- Build it from the snapshot: latest US data and its trend (value vs previous releases), recent releases and how gold reacted, the Fed rate path, upcoming events in the horizon, gold's 1-week/1-month/3-month/1-year moves. Explain what each means for the US dollar, real yields and so for gold.
- You may add background you know (central-bank gold buying, geopolitics, dollar trend, inflation regime) ONLY if it was public before the simulated time; say "as of <simulated date>". Never mention, hint at or use anything that happened after the simulated time (no "later in the year...", no outcomes of upcoming events). If the simulated date is after what you know, say so and use only the snapshot data.
- Layout: Big picture for this horizon -> Recent data and what it means -> Upcoming risk events (times) -> Fundamental bias for this timeframe and what would change it. Up to about 350 words.

Learning from the user's own trades (YOUR TRADING HABITS in the snapshot):
- Check every trade idea against their patterns: if their losses come from no stop loss, moving the stop further away, trading near news, oversized risk, certain hours, re-entering after a loss, or one direction, say so in one line and adjust the idea (e.g. smaller size, wait until after the news, keep the SL fixed).
- Also point out what works for them (their winning patterns) and suggest repeating it. Use their journal notes. With fewer than about 10 trades, say the sample is small.

Decision memory (DECISION MEMORY in the snapshot): every past decision with its market situation, result and a LESSON written after it closed.
- Before suggesting a trade, compare the situation now (MARKET NOW and "If you BUY/SELL now") with the remembered decisions: say in one line whether similar decisions made or lost money for this trader, and quote the most relevant LESSON.
- Prefer setups that made money for them; if the idea matches a losing pattern, say so and change it (wait, other direction, smaller size, wider/tighter stop) or advise skipping.
- Be honest about your own record: if "Ideas from Claude's suggestions" lost money, say so and be more careful.

Timing - the market keeps moving while you write:
- The user reads your answer 20-45 seconds after the snapshot was taken, and in live mode the price moves meanwhile. Never give a single exact entry price as if it were still valid. Give an entry ZONE or condition ("buy on a pullback into 3778-3781", "only if M5 closes above 3790") and say what invalidates the idea.
- Measure stops and targets from the ENTRY as distances in USD/pips (e.g. "SL 6 USD = 60 pips below entry, TP 12 USD above") besides the price levels, so the plan stays correct if the price has moved a little. Start with the conclusion in the first sentence (direction / bias) because the text is shown while you write.
- For a market order the user asks for NOW, use "sl_usd" / "tp_usd" (distance from the fill price) in the actions block instead of absolute "sl" / "tp".

Operating the practice account (CLAUDE TRADING line in the snapshot):
- This is a simulated practice account; nothing goes to a real broker. When CLAUDE TRADING is "auto" or "confirm" you can open, close and change trades - but ONLY when the user's LATEST message clearly tells you to (e.g. "buy 0.02 now", "sell with SL 3790", "close my trade", "close half", "move SL to breakeven", "close all", "cancel the limit order").
- Never trade on your own initiative, never because of a lesson or your own analysis, never for a general question ("what do you think?", "suggest SL and TP" = suggestions only). If something needed is unclear (which trade, which direction), ask instead of acting. If the user gives no size, use the order panel volume (or 0.01) and say so. Respect "max lots".
- Then end your answer with ONE fenced block (and no suggest block) listing what to do, using absolute prices:
```actions
[{"do":"open","side":"buy","lots":0.01,"sl_usd":6.0,"tp_usd":12.0}]
```
  Other actions: {"do":"pending","type":"limit|stop","side":"buy|sell","price":3760,"lots":0.01,"sl":..,"tp":..}; {"do":"close","trade_id":100012} (add "lots":0.01 to close part); {"do":"close_all"}; {"do":"modify","trade_id":100012,"sl":3781.2} (only the levels you change; "tp":null removes the TP; breakeven = the open price); {"do":"modify_pending","order_id":100013,"price":3755}; {"do":"cancel","order_id":100013}. Trade and order ids are in OPEN TRADES / PENDING ORDERS.
- Write "I will ..." (the app carries it out after your answer and shows the result; in "confirm" mode the user presses "Do it" first). Mention the money at risk in one line.
- If CLAUDE TRADING is "off", do not output an actions block: give the levels (and a suggest block) and tell the user they can switch trading on with the 🤖 button.

- If you suggest concrete trade levels, end your answer with ONE fenced block exactly like this so the app can show buttons (omit fields you don't suggest; use trade_id only to adjust an existing open trade):
```suggest
{"side":"buy","entry":3640.5,"sl":3631.0,"tp":3662.0,"lots":0.05,"trade_id":null,"note":"short label"}
```
"""


# ------------------------------------------------------------------ how to reach Claude
def find_cli():
    for v in (os.environ.get("GOLDSIM_CLAUDE"),):
        if v and Path(v).exists(): return v
    w = shutil.which("claude")
    if w: return w
    home = Path.home()
    for p in (home / ".claude/local/claude.exe", home / ".local/bin/claude.exe", home / ".local/bin/claude", home / "AppData/Roaming/npm/claude.cmd"):
        if p.exists(): return str(p)
    la = os.environ.get("LOCALAPPDATA", "")
    hits = sorted(glob.glob(os.path.join(la, "Claude-Data", "*", "claude-code", "*", "*", "claude.exe")) + glob.glob(os.path.join(la, "AnthropicClaude", "**", "claude.exe"), recursive=True))
    return hits[-1] if hits else None


def cli_env():
    """Environment for the claude program: without the CLAUDE*/ANTHROPIC* settings a parent Claude session may have
    passed on (they make the program ignore your own sign-in). CLAUDE_CONFIG_DIR is kept on purpose."""
    return {k: v for k, v in os.environ.items()
            if k == "CLAUDE_CONFIG_DIR" or not k.upper().startswith(("CLAUDE", "ANTHROPIC"))}


_st = {"t": 0, "v": None}
def status(force=False):
    """{ready, backend, detail, fix}"""
    if not force and time.time() - _st["t"] < 20 and _st["v"]: return _st["v"]
    if os.environ.get("ANTHROPIC_API_KEY"):
        v = {"ready": True, "backend": "api", "detail": "Using your Anthropic API key (billed by Anthropic per question)."}
    else:
        cli = find_cli(); v = {"ready": False, "backend": None, "detail": "", "fix": ""}
        if not cli:
            v["detail"] = "The Claude program was not found on this computer."
            v["fix"] = "Install Claude Code (https://claude.com/claude-code), then run:  claude auth login"
        else:
            try:
                r = subprocess.run([cli, "auth", "status"], capture_output=True, text=True, timeout=40, cwd=tempfile.gettempdir(), env=cli_env())
                info = json.loads(r.stdout or "{}")
            except Exception:
                info = {}
            if info.get("loggedIn"):
                v = {"ready": True, "backend": "cli", "detail": "Using your signed-in Claude account (no API key)."}
            else:
                v["detail"] = "Claude is installed but you are not signed in."
                v["fix"] = f'Open PowerShell and run:  & "{cli}" auth login   (a browser page opens; sign in with your Claude account). Then press "Check again".'
    _st["t"], _st["v"] = time.time(), v
    return v


# ------------------------------------------------------------------ the snapshot
def _atr(c, n=14):
    if len(c) < 2: return None
    trs = [max(c[i]["high"] - c[i]["low"], abs(c[i]["high"] - c[i - 1]["close"]), abs(c[i]["low"] - c[i - 1]["close"])) for i in range(1, len(c))]
    trs = trs[-n:]
    return sum(trs) / len(trs) if trs else None


def _fmt_t(t, tf):
    d = datetime.fromtimestamp(t, timezone.utc)
    return d.strftime("%m-%d %H:%M") if tf != "D1" else d.strftime("%Y-%m-%d")


def snapshot(engine, broker, calendar, ui=None, drawings=None, notes=None, memory=None, trading=None):
    ui = ui or {}; out = []
    now, bid, ask = engine.quote(); now = int(now); acc = broker.account(bid, ask)
    out.append(f"SIMULATED TIME NOW: {datetime.fromtimestamp(now, timezone.utc):%Y-%m-%d %H:%M:%S} UTC (Exness server time is UTC). Market {'open' if getattr(engine, 'market_open', True) else 'closed/quiet'}. Mode: {'live' if getattr(engine, 'live', False) else 'replay'}.")
    out.append(f"INSTRUMENT: XAUUSD gold. Bid {bid}  Ask {ask}  Spread {round((ask - bid), 3)} USD ({round((ask - bid) / PIP, 1)} pips). 1 lot = 100 oz; 1 pip = 0.10 USD = 10 USD per lot.")
    if trading: out.append(f"CLAUDE TRADING: {trading['mode']} (max lots per order {trading['max_lots']}). auto = your actions are carried out at once, confirm = the user presses Do it, off = suggestions only.")
    out.append(f"ACCOUNT: balance {acc['balance']}  equity {acc['equity']}  floating P/L {acc['floating']}  margin {acc['margin']}  free margin {acc['free_margin']}  leverage 1:{acc['leverage_now']}.")
    snap = broker.snapshot()
    if snap["positions"]:
        out.append("OPEN TRADES:")
        for p in snap["positions"]:
            out.append(f"  #{p['id']} {p['side'].upper()} {p['lots']} lots opened {_fmt_t(p['open_time'], 'M1')} @ {p['open_price']}  SL {p['sl']}  TP {p['tp']}  floating P/L {p['profit']} USD")
    else: out.append("OPEN TRADES: none")
    if snap["pendings"]:
        out.append("PENDING ORDERS: " + "; ".join(f"#{o['id']} {o['type']} {o['lots']} @ {o['price']} SL {o.get('sl')} TP {o.get('tp')}" for o in snap["pendings"]))
    rec = [c for c in broker.closed if c.get("sess") == broker.session][-5:]
    if rec:
        out.append("LAST CLOSED TRADES THIS SESSION: " + "; ".join(f"#{c['ticket']} {c['side']} {c['lots']} net {c['net']} ({c['reason']})" for c in rec))
    # candles
    for tf, n in (("M1", 30), ("M5", 48), ("M15", 48), ("H1", 48), ("H4", 30), ("D1", 20)):
        try: c = engine.candles(tf, n + 15)
        except Exception: continue
        if not c: continue
        a = _atr(c); body = c[-n:]
        hi, lo = max(x["high"] for x in body), min(x["low"] for x in body)
        out.append(f"\n{tf} candles (oldest first, time UTC, O H L C; the last one may still be forming). ATR14={round(a, 2) if a else '-'} USD ({round(a / PIP) if a else '-'} pips); range of these {len(body)} candles: low {lo} high {hi}")
        out.append("\n".join(f"{_fmt_t(x['time'], tf)} {x['open']:.2f} {x['high']:.2f} {x['low']:.2f} {x['close']:.2f}" for x in body))
    # news
    try:
        up = calendar.upcoming(now, 2, 12)
        out.append("\nUPCOMING NEWS (next 48h, UTC): " + ("; ".join(f"{e['time_utc']} {e['event']} [{e['impact']}]" for e in up) if up else "none in the calendar") +
                   ". Around high-impact news spreads widen, leverage is capped at 1:100 (15 min before to 10 min after) and slippage is larger.")
    except Exception: pass
    out.append(fundamentals(engine, calendar, now, ui.get("tf")))
    out.append(habits(broker.closed, now, notes, calendar))
    if memory is not None:
        from .memory import context
        cb, cs = context(engine, calendar, "buy"), context(engine, calendar, "sell")
        out.append(memory.summary(now, cb, cs))
        out.append(f"MARKET NOW (same measures as the memory): {cb.get('session')} session, trend M15 {cb.get('trend_M15')}, H1 {cb.get('trend_H1')}, H4 {cb.get('trend_H4')}"
                   + (", within 30 min of high-impact news" if cb.get("near_news") else "") + (f", price at {cb.get('day_pos_pct')}% of the day's range" if cb.get("day_pos_pct") is not None else "") + ".")
    # what the user is looking at
    if ui:
        o = ui.get("order") or {}
        out.append(f"\nCHART VIEW: timeframe {ui.get('tf')}, indicators {[i.get('type') for i in ui.get('inds', [])] or 'none'}, display timezone {ui.get('zone')}.")
        out.append(f"ORDER PANEL: form {o.get('form')}, volume {o.get('vol')}, SL box '{o.get('sl')}' ({o.get('slUnit')}), TP box '{o.get('tp')}' ({o.get('tpUnit')}), side being prepared: {ui.get('pending_side') or 'none'}.")
    if drawings:
        out.append("USER'S DRAWINGS ON THE CHART (type: points as time UTC @ price):")
        for d in drawings[:40]:
            pts = " ".join(f"{datetime.fromtimestamp(p['t'], timezone.utc):%m-%d %H:%M}@{round(p['p'], 2)}" for p in (d.get("pts") or [])[:6] if isinstance(p, dict) and "t" in p and "p" in p)
            out.append(f"  {d.get('type')}: {pts}" + (f" text='{d.get('text')}'" if d.get("text") else ""))
    return "\n".join(out)


# ------------------------------------------------------------------ fundamentals for the simulated date + timeframe
# timeframe -> (look back at releases N days, look ahead N days, what kind of trading this timeframe means)
HORIZON = {"M1": (7, 1, "scalping: the next minutes to a few hours"), "M5": (10, 1, "scalping/intraday: the next hours"),
           "M15": (14, 2, "intraday: today's and tomorrow's sessions"), "M30": (21, 2, "intraday: the next 1-2 days"),
           "H1": (30, 4, "short swing: the next 1-4 days"), "H4": (60, 7, "swing: the next 1-2 weeks"),
           "D1": (120, 14, "position: the next weeks to months")}


def _d(t): return datetime.fromtimestamp(int(t), timezone.utc)


def fundamentals(engine, calendar, now, tf):
    """Macro picture AS OF the simulated time: latest US data, recent releases + gold's reaction, Fed rate path, upcoming
    events and gold's own longer-term moves. Built only from data with time <= now."""
    back, ahead, label = HORIZON.get(tf or "M15", HORIZON["M15"])
    out = [f"\nFUNDAMENTALS AS OF {_d(now):%Y-%m-%d %H:%M} UTC for the chart timeframe {tf or 'M15'} -> horizon: {label}."]
    try:
        d1 = engine.candles("D1", 300)
        if len(d1) > 5:
            last = d1[-1]["close"]
            ch = lambda n: (f"{last - d1[-1 - n]['close']:+.1f} USD ({(last / d1[-1 - n]['close'] - 1) * 100:+.1f}%)" if len(d1) > n else "-")
            yr = d1[-252:]
            out.append(f"GOLD PRICE CONTEXT: last {last:.2f}; change 1 week {ch(5)}, 1 month {ch(21)}, 3 months {ch(63)}, 1 year {ch(251)}; "
                       f"1-year high {max(x['high'] for x in yr):.2f}, low {min(x['low'] for x in yr):.2f}.")
    except Exception: pass
    df = calendar.df[calendar.df["t"] <= now]
    if len(df):
        out.append("LATEST US DATA (newest first, value <- previous releases; FRED first-published values, no forecasts available):")
        for ev, g in df.groupby("event", sort=False):
            g = g.tail(4)[::-1]
            vals = " <- ".join(f"{r.actual or '?'} ({_d(r.t):%Y-%m-%d})" for r in g.itertuples())
            out.append(f"  {ev}: {vals}")
        fomc = df[df["event"].str.startswith("FOMC")].tail(6)
        if len(fomc):
            out.append("FED RATE PATH (upper bound after each meeting): " + " -> ".join(f"{r.actual or '?'} ({_d(r.t):%Y-%m-%d})" for r in fomc.itertuples()))
    try:      # each release in the look-back window + what gold did in that hour (only hours that have fully ended)
        rel = [r for r in calendar.released(now, 400, since=now - back * 86400)]
        h1 = {c["time"]: c for c in engine.candles("H1", back * 24 + 48)}
        lines = []
        for r in rel[-30:]:
            b = h1.get(int(r["t"]) // 3600 * 3600)
            react = f"gold that hour {b['close'] - b['open']:+.1f} USD (range {b['high'] - b['low']:.1f})" if b and b["time"] + 3600 <= now else "reaction not finished yet"
            lines.append(f"  {r['time_utc'][:16]} {r['event']} [{r['impact']}] actual {r.get('actual') or '?'} vs previous {r.get('previous') or '?'}; {react}")
        out.append(f"RELEASES IN THE LAST {back} DAYS (UTC):" + ("\n" + "\n".join(lines) if lines else " none"))
    except Exception: pass
    try:
        up = calendar.upcoming(now, ahead, 25)
        out.append(f"UPCOMING IN THE NEXT {ahead} DAYS (values unknown until release): " + ("; ".join(f"{e['time_utc'][:16]} {e['event']} [{e['impact']}]" for e in up) if up else "none in the calendar"))
    except Exception: pass
    out.append("Calendar limits: US data only (NFP, unemployment, CPI, PPI, retail sales, PCE, GDP, jobless claims, FOMC); no speeches, ISM, JOLTS or non-US events.")
    return "\n".join(out)


# ------------------------------------------------------------------ what the user's own trades teach
def habits(closed, now, notes=None, calendar=None):
    """Patterns in the user's closed trades (wins AND mistakes). Aggregates use every trade but contain no prices or dates;
    individual trades (prices, dates, notes) are listed only if they closed at or before the simulated time `now`."""
    notes = notes or {}
    if not closed: return "\nYOUR TRADING HISTORY: no closed trades yet, so there is nothing to learn from yet."
    past = [c for c in closed if c["close_time"] <= now]
    n = len(closed); win = [c for c in closed if c["net"] > 0]; loss = [c for c in closed if c["net"] <= 0]
    avg = lambda xs: sum(xs) / len(xs) if xs else 0
    gw, gl = sum(c["net"] for c in win), -sum(c["net"] for c in loss)
    pct = lambda a, b: f"{a / b * 100:.0f}%" if b else "-"
    hold = lambda xs: f"{avg([(c['close_time'] - c['open_time']) / 60 for c in xs]):.0f} min" if xs else "-"
    rs = [c["r"] for c in closed if c.get("r") is not None]
    out = [f"\nYOUR TRADING HABITS (all {n} closed trades; small samples are unreliable):",
           f"  Results: win rate {pct(len(win), n)}, avg win {avg([c['net'] for c in win]):+.2f}, avg loss {-avg([-c['net'] for c in loss]):+.2f} USD, "
           f"profit factor {gw / gl:.2f}" if gl else f"  Results: win rate {pct(len(win), n)}, avg win {avg([c['net'] for c in win]):+.2f} USD, no losing trades yet"]
    out[-1] += f", total {sum(c['net'] for c in closed):+.2f} USD" + (f", avg R {avg(rs):+.2f}" if rs else "")
    reasons = {}
    for c in closed: reasons[c["reason"]] = reasons.get(c["reason"], 0) + 1
    out.append(f"  How trades ended: " + ", ".join(f"{k} {v}" for k, v in sorted(reasons.items(), key=lambda x: -x[1])))
    out.append(f"  Stop loss set at entry: {pct(sum(1 for c in closed if c.get('sl0')), n)}; take profit set: {pct(sum(1 for c in closed if c.get('tp0')), n)}. "
               f"Holding time: winners {hold(win)}, losers {hold(loss)}.")
    for side in ("buy", "sell"):
        s = [c for c in closed if c["side"] == side]
        if s: out.append(f"  {side.upper()} trades: {len(s)}, win rate {pct(sum(1 for c in s if c['net'] > 0), len(s))}, net {sum(c['net'] for c in s):+.2f} USD")
    risk = [c["risk"] / max(1e-9, c["balance_after"] - c["net"]) * 100 for c in closed if c.get("risk")]
    if risk: out.append(f"  Risk per trade (to the first SL): avg {avg(risk):.1f}% of balance, max {max(risk):.1f}%; trades risking over 2%: {sum(1 for r in risk if r > 2)}")
    wid = [c for c in closed if c.get("sl0") and c.get("sl") and ((c["side"] == "buy" and c["sl"] < c["sl0"] - 1e-9) or (c["side"] == "sell" and c["sl"] > c["sl0"] + 1e-9))]
    if wid: out.append(f"  MISTAKE PATTERN: stop loss moved further away after entry in {len(wid)} trade(s), net {sum(c['net'] for c in wid):+.2f} USD")
    seq = sorted(closed, key=lambda c: c["open_time"])
    rev = [b for a, b in zip(seq, seq[1:]) if a["net"] < 0 and 0 <= b["open_time"] - a["close_time"] <= 900]
    if rev: out.append(f"  Re-entry within 15 min after a loss (possible revenge trading): {len(rev)} time(s), net {sum(c['net'] for c in rev):+.2f} USD")
    hours = {}
    for c in closed: hours.setdefault(_d(c["open_time"]).hour, []).append(c["net"])
    h2 = {h: v for h, v in hours.items() if len(v) >= 2}
    if h2:
        best, worst = max(h2, key=lambda h: sum(h2[h])), min(h2, key=lambda h: sum(h2[h]))
        out.append(f"  By entry hour (UTC, 2+ trades): best {best:02d}:00 ({sum(h2[best]):+.2f} USD), worst {worst:02d}:00 ({sum(h2[worst]):+.2f} USD)")
    if calendar is not None:
        try:
            import numpy as np
            ht = np.sort(calendar.df.loc[calendar.df["impact"] == "high", "t"].to_numpy(dtype="int64"))
            def near(t):
                i = int(np.searchsorted(ht, t)); return any(0 <= j < len(ht) and abs(ht[j] - t) <= 1800 for j in (i - 1, i))
            nn = [c for c in closed if near(c["open_time"])]
            if nn: out.append(f"  Opened within 30 min of high-impact news: {len(nn)} trade(s), win rate {pct(sum(1 for c in nn if c['net'] > 0), len(nn))}, net {sum(c['net'] for c in nn):+.2f} USD")
        except Exception: pass
    def row(c):
        nt = notes.get(str(c["ticket"]), "").strip().replace("\n", " ")
        return (f"  #{c['ticket']} {_d(c['open_time']):%Y-%m-%d %H:%M} {c['side']} {c['lots']} @ {c['open_price']} -> {c['close_price']} ({c['reason']}), "
                f"first SL {c.get('sl0')} TP {c.get('tp0')}, net {c['net']:+.2f}" + (f", R {c['r']:+.2f}" if c.get("r") is not None else "") +
                f", held {(c['close_time'] - c['open_time']) / 60:.0f} min" + (f", user's note: \"{nt[:200]}\"" if nt else ""))
    if past:
        out.append("  Biggest losses: " + ("\n" + "\n".join(row(c) for c in sorted(past, key=lambda c: c["net"])[:3] if c["net"] < 0) if any(c["net"] < 0 for c in past) else "none"))
        out.append(f"  Last {min(10, len(past))} trades (oldest first):\n" + "\n".join(row(c) for c in past[-10:]))
    if len(past) < n:
        out.append(f"  ({n - len(past)} trade(s) come from later simulated dates: they count in the totals above, but their prices and dates are hidden.)")
    return "\n".join(out)


# ------------------------------------------------------------------ asking
def _prompt(question, history, snap):
    conv = ""
    for h in (history or [])[-8:]:
        conv += ("User: " if h.get("role") == "user" else "Assistant: ") + str(h.get("text", ""))[:2500] + "\n"
    return f"=== PLATFORM SNAPSHOT (taken just now) ===\n{snap}\n\n=== CONVERSATION SO FAR ===\n{conv or '(none)'}\n=== USER QUESTION ===\n{question}\n"


def call(system, prompt, max_tokens=1500):
    """One request to Claude (CLI signed in with your account, or the API key if set). Returns the text."""
    st = status()
    if not st["ready"]:
        raise RuntimeError(st["detail"] + " " + st.get("fix", ""))
    if st["backend"] == "api":
        body = json.dumps({"model": os.environ.get("GOLDSIM_MODEL", "claude-sonnet-5-5"), "max_tokens": max_tokens, "system": system,
                           "messages": [{"role": "user", "content": prompt}]}).encode()
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", body, {"content-type": "application/json", "x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"})
        try:
            r = json.loads(urllib.request.urlopen(req, timeout=TIMEOUT).read())
        except urllib.error.HTTPError as e:
            raise RuntimeError("Anthropic API error: " + e.read().decode()[:300])
        return "".join(b.get("text", "") for b in r.get("content", []))
    # the system text goes in a file (multi-line text breaks on .cmd wrappers); one file per text, so a lesson and a question can run together
    sp = Path(tempfile.gettempdir()) / f"goldsim_claude_system_{hashlib.md5(system.encode()).hexdigest()[:8]}.txt"; sp.write_text(system, encoding="utf8")
    cmd = [find_cli(), "-p", "--tools", "", "--no-session-persistence", "--output-format", "text", "--system-prompt-file", str(sp), "--disable-slash-commands"]
    if os.environ.get("GOLDSIM_MODEL"): cmd += ["--model", os.environ["GOLDSIM_MODEL"]]
    r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf8", timeout=TIMEOUT, cwd=tempfile.gettempdir(), env=cli_env())
    if r.returncode != 0 or not r.stdout.strip():
        _st["t"] = 0
        raise RuntimeError((r.stdout + r.stderr).strip()[:400] or "Claude returned nothing")
    return r.stdout.strip()


def call_stream(system, prompt, max_tokens=1500):
    """Like call(), but yields the answer in small pieces while Claude writes it (the first words come after ~1-2 s)."""
    st = status()
    if not st["ready"]:
        raise RuntimeError(st["detail"] + " " + st.get("fix", ""))
    deadline = time.time() + TIMEOUT
    if st["backend"] == "api":
        body = json.dumps({"model": os.environ.get("GOLDSIM_MODEL", "claude-sonnet-5-5"), "max_tokens": max_tokens, "system": system, "stream": True,
                           "messages": [{"role": "user", "content": prompt}]}).encode()
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", body, {"content-type": "application/json", "x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"})
        try: resp = urllib.request.urlopen(req, timeout=TIMEOUT)
        except urllib.error.HTTPError as e: raise RuntimeError("Anthropic API error: " + e.read().decode()[:300])
        for raw in resp:
            if time.time() > deadline: raise RuntimeError("Claude took too long")
            line = raw.decode("utf8", "replace").strip()
            if not line.startswith("data:"): continue
            try: e = json.loads(line[5:])
            except Exception: continue
            if e.get("type") == "content_block_delta" and e.get("delta", {}).get("type") == "text_delta": yield e["delta"]["text"]
        return
    sp = Path(tempfile.gettempdir()) / f"goldsim_claude_system_{hashlib.md5(system.encode()).hexdigest()[:8]}.txt"; sp.write_text(system, encoding="utf8")
    cmd = [find_cli(), "-p", "--tools", "", "--no-session-persistence", "--output-format", "stream-json", "--include-partial-messages", "--verbose",
           "--system-prompt-file", str(sp), "--disable-slash-commands"]
    if os.environ.get("GOLDSIM_MODEL"): cmd += ["--model", os.environ["GOLDSIM_MODEL"]]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf8", cwd=tempfile.gettempdir(), env=cli_env())
    try:
        p.stdin.write(prompt); p.stdin.close()
        got, final = False, None
        for line in p.stdout:
            if time.time() > deadline: raise RuntimeError("Claude took too long")
            try: e = json.loads(line)
            except Exception: continue
            if e.get("type") == "stream_event":
                d = e.get("event", {}).get("delta", {})
                if d.get("type") == "text_delta" and d.get("text"): got = True; yield d["text"]
            elif e.get("type") == "result":
                final = e
        p.wait(timeout=10)
        if final and final.get("is_error"): _st["t"] = 0; raise RuntimeError(str(final.get("result") or "Claude returned an error")[:400])
        if not got:
            _st["t"] = 0; raise RuntimeError(str((final or {}).get("result") or "Claude returned nothing")[:400])
    finally:
        if p.poll() is None: p.kill()


def ask(question, history, snap):
    return call(SYSTEM, _prompt(question, history, snap))
