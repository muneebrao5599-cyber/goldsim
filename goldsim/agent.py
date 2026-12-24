"""Claude operating the PRACTICE account when you tell it to (open / close / change / cancel).

Claude answers with a fenced block   ```actions [ {...}, ... ] ```   and this module carries the actions out on the
simulator's broker. Nothing here talks to a real broker: replay and live mode both trade a simulated account.

Safety:
  - a mode switch (config/claude_trading.json):  off | confirm (you press "Do it") | auto (done straight away)
  - a maximum lot size per order (default 0.10)
  - at most 5 actions per answer
  - quick-question chips never trade (the server only runs actions for questions you typed or spoke)
"""
import json, re
from pathlib import Path

SETTINGS = Path("config/claude_trading.json")
DEFAULT = {"mode": "auto", "max_lots": 0.10}
MODES = ("off", "confirm", "auto")
MAX_ACTIONS = 5


def load_settings(path=SETTINGS):
    try: s = dict(DEFAULT, **json.loads(Path(path).read_text(encoding="utf8")))
    except Exception: s = dict(DEFAULT)
    if s["mode"] not in MODES: s["mode"] = DEFAULT["mode"]
    return s


def save_settings(s, path=SETTINGS):
    s = dict(load_settings(path), **{k: v for k, v in s.items() if k in DEFAULT})
    if s["mode"] not in MODES: raise ValueError("mode must be off, confirm or auto")
    s["max_lots"] = round(min(200.0, max(0.01, float(s["max_lots"]))), 2)
    Path(path).parent.mkdir(parents=True, exist_ok=True); Path(path).write_text(json.dumps(s), encoding="utf8")
    return s


def parse(text):
    """The list of actions in Claude's answer (empty if none or unreadable)."""
    m = re.search(r"```actions\s*([\s\S]*?)```", text or "")
    if not m: return []
    try: a = json.loads(m.group(1))
    except Exception: return []
    a = a if isinstance(a, list) else [a]
    return [x for x in a if isinstance(x, dict) and x.get("do")][:MAX_ACTIONS]


def strip(text):
    return re.sub(r"```actions[\s\S]*?```", "", text or "").strip()


def describe(a):
    d = a.get("do")
    lv = lambda: " ".join([f"{k.upper()} {a[k]}" for k in ("sl", "tp") if k in a and a[k] is not None] +
                          [f"{k[:2].upper()} {a[k]} USD from entry" for k in ("sl_usd", "tp_usd") if a.get(k) is not None])
    if d == "open": return f"Open {str(a.get('side', '')).upper()} {a.get('lots')} lots at market {lv()}".strip()
    if d == "pending": return f"Place {str(a.get('side', '')).upper()} {a.get('type')} {a.get('lots')} lots @ {a.get('price')} {lv()}".strip()
    if d == "close": return f"Close trade #{a.get('trade_id')}" + (f" ({a['lots']} lots)" if a.get("lots") else "")
    if d == "close_all": return "Close ALL open trades"
    if d == "modify": return f"Change trade #{a.get('trade_id')}: " + (", ".join(f"{k.upper()} {'removed' if a[k] is None else a[k]}" for k in ("sl", "tp") if k in a) or "nothing")
    if d == "modify_pending": return f"Change pending #{a.get('order_id')}: " + ", ".join(f"{k} {a[k]}" for k in ("price", "sl", "tp") if k in a)
    if d == "cancel": return f"Cancel pending order #{a.get('order_id')}"
    return f"Unknown action '{d}'"


def _num(v, name):
    if v is None: return None
    try: return float(v)
    except Exception: raise ValueError(f"{name} must be a number")


def execute(actions, broker, max_lots, memory=None, why="", answer="", tf=None):
    """Carry out the actions in order. Returns [{ok, text}] - one line per action; an error stops nothing else."""
    out = []
    for a in actions[:MAX_ACTIONS]:
        d = a.get("do"); label = describe(a)
        try:
            if d in ("open", "pending"):
                side = str(a.get("side", "")).lower(); lots = _num(a.get("lots"), "lots")
                if side not in ("buy", "sell"): raise ValueError("side must be buy or sell")
                if not lots or lots <= 0: raise ValueError("lot size missing")
                if lots > max_lots + 1e-9: raise ValueError(f"{lots} lots is above your limit for Claude ({max_lots}). Raise it in 🤖 if you really want this.")
                if d == "open":
                    sl, tp = _num(a.get("sl"), "sl"), _num(a.get("tp"), "tp")
                    slu, tpu = _num(a.get("sl_usd"), "sl_usd"), _num(a.get("tp_usd"), "tp_usd")
                    if slu is not None or tpu is not None:               # distances from the price at the moment of the order: still right if the market moved while Claude wrote
                        _, bid, ask = broker._quote(); ref = ask if side == "buy" else bid; sgn = 1 if side == "buy" else -1
                        if slu is not None: sl = round(ref - sgn * abs(slu), 3)
                        if tpu is not None: tp = round(ref + sgn * abs(tpu), 3)
                    r = broker.place(side, lots, sl, tp, "market")
                else:
                    kind = str(a.get("type", "")).lower()
                    if kind not in ("limit", "stop"): raise ValueError("pending type must be limit or stop")
                    r = broker.place(side, lots, _num(a.get("sl"), "sl"), _num(a.get("tp"), "tp"), kind, _num(a.get("price"), "price"))
                if memory is not None and isinstance(r, dict) and r.get("id"):
                    memory.intent(r["id"], "claude", f"Told Claude: {why}"[:500], tf, strip(answer)[:600])
                txt = f"#{r['id']} " + ("sent, executing in ~%ss" % r["exec_in"] if r.get("queued") else
                                         f"opened @ {r['open_price']}" if "open_price" in r else f"placed @ {r.get('price')}")
            elif d == "close":
                pid = int(a.get("trade_id")); lots = _num(a.get("lots"), "lots")
                if pid not in broker.positions: raise ValueError(f"trade #{pid} is not open")
                r = broker.close_position(pid, lots or None)
                txt = f"closed @ {r['close_price']}, P/L {r['net']:+.2f} USD"
            elif d == "close_all":
                rs = broker.close_all(); txt = f"{len(rs)} trade(s) closed, P/L {sum(r['net'] for r in rs):+.2f} USD" if rs else "no open trades"
            elif d == "modify":
                p = broker.positions.get(int(a.get("trade_id")))
                if not p: raise ValueError(f"trade #{a.get('trade_id')} is not open")
                sl = _num(a["sl"], "sl") if "sl" in a else p["sl"]            # a level Claude did not mention stays as it is
                tp = _num(a["tp"], "tp") if "tp" in a else p["tp"]
                r = broker.modify_position(p["id"], sl, tp); txt = f"now SL {r['sl']} TP {r['tp']}"
            elif d == "modify_pending":
                o = broker.pendings.get(int(a.get("order_id")))
                if not o: raise ValueError(f"pending order #{a.get('order_id')} not found")
                r = broker.modify_pending(o["id"], _num(a.get("price"), "price") or o["price"],
                                          _num(a["sl"], "sl") if "sl" in a else o["sl"], _num(a["tp"], "tp") if "tp" in a else o["tp"])
                txt = f"now @ {r['price']} SL {r['sl']} TP {r['tp']}"
            elif d == "cancel":
                broker.cancel_pending(int(a.get("order_id"))); txt = "cancelled"
            else:
                raise ValueError("unknown action")
            out.append({"ok": True, "text": f"{label}: {txt}"})
        except Exception as ex:
            out.append({"ok": False, "text": f"{label}: NOT done - {ex}"})
    return out
