"""Broker / account simulator for XAUUSD (MT5 "netting off, hedging on" style).

Money rules (all in account currency, USD):
  * BUY opens at ASK and closes at BID;  SELL opens at BID and closes at ASK.
  * P/L of a position   = price move x lots x contract_size      (1 lot = 100 oz by default)
  * Margin of a position = lots x contract_size x open_price / leverage
  * Equity = balance + floating P/L     Free margin = equity - margin     Level % = equity / margin x 100
  * Stop-out: while margin level <= stop_out_level the worst losing position is closed at market.
Every number that is a "broker rule" lives in config/account.json so you can edit it.
"""
import json
from pathlib import Path
import numpy as np

DEFAULT_CFG = {
    "symbol": "XAUUSDm", "currency": "USD", "balance": 1000.0, "leverage": 200,
    "contract_size": 100, "min_lot": 0.01, "lot_step": 0.01, "max_lot": 200.0, "point": 0.001, "digits": 3,
    "commission_per_lot_round_turn": 0.0,    # charged half at open, half at close
    "margin_call_level": 60.0, "stop_out_level": 0.0,   # approximations of Exness, see README
    "gap_fill_threshold": 0.5,               # SL/stop orders fill at market if price jumped further than this ($)
}


def load_cfg(path="config/account.json"):
    cfg = dict(DEFAULT_CFG)
    p = Path(path)
    if p.exists():
        cfg.update(json.loads(p.read_text(encoding="utf8")))
    return cfg


class TradeError(Exception):
    """Raised for anything the broker would reject (shown to the user as the message)."""


def _r(x, d=2):
    return round(float(x) + 0.0, d)


