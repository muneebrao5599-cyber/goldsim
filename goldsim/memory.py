"""Decision memory: what you decided, in which market situation, how it ended, and the lesson Claude wrote about it.

data/account/decisions.json keeps one record per trade:
  - at entry: side, size, entry, first SL/TP, where the idea came from (your own / a Claude suggestion), your reason,
    the chart timeframe, and the market context at that moment (trend on M15/H1/H4, session, minutes to/from
    high-impact news, ATR, place in the day's range, planned reward:risk). Only data up to that moment is used.
  - at exit: net result, R, how it ended, holding time.
  - afterwards: a 1-2 sentence lesson written by Claude (automatic, can be switched off).
The file is kept when you press Reset account: the lessons stay useful.
A trade is identified by open time + side + entry price, because ticket numbers restart after a reset and a partial
close gives the rest of a trade a new ticket (but the same open time and entry price).
"""
import json, threading, time
from datetime import datetime, timezone
from pathlib import Path


def uid(t):                      # t: an open position or a closed-trade row
    return f"{int(t['open_time'])}-{t['side']}-{round(float(t['open_price']), 3)}"


def _d(t): return datetime.fromtimestamp(int(t), timezone.utc)


def session_of(t):
    h = _d(t).hour
    return "Asia" if h < 7 else "London" if h < 12 else "London+New York" if h < 16 else "New York" if h < 21 else "late/rollover"


def _trend(c):
    if len(c) < 21: return "unknown"
    cl = [x["close"] for x in c]; sma = sum(cl[-20:]) / 20; slope = cl[-1] - cl[-6]
    return "up" if cl[-1] > sma and slope > 0 else "down" if cl[-1] < sma and slope < 0 else "sideways"


def context(engine, calendar, side, entry=None, sl=None, tp=None):
    """The market situation right now (engine time), as seen when a decision is made. Never looks past engine time."""
    now = int(engine.t); ctx = {"session": session_of(now)}
    for tf in ("M15", "H1", "H4"):
        try: ctx["trend_" + tf] = _trend(engine.candles(tf, 30))
        except Exception: ctx["trend_" + tf] = "unknown"
    h1 = ctx["trend_H1"]
    ctx["vs_h1_trend"] = "sideways" if h1 in ("sideways", "unknown") else ("with" if (h1 == "up") == (side == "buy") else "against")
    try:
        c = engine.candles("H1", 16); trs = [c[i]["high"] - c[i]["low"] for i in range(len(c))][-14:]
        ctx["atr_h1"] = round(sum(trs) / len(trs), 2) if trs else None
        d = engine.candles("D1", 1)[-1]; px = entry or d["close"]
        ctx["day_pos_pct"] = round((px - d["low"]) / (d["high"] - d["low"]) * 100) if d["high"] > d["low"] else None
    except Exception: pass
    try:
        ht = calendar.df.loc[calendar.df["impact"] == "high", "t"]
        nxt, prv = ht[ht > now], ht[ht <= now]
        ctx["min_to_news"] = int((nxt.iloc[0] - now) / 60) if len(nxt) else None
        ctx["min_since_news"] = int((now - prv.iloc[-1]) / 60) if len(prv) else None
        ctx["near_news"] = bool((ctx["min_to_news"] is not None and ctx["min_to_news"] <= 30) or (ctx["min_since_news"] is not None and ctx["min_since_news"] <= 30))
    except Exception: pass
    if entry and sl and tp and abs(entry - sl) > 0: ctx["rr"] = round(abs(tp - entry) / abs(entry - sl), 2)
    return ctx


def describe(ctx):
    if not ctx: return "context unknown (trade from before the memory existed)"
    p = [f"H1 trend {ctx.get('trend_H1')} ({ctx.get('vs_h1_trend')} it)", f"H4 {ctx.get('trend_H4')}", f"M15 {ctx.get('trend_M15')}", ctx.get("session", "") + " session"]
    if ctx.get("near_news"): p.append("within 30 min of high-impact news")
    if ctx.get("day_pos_pct") is not None: p.append(f"at {ctx['day_pos_pct']}% of the day's range")
    if ctx.get("rr") is not None: p.append(f"planned R:R 1:{ctx['rr']}")
    return ", ".join(p)