class Broker:
    def __init__(self, engine, cfg=None, rules=None):
        self.engine, self.cfg = engine, cfg or load_cfg()
        self.rules = rules          # MarketRules (news, rollover, swap times) or None
        self.slip = None            # {"mean_points","max_points","positive_prob"} or None = no slippage
        self.delay = None           # {"min_s","max_s"} or None = instant execution
        self.swap_on = False
        engine.listener = self.on_time
        self.on_change = None       # called after every closed trade (the server saves the ledger there)
        self.reset()

    # ------------------------------------------------------------ state
    def reset(self, balance=None):
        self.balance = float(balance if balance is not None else self.cfg["balance"])
        self.start_balance = self.balance
        self.positions, self.pendings, self.closed, self.log = {}, {}, [], []
        self.queue = []                       # market orders waiting out the execution delay
        self._ticket = 100000
        self.session = 1
        self.bid = self.ask = None
        self.t = 0
        self.equity_curve = []                # (time, balance, equity) sampled once per minute

    def new_session(self):
        """Start a new practice session but KEEP the account: balance, deposit and the whole trade history."""
        self.positions, self.pendings, self.queue, self.log = {}, {}, [], []
        self.bid = self.ask = None; self.t = 0; self.equity_curve = []; self.session += 1

    def rewind_to(self, t):
        """The clock went back to `t`: anything opened or placed after it has not happened yet, so take it out (and refund its costs).
        Trades opened before `t` stay open. Trades already closed stay closed, in the history."""
        for pid, p in list(self.positions.items()):
            if p["open_time"] > t:
                self.balance += p["commission"] - p["swap"]
                del self.positions[pid]
        for oid, o in list(self.pendings.items()):
            if o["time"] > t:
                del self.pendings[oid]
        self.queue = []
        self.equity_curve = [x for x in self.equity_curve if x[0] <= t]
        self.bid = self.ask = None; self.t = int(t)

    def _new_ticket(self):
        self._ticket += 1
        return self._ticket

    def _note(self, t, text):
        self.log.append({"time": int(t), "text": text})

    # ------------------------------------------------------------ account maths
    def _float_pl(self, p, bid, ask):
        cs = self.cfg["contract_size"]
        return (bid - p["open_price"]) * p["lots"] * cs if p["side"] == "buy" else (p["open_price"] - ask) * p["lots"] * cs

    def account(self, bid=None, ask=None):
        bid = self.bid if bid is None else bid
        ask = self.ask if ask is None else ask
        floating = sum(self._float_pl(p, bid, ask) for p in self.positions.values()) if bid is not None else 0.0
        margin = sum(p["margin"] for p in self.positions.values())
        equity = self.balance + floating
        return {"balance": _r(self.balance), "equity": _r(equity), "margin": _r(margin),
                "free_margin": _r(equity - margin), "floating": _r(floating),
                "margin_level": _r(equity / margin * 100) if margin > 0 else None,
                "margin_call": bool(margin > 0 and equity / margin * 100 <= self.cfg["margin_call_level"]),
                "commission_round_turn": self.cfg["commission_per_lot_round_turn"], "leverage": self.cfg["leverage"], "leverage_label": self.cfg.get("leverage_label", self.cfg["leverage"]),
                "leverage_now": self._leverage(), "currency": self.cfg["currency"]}

    def _leverage(self):
        """Leverage in force right now: the account's leverage, capped around high-impact news."""
        lev = self.cfg["leverage"]
        cap = self.rules.leverage_cap(self.t) if (self.rules and self.t) else None
        return min(lev, cap) if cap else lev

    def _margin_for(self, lots, price):
        return lots * self.cfg["contract_size"] * price / self._leverage()

    def _slip(self, t, ticket, adverse_only=False):
        """Price slippage in $ (positive = worse for the trader). Deterministic per (time, ticket)."""
        sp = self.slip
        if not sp or sp["mean_points"] <= 0:
            return 0.0
        rng = np.random.default_rng([int(t), int(ticket)])
        mult = self.rules.slippage_mult(t) if self.rules else 1.0
        mag = min(rng.exponential(sp["mean_points"]) * mult, sp["max_points"] * mult) * self.cfg["point"]
        favourable = (not adverse_only) and rng.random() < sp["positive_prob"]
        return round(-mag if favourable else mag, 3)

    # ------------------------------------------------------------ validation helpers
    def _check_lots(self, lots):
        c = self.cfg
        lots = float(lots)
        if lots < c["min_lot"] - 1e-9: raise TradeError(f"Minimum volume is {c['min_lot']} lot")
        if lots > c["max_lot"] + 1e-9: raise TradeError(f"Maximum volume is {c['max_lot']} lots")
        steps = lots / c["lot_step"]
        if abs(steps - round(steps)) > 1e-6: raise TradeError(f"Volume must be a multiple of {c['lot_step']}")
        return _r(lots, 2)

    def _check_stops(self, side, ref_price, sl, tp):
        """For a buy: SL below, TP above the reference price. For a sell: the opposite."""
        sl = float(sl) if sl else None
        tp = float(tp) if tp else None
        if side == "buy":
            if sl is not None and sl >= ref_price: raise TradeError("Invalid S/L: must be below the price for a Buy")
            if tp is not None and tp <= ref_price: raise TradeError("Invalid T/P: must be above the price for a Buy")
        else:
            if sl is not None and sl <= ref_price: raise TradeError("Invalid S/L: must be above the price for a Sell")
            if tp is not None and tp >= ref_price: raise TradeError("Invalid T/P: must be below the price for a Sell")
        return sl, tp

    def _quote(self):
        t, bid, ask = self.engine.quote()          # syncs the clock first (processes passed ticks)
        self.t, self.bid, self.ask = t, bid, ask
        return t, bid, ask

    # ------------------------------------------------------------ placing orders
    def place(self, side, lots, sl=None, tp=None, order_type="market", price=None):
        if side not in ("buy", "sell"): raise TradeError("side must be buy or sell")
        t, bid, ask = self._quote()
        lots = self._check_lots(lots)
        if order_type == "market":
            px = ask if side == "buy" else bid
            sl, tp = self._check_stops(side, px, sl, tp)
            tid = self._new_ticket()
            wait = 0
            if self.delay and self.delay["max_s"] > 0:
                rng = np.random.default_rng([int(t), tid])
                wait = int(rng.integers(self.delay["min_s"], self.delay["max_s"] + 1))
            if wait > 0:                                   # executes later, at whatever the price is then
                self.queue.append({"id": tid, "side": side, "lots": lots, "sl": sl, "tp": tp, "exec_t": t + wait, "req_t": t})
                self._note(t, f"Order #{tid} {side} {lots} sent, executing in ~{wait}s")
                return {"id": tid, "queued": True, "exec_in": wait}
            slip = self._slip(t, tid)
            fill = _r(px + slip if side == "buy" else px - slip, 3)
            return self._open(side, lots, fill, sl, tp, t, "market", ticket=tid)
        # pending orders -------------------------------------------------
        kind = f"{side}_{order_type}"                # e.g. buy_limit
        if kind not in ("buy_limit", "sell_limit", "buy_stop", "sell_stop"):
            raise TradeError("unknown order type")
        if not price: raise TradeError("Pending orders need a price")
        price = float(price)
        ok = {"buy_limit": price < ask, "buy_stop": price > ask, "sell_limit": price > bid, "sell_stop": price < bid}[kind]
        if not ok:
            raise TradeError(f"Invalid price for {kind.replace('_', ' ').title()} at current {'ask' if side == 'buy' else 'bid'} {ask if side == 'buy' else bid}")
        sl, tp = self._check_stops(side, price, sl, tp)
        o = {"id": self._new_ticket(), "type": kind, "side": side, "lots": lots, "price": _r(price, 3),
             "sl": sl, "tp": tp, "time": t}
        self.pendings[o["id"]] = o
        self._note(t, f"Pending {kind} #{o['id']} {lots} @ {price}")
        return o

    def _open(self, side, lots, px, sl, tp, t, how, ticket=None):
        free = self.account()["free_margin"]
        need = self._margin_for(lots, px)
        if need > free + 1e-9:
            raise TradeError(f"Not enough money: margin needed {need:.2f}, free margin {free:.2f}")
        comm = self.cfg["commission_per_lot_round_turn"] * lots / 2
        self.balance -= comm
        p = {"id": ticket or self._new_ticket(), "side": side, "lots": lots, "open_price": _r(px, 3), "open_time": int(t),
             "sl": sl, "tp": tp, "sl0": sl, "tp0": tp, "margin": need, "commission": comm, "swap": 0.0}
        self.positions[p["id"]] = p
        self._sample(t, force=True)
        self._note(t, f"Opened {side} #{p['id']} {lots} @ {px} ({how})")
        return p

    # ------------------------------------------------------------ modify / cancel / close
    def modify_position(self, pid, sl=None, tp=None):
        p = self._get(pid); t, bid, ask = self._quote()
        ref = bid if p["side"] == "buy" else ask       # SL/TP are checked against the closing price
        sl, tp = self._check_stops(p["side"], ref, sl, tp)
        p["sl"], p["tp"] = sl, tp
        return p

    def modify_pending(self, oid, price=None, sl=None, tp=None):
        o = self.pendings.get(int(oid))
        if not o: raise TradeError("Pending order not found")
        t, bid, ask = self._quote()
        new = float(price) if price else o["price"]
        ok = {"buy_limit": new < ask, "buy_stop": new > ask, "sell_limit": new > bid, "sell_stop": new < bid}[o["type"]]
        if not ok: raise TradeError("Invalid price for this pending order type")
        o["sl"], o["tp"] = self._check_stops(o["side"], new, sl, tp)
        o["price"] = _r(new, 3)
        return o

    def cancel_pending(self, oid):
        o = self.pendings.pop(int(oid), None)
        if not o: raise TradeError("Pending order not found")
        self._note(self.t, f"Cancelled pending #{o['id']}")
        return o

    def _get(self, pid):
        p = self.positions.get(int(pid))
        if not p: raise TradeError("Position not found")
        return p

    def close_position(self, pid, lots=None, reason="manual", price=None):
        """Close all or part of a position. A partial close ends the old ticket for the closed part and
        leaves the rest under a new ticket (this is how MetaTrader 5 does it)."""
        p = self._get(pid)
        if price is None:
            t, bid, ask = self._quote()
            price = bid if p["side"] == "buy" else ask
        else:
            t = self.t
        if lots is not None and float(lots) > p["lots"] + 1e-9:
            raise TradeError("Volume is larger than the position")
        if lots is None or float(lots) >= p["lots"] - 1e-9:
            part = p["lots"]
        else:
            part = self._check_lots(lots)
            if part >= p["lots"]: raise TradeError("Partial volume must be smaller than the position")
        frac = part / p["lots"]
        cs = self.cfg["contract_size"]
        gross = ((price - p["open_price"]) if p["side"] == "buy" else (p["open_price"] - price)) * part * cs
        close_comm = self.cfg["commission_per_lot_round_turn"] * part / 2
        open_comm = p["commission"] * frac
        swap_part = p["swap"] * frac                       # already paid into the balance when charged
        self.balance += gross - close_comm
        row = {"ticket": p["id"], "side": p["side"], "lots": part, "open_price": p["open_price"], "open_time": p["open_time"],
               "close_price": _r(price, 3), "close_time": int(t), "sl": p["sl"], "tp": p["tp"],
               "profit": _r(gross), "commission": _r(-(open_comm + close_comm)), "swap": _r(swap_part),
               "net": _r(gross - open_comm - close_comm + swap_part), "reason": reason, "balance_after": _r(self.balance),
               "sl0": p.get("sl0"), "tp0": p.get("tp0"),
               "risk": _r(abs(p["open_price"] - p["sl0"]) * part * cs) if p.get("sl0") else None}
        row["r"] = _r(row["net"] / row["risk"]) if row["risk"] else None
        row["sess"] = self.session
        self.closed.append(row)
        if self.on_change: self.on_change()
        self._sample(t, force=True)
        self._note(t, f"Closed {p['side']} #{p['id']} {part} @ {price} ({reason}) P/L {row['net']}")
        if part >= p["lots"] - 1e-9:
            del self.positions[p["id"]]
        else:
            del self.positions[p["id"]]
            rest = dict(p, id=self._new_ticket(), lots=_r(p["lots"] - part, 2), margin=p["margin"] * (1 - frac),
                        commission=p["commission"] * (1 - frac), swap=p["swap"] * (1 - frac))
            self.positions[rest["id"]] = rest
            row["remaining_ticket"] = rest["id"]
        return row

    def close_all(self):
        return [self.close_position(pid) for pid in list(self.positions)]

    # ------------------------------------------------------------ tick processing
    def on_time(self, t0, t1):
        """Called by the replay engine whenever the clock moves: replay each second we passed."""
        if not (self.positions or self.pendings or self.queue):
            return
        # swap rollovers are tied to the clock, and usually fall in the daily market break (no candles)
        evs = self.rules.swap_events(int(t0), int(t1)) if (self.swap_on and self.rules and self.positions) else []
        for secs, bids, asks in self.engine.tick_stream(t0, t1):
            while evs and evs[0][0] < secs[0]:             # rollover happened before this chunk
                self._apply_swap(*evs.pop(0))
            self.process_segment(secs, bids, asks)         # (handles rollovers inside the chunk itself)
            while evs and evs[0][0] <= secs[-1]:
                evs.pop(0)
        for ev in evs:                                     # rollovers after the last candle we replayed
            self._apply_swap(*ev)

    def process_segment(self, secs, bids, asks, after=0):
        """Handle a chunk of consecutive seconds. The chunk is split at every swap rollover inside it; each
        piece is skipped quickly if nothing can possibly trigger (checked with min/max prices), otherwise it
        is replayed second by second."""
        if self.swap_on and self.rules and self.positions:
            evs = self.rules.swap_events(max(int(secs[0]) - 1, after), int(secs[-1]))
            if evs:
                t_ev, triple = evs[0]
                i = int(np.searchsorted(secs, t_ev, "left"))
                if i > 0:
                    self.process_segment(secs[:i], bids[:i], asks[:i], after=t_ev)
                self._apply_swap(t_ev, triple)
                if i < len(secs):
                    self.process_segment(secs[i:], bids[i:], asks[i:], after=t_ev)
                return
        if self._may_trigger(bids.min(), bids.max(), asks.min(), asks.max()):
            for t, b, a in zip(secs, bids, asks):
                self._tick(int(t), float(b), float(a))
                if not (self.positions or self.pendings or self.queue):
                    break
        else:
            self.t, self.bid, self.ask = int(secs[-1]), float(bids[-1]), float(asks[-1])
        self._sample(int(secs[-1]))

    def _sample(self, t, force=False):
        """Remember (time, balance, equity) about once per simulated minute, and at every open/close."""
        if self.bid is None:
            return
        if not force and self.equity_curve and t - self.equity_curve[-1][0] < 60:
            return
        a = self.account(); self.equity_curve.append((int(t), a["balance"], a["equity"]))

    def _apply_swap(self, t, triple):
        sw = self.rules.cfg["swap"]
        per_point = self.cfg["contract_size"] * self.cfg["point"]          # $ per point per lot (tick value)
        for p in self.positions.values():
            if p.get("swap_t", 0) >= t: continue          # already paid for this night (the clock went back and passed it again)
            p["swap_t"] = int(t)
            pts = sw["long_points"] if p["side"] == "buy" else sw["short_points"]
            amt = pts * per_point * p["lots"] * (3 if triple else 1)
            p["swap"] += amt
            self.balance += amt
            if amt:
                self._note(t, f"Swap {amt:+.2f} on #{p['id']}{' (triple)' if triple else ''}")

    def _may_trigger(self, bmin, bmax, amin, amax):
        if self.queue:
            return True
        for p in self.positions.values():
            if p["side"] == "buy":
                if (p["sl"] and bmin <= p["sl"]) or (p["tp"] and bmax >= p["tp"]): return True
            else:
                if (p["sl"] and amax >= p["sl"]) or (p["tp"] and amin <= p["tp"]): return True
        for o in self.pendings.values():
            k, px = o["type"], o["price"]
            if (k == "buy_limit" and amin <= px) or (k == "buy_stop" and amax >= px) or \
               (k == "sell_limit" and bmax >= px) or (k == "sell_stop" and bmin <= px): return True
        margin = sum(p["margin"] for p in self.positions.values())
        if margin > 0:                       # worst case: every position at its worst price in the chunk
            cs = self.cfg["contract_size"]
            worst = sum((bmin - p["open_price"]) * p["lots"] * cs if p["side"] == "buy"
                        else (p["open_price"] - amax) * p["lots"] * cs for p in self.positions.values())
            if (self.balance + worst) / margin * 100 <= self.cfg["stop_out_level"] + 1e-9: return True
        return False

    def _tick(self, t, bid, ask):
        self.t, self.bid, self.ask = t, bid, ask
        thr = self.cfg["gap_fill_threshold"]
        for q in [q for q in self.queue if q["exec_t"] <= t]:     # 0. delayed market orders execute now
            self.queue.remove(q)
            self._exec_queued(q, t, bid, ask)
        for p in list(self.positions.values()):          # 1. protective SL / TP
            if p["side"] == "buy":
                if p["sl"] and bid <= p["sl"]:
                    base = bid if p["sl"] - bid > thr else p["sl"]
                    self.close_position(p["id"], reason="sl", price=_r(base - self._slip(t, p["id"], True), 3))
                elif p["tp"] and bid >= p["tp"]:
                    self.close_position(p["id"], reason="tp", price=bid if bid - p["tp"] > thr else p["tp"])
            else:
                if p["sl"] and ask >= p["sl"]:
                    base = ask if ask - p["sl"] > thr else p["sl"]
                    self.close_position(p["id"], reason="sl", price=_r(base + self._slip(t, p["id"], True), 3))
                elif p["tp"] and ask <= p["tp"]:
                    self.close_position(p["id"], reason="tp", price=ask if p["tp"] - ask > thr else p["tp"])
        for o in list(self.pendings.values()):            # 2. pending orders
            k, px = o["type"], o["price"]
            fill = None
            if k == "buy_limit" and ask <= px: fill = ask if px - ask > thr else px
            elif k == "buy_stop" and ask >= px: fill = (ask if ask - px > thr else px) + self._slip(t, o["id"], True)
            elif k == "sell_limit" and bid >= px: fill = bid if bid - px > thr else px
            elif k == "sell_stop" and bid <= px: fill = (bid if px - bid > thr else px) - self._slip(t, o["id"], True)
            if fill is not None:
                del self.pendings[o["id"]]
                try:
                    self._open(o["side"], o["lots"], fill, o["sl"], o["tp"], t, o["type"], ticket=o["id"])
                except TradeError as e:
                    self._note(t, f"Pending #{o['id']} cancelled: {e}")
        self._stop_out(t, bid, ask)
        self._sample(t)

    def _exec_queued(self, q, t, bid, ask):
        """A market order whose delay has passed: fill at the CURRENT price (plus slippage)."""
        px = ask if q["side"] == "buy" else bid
        slip = self._slip(t, q["id"])
        fill = _r(px + slip if q["side"] == "buy" else px - slip, 3)
        try:
            sl, tp = self._check_stops(q["side"], fill, q["sl"], q["tp"])
            self._open(q["side"], q["lots"], fill, sl, tp, t, f"market, {t - q['req_t']}s delay", ticket=q["id"])
        except TradeError as e:
            self._note(t, f"Order #{q['id']} rejected after delay: {e}")

    def _stop_out(self, t, bid, ask):
        level = self.cfg["stop_out_level"]
        while self.positions:
            a = self.account(bid, ask)
            if a["margin_level"] is None or a["margin_level"] > level + 1e-9:
                break
            worst = min(self.positions.values(), key=lambda p: self._float_pl(p, bid, ask))
            self._note(t, f"STOP OUT at margin level {a['margin_level']}%")
            self.close_position(worst["id"], reason="stop_out", price=bid if worst["side"] == "buy" else ask)
        if not self.positions and self.balance < 0:       # negative balance protection
            self._note(t, f"Negative balance {self.balance:.2f} reset to 0 (protection)")
            self.balance = 0.0

    # ------------------------------------------------------------ views
    def to_state(self):
        """Everything needed to continue this account later (JSON-friendly)."""
        return {"balance": self.balance, "start_balance": self.start_balance, "positions": list(self.positions.values()),
                "pendings": list(self.pendings.values()), "closed": self.closed, "log": self.log, "queue": self.queue,
                "ticket": self._ticket, "session": self.session, "equity_curve": [list(x) for x in self.equity_curve]}

    def from_state(self, st):
        self.balance, self.start_balance = st["balance"], st["start_balance"]
        self.positions = {p["id"]: p for p in st["positions"]}; self.pendings = {o["id"]: o for o in st["pendings"]}
        self.closed, self.log, self.queue, self._ticket = st["closed"], st["log"], st["queue"], st["ticket"]
        self.session = st.get("session", 1)
        self.equity_curve = [tuple(x) for x in st["equity_curve"]]
        self.bid = self.ask = None

    def snapshot(self):
        t, bid, ask = self._quote()
        if not self.equity_curve: self._sample(t, force=True)
        pos = []
        for p in self.positions.values():
            pos.append(dict(p, profit=_r(self._float_pl(p, bid, ask)), price=bid if p["side"] == "buy" else ask,
                            margin=_r(p["margin"]), swap=_r(p["swap"])))
        return {"account": self.account(bid, ask), "positions": pos, "pendings": list(self.pendings.values()),
                "queued": [dict(q) for q in self.queue], "closed_count": len(self.closed), "log": self.log[-20:]}