class Memory:
    def __init__(self, path="data/account/decisions.json"):
        self.path = Path(path); self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock(); self.intents = {}       # ticket -> what the order panel said (source, reason, tf)
        self.data = {"version": 1, "auto_lessons": True, "decisions": {}}
        try: self.data.update(json.loads(self.path.read_text(encoding="utf8")))
        except Exception: pass
        self._busy = False; self._fail_until = 0

    @property
    def decisions(self): return self.data["decisions"]

    def save(self):
        with self.lock:
            tmp = self.path.with_suffix(".tmp"); tmp.write_text(json.dumps(self.data, default=float), encoding="utf8"); tmp.replace(self.path)

    def intent(self, ticket, source="own", why="", tf=None, suggestion=None):
        """Called when you place an order: remember where the idea came from until the trade opens."""
        with self.lock:
            self.intents[int(ticket)] = {"source": source if source in ("own", "claude", "hotkey") else "own", "why": (why or "").strip()[:500],
                                         "tf": tf, "suggestion": (suggestion or "")[:600]}

    # ------------------------------------------------------------------ keep the records in step with the broker
    def scan(self, engine, broker, calendar):
        """Open records for new trades, close records whose trade has ended, drop records of trades a rewind removed."""
        changed = False
        with self.lock:
            open_ids = {}
            for p in broker.positions.values():
                u = uid(p); open_ids[u] = p
                if u not in self.decisions:
                    it = self.intents.pop(int(p["id"]), None) or {"source": "own", "why": "", "tf": None, "suggestion": ""}
                    self.decisions[u] = {"uid": u, "ticket": p["id"], "side": p["side"], "lots": p["lots"], "entry": p["open_price"], "open_time": p["open_time"],
                                         "sl0": p.get("sl0"), "tp0": p.get("tp0"), **it,
                                         "context": context(engine, calendar, p["side"], p["open_price"], p.get("sl0"), p.get("tp0")),
                                         "closed": False}
                    changed = True
            rows = {}
            for c in broker.closed: rows.setdefault(uid(c), []).append(c)
            for u, rs in rows.items():
                r = self.decisions.get(u)
                if r and r.get("closed"): continue
                if u in open_ids: continue                                  # partly closed, the rest still runs
                if r is None:                                               # closed before we saw it open (or before the memory existed)
                    c0 = rs[0]
                    r = self.decisions[u] = {"uid": u, "ticket": c0["ticket"], "side": c0["side"], "lots": sum(x["lots"] for x in rs), "entry": c0["open_price"],
                                             "open_time": c0["open_time"], "sl0": c0.get("sl0"), "tp0": c0.get("tp0"), "source": "own", "why": "", "tf": None,
                                             "suggestion": "", "context": None, "closed": False}
                net = round(sum(x["net"] for x in rs), 2); last = max(rs, key=lambda x: x["close_time"])
                risk = rs[0].get("risk"); risk = risk * r["lots"] / rs[0]["lots"] if risk else None
                r.update({"closed": True, "net": net, "close_time": last["close_time"], "exit": last["close_price"], "reason": last["reason"],
                          "r": round(net / risk, 2) if risk else None, "sl_final": last.get("sl"), "tp_final": last.get("tp"),
                          "risk_pct": round(risk / max(1e-9, last["balance_after"] - net) * 100, 2) if risk else None,
                          "hold_min": round((last["close_time"] - r["open_time"]) / 60), "lesson": r.get("lesson")})
                changed = True
            for u in [u for u, r in self.decisions.items() if not r.get("closed") and u not in open_ids and u not in rows]:
                del self.decisions[u]; changed = True                       # removed by going back in time
        if changed: self.save()
        return changed

    # ------------------------------------------------------------------ lessons written by Claude
    def lesson_prompt(self, r, engine):
        cs = []
        try:
            if r["close_time"] <= engine.t:
                n = min(150, max(12, int((engine.t - r["open_time"]) / 300) + 12))
                cs = [c for c in engine.candles("M5", n) if r["open_time"] - 3600 <= c["time"] <= r["close_time"]]
        except Exception: pass
        bars = "\n".join(f"{_d(c['time']):%m-%d %H:%M} {c['open']:.2f} {c['high']:.2f} {c['low']:.2f} {c['close']:.2f}" for c in cs[-80:])
        return (f"Closed practice trade (XAUUSD, 1 pip = 0.10 USD):\n"
                f"{r['side'].upper()} {r['lots']} lots at {r['entry']} on {_d(r['open_time']):%Y-%m-%d %H:%M} UTC; first SL {r.get('sl0')} TP {r.get('tp0')}; "
                f"final SL {r.get('sl_final')} TP {r.get('tp_final')}.\nIdea from: {r.get('source')}" + (f" (Claude's suggestion: {r['suggestion']})" if r.get("suggestion") else "") +
                (f"\nTrader's reason: {r['why']}" if r.get("why") else "") + (f"\nTrader's journal note: {r['note']}" if r.get("note") else "") +
                f"\nMarket at entry: {describe(r.get('context'))}.\nResult: {r['net']:+.2f} USD" + (f", R {r['r']:+.2f}" if r.get("r") is not None else "") +
                f", ended by {r['reason']} at {r['exit']} after {r['hold_min']} min" + (f", risk {r['risk_pct']}% of balance" if r.get("risk_pct") else "") +
                (f"\nM5 candles from 1 h before entry to the exit (time UTC, O H L C):\n{bars}" if bars else ""))

    def pending_lessons(self, now):
        with self.lock:
            return [r for r in self.decisions.values() if r.get("closed") and not r.get("lesson") and r["close_time"] <= now]

    def write_lessons(self, engine, notes, call):
        """Background: ask Claude for a lesson on each closed trade that has none yet (one at a time). `call(system, prompt)`."""
        if self._busy or not self.data.get("auto_lessons", True) or time.time() < self._fail_until: return
        todo = self.pending_lessons(engine.t)
        if not todo: return
        self._busy = True
        jobs = []                                       # prompts are built now (the caller holds the engine lock), Claude is asked in a thread
        for r in todo[:5]:
            r["note"] = (notes or {}).get(str(r["ticket"]), "")
            jobs.append((r, self.lesson_prompt(r, engine)))
        def run():
            try:
                for r, prompt in jobs:
                    try: txt = call(LESSON_SYSTEM, prompt)
                    except Exception as ex:
                        print("lesson:", ex); self._fail_until = time.time() + 300; break
                    with self.lock: r["lesson"] = " ".join(txt.split())[:400]; r["lesson_at"] = int(time.time())
                    self.save()
            finally: self._busy = False
        threading.Thread(target=run, daemon=True).start()

    # ------------------------------------------------------------------ what goes to Claude with every question
    def summary(self, now, ctx_buy=None, ctx_sell=None):
        with self.lock: done = [r for r in self.decisions.values() if r.get("closed")]
        if not done: return "\nDECISION MEMORY: empty so far. Every trade you close from now on is remembered with its situation, result and a lesson."
        done.sort(key=lambda r: r["close_time"])
        withc = [r for r in done if r.get("context")]
        def stat(rs):
            if not rs: return None
            w = sum(1 for r in rs if r["net"] > 0); return f"{len(rs)} trade(s), win rate {w / len(rs) * 100:.0f}%, net {sum(r['net'] for r in rs):+.2f} USD"
        out = [f"\nDECISION MEMORY ({len(done)} remembered decisions with results; which decisions made money and which lost):"]
        groups = [("With the H1 trend", lambda r: r["context"].get("vs_h1_trend") == "with"), ("Against the H1 trend", lambda r: r["context"].get("vs_h1_trend") == "against"),
                  ("H1 sideways", lambda r: r["context"].get("vs_h1_trend") == "sideways"), ("Within 30 min of high-impact news", lambda r: r["context"].get("near_news")),
                  ("Planned R:R 1.5 or more", lambda r: (r["context"].get("rr") or 0) >= 1.5), ("Planned R:R under 1.5", lambda r: r["context"].get("rr") is not None and r["context"]["rr"] < 1.5),
                  ("No SL at entry", lambda r: not r.get("sl0"))]
        for name, f in groups:
            s = stat([r for r in withc if f(r)]); s and out.append(f"  {name}: {s}")
        for sess in ("Asia", "London", "London+New York", "New York", "late/rollover"):
            s = stat([r for r in withc if r["context"].get("session") == sess]); s and out.append(f"  {sess} session: {s}")
        for src, name in (("claude", "Ideas from Claude's suggestions"), ("own", "Your own ideas"), ("hotkey", "Hotkey trades")):
            s = stat([r for r in done if r.get("source") == src]); s and out.append(f"  {name}: {s}")
        for side, ctx in (("buy", ctx_buy), ("sell", ctx_sell)):
            if not ctx or not withc: continue
            sim = [r for r in withc if r["side"] == side and r["context"].get("vs_h1_trend") == ctx.get("vs_h1_trend") and r["context"].get("session") == ctx.get("session")]
            sim2 = sim or [r for r in withc if r["side"] == side and r["context"].get("vs_h1_trend") == ctx.get("vs_h1_trend")]
            out.append(f"  If you {side.upper()} now ({ctx.get('vs_h1_trend')} the H1 trend, {ctx.get('session')} session): similar past decisions -> " +
                       (stat(sim2) + ("" if sim else " (same trend relation, any session)") if sim2 else "none yet"))
        shown = [r for r in done if r["close_time"] <= now][-15:]
        if shown:
            out.append("  Remembered decisions and lessons (oldest first):")
            for r in shown:
                out.append(f"  - {_d(r['open_time']):%Y-%m-%d %H:%M} {r['side']} {r['lots']} @ {r['entry']} ({r.get('source')} idea" + (f", reason: {r['why'][:120]}" if r.get("why") else "") +
                           f"); {describe(r.get('context'))} -> {r['net']:+.2f} USD" + (f" ({r['r']:+.2f}R)" if r.get("r") is not None else "") + f", {r['reason']}" +
                           (f". LESSON: {r['lesson']}" if r.get("lesson") else ""))
        later = len(done) - len([r for r in done if r["close_time"] <= now])
        if later: out.append(f"  ({later} decision(s) from later simulated dates count in the groups above; their details are hidden.)")
        return "\n".join(out)


LESSON_SYSTEM = """You review ONE closed practice trade on XAUUSD (gold) for the trader's memory.
Write at most 2 short sentences (max 45 words), plain simple English:
1) the decision that made this result (direction vs trend, entry timing/place, SL or TP placement, size, news, holding),
2) the lesson: what to repeat (if it worked) or avoid (if it failed) next time.
Use only the data given. No greetings, no disclaimers, no markdown."""
