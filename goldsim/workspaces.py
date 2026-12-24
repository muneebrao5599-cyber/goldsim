"""Session tabs: several independent practice sessions that run side by side.

Each tab (Workspace) has its own clock, broker, account, settings, journal, drawings, decision memory, named saves and autosave.
They share only the price data and the news calendar.

  "main" uses the original folders (data/account, data/sessions, config/user_settings.json), so nothing is moved.
  every other tab lives in data/workspaces/<id>/ ; a closed tab is moved to data/workspaces/_closed/ (never deleted).
"""
import json, shutil, time
from pathlib import Path

from .account import AccountManager
from .journal import Journal
from .ledger import Ledger
from .live import LiveEngine
from .memory import Memory
from .rules import MarketRules, load_json
from .trading import Broker, load_cfg

MAIN = "main"
MAX_TABS = 8
MAX_OFFLINE_SIM = 2 * 86400      # while the program was closed, at most 2 simulated days are caught up


class WorkspaceError(ValueError):
    pass


def _clean_name(name, default):
    name = " ".join(str(name or "").split())[:30]
    return name or default


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp"); tmp.write_text(json.dumps(data), encoding="utf8"); tmp.replace(path)


def _read_json(path, default):
    try: return json.loads(path.read_text(encoding="utf8"))
    except Exception: return default


class Workspace:
    def __init__(self, wid, name, base_engine, calendar, data_dir="data", config_dir="config"):
        self.id, self.name, self.calendar = wid, name, calendar
        data_dir, config_dir = Path(data_dir), Path(config_dir)
        self.root = data_dir if wid == MAIN else data_dir / "workspaces" / wid
        account = self.root / "account"; account.mkdir(parents=True, exist_ok=True)
        self.engine = self.replay_engine = base_engine.fork()
        self.live_engine = None
        self.rules = MarketRules(load_json(config_dir / "rules.json"), self.engine.m1["t"])
        self.broker = Broker(self.engine, load_cfg(config_dir / "account.json"), self.rules)
        self.journal = Journal(self.root / "sessions")        # named saves are this tab's own too
        self.memory = Memory(account / "decisions.json")
        self.apply_news()
        user = config_dir / "user_settings.json" if wid == MAIN else self.root / "user_settings.json"
        self.manager = AccountManager(self.engine, self.broker, self.rules, config_dir / "account_types.json", config_dir / "rules.json", user)
        self.ledger = Ledger(account / "ledger.json")
        self.ledger.load(self.broker)                       # balance + every closed trade survive restarts
        self.broker.on_change = lambda: (self.ledger.save(self.broker), self.do_autosave())
        self.draw_file, self.view_file = account / "drawings.json", account / "view.json"
        self._saved = (None, 0.0)

    # ---------------------------------------------------------------- engine
    def apply_news(self):
        """Give the calendar to the market rules (spread/leverage/slippage) and to the Next-news jump."""
        self.rules.set_events(self.calendar.times, self.calendar.df["impact"].to_numpy())
        self.engine.news = self.calendar.jump_times()

    def use_engine(self, e):
        """Switch between the replay engine and the live (MT5) engine; account, journal and rules stay the same."""
        self.engine = self.broker.engine = self.manager.engine = e
        e.listener = self.broker.on_time; e.news = self.calendar.jump_times()
        self.manager.apply(self.manager.settings)           # re-installs the spread model; balance unchanged so nothing resets

    def live(self):
        self.live_engine = self.live_engine or LiveEngine()
        return self.live_engine

    def close_everything(self):
        """Before the clock jumps somewhere else (new session / mode switch): close open trades, drop pending orders."""
        b = self.broker
        if self.engine.started and (b.positions or b.pendings or b.queue):
            b.queue = []
            for oid in list(b.pendings): b.cancel_pending(oid)
            try: b.close_all()
            except Exception as ex: print("close_everything:", ex)

    # ---------------------------------------------------------------- autosave
    def do_autosave(self):
        if self.engine.started:
            self.journal.autosave(self.engine, self.broker, self.manager.settings, "live" if getattr(self.engine, "live", False) else "replay")

    def restore_autosave(self):
        st = self.journal.load_autosave()
        if not st: return
        b = self.broker
        try:
            self.manager.apply(st["settings"], reset=False)
            e = st["engine"]
            if st.get("mode") == "live":                    # missed real ticks are replayed from MT5 history
                self.use_engine(self.live()); self.engine.restore(e["t"]); b.from_state(st["broker"]); self.journal.notes = dict(st.get("notes", {}))
                self.engine.quote()
            else:
                self.engine.restore(e["t"], e["speed"], e["start_t"], running=False); b.from_state(st["broker"]); self.journal.notes = dict(st.get("notes", {}))
                if st.get("running"):                       # time kept moving "while you were off"
                    gap = min((time.time() - st["wall"]) * e["speed"], MAX_OFFLINE_SIM)
                    self.engine.running = True; self.engine.resume(); self.engine._move(self.engine.t + gap); self.engine._wall = self.engine.clock()
            print(f"Restored tab '{self.name}' ({len(b.closed)} closed trades, {len(b.positions)} open).")
        except Exception as ex:
            print(f"Could not restore tab '{self.name}':", ex)

    def tick(self, call):
        """Background work for this tab, whether or not it is on screen: run the clock, fill SL/TP, remember, autosave."""
        engine, b = self.engine, self.broker
        if not engine.started: return
        if engine.running: engine.quote()
        try:
            self.memory.scan(engine, b, self.calendar)
            self.memory.write_lessons(engine, self.journal.notes, call)
        except Exception as ex: print("memory:", ex)
        sig = (len(b.closed), tuple(b.positions), tuple(b.pendings), round(b.balance, 2), tuple((p["sl"], p["tp"]) for p in b.positions.values()))
        if sig != self._saved[0] or time.time() - self._saved[1] > 30:
            self.do_autosave(); self._saved = (sig, time.time())

    # ---------------------------------------------------------------- what the tab bar shows / what the page had on screen
    def summary(self):
        b, e = self.broker, self.engine
        out = {"id": self.id, "name": self.name, "started": e.started, "running": False, "now": None,
               "live": bool(getattr(e, "live", False)), "balance": round(b.balance, 2), "equity": round(b.balance, 2),
               "open": len(b.positions), "pending": len(b.pendings)}
        if e.started:
            try:
                now, bid, ask = e.quote()
                out.update(now=now, running=bool(e.running), equity=b.account(bid, ask)["equity"], balance=round(b.balance, 2),
                           open=len(b.positions), pending=len(b.pendings))
            except Exception: pass                          # live tab with MT5 closed: show the saved numbers
        return out

    def drawings(self): return _read_json(self.draw_file, None)
    def save_drawings(self, d): _write_json(self.draw_file, d)
    def view(self): return _read_json(self.view_file, {})
    def save_view(self, v): _write_json(self.view_file, v)


class Workspaces:
    def __init__(self, base_engine, calendar, data_dir="data", config_dir="config"):
        self.base, self.calendar = base_engine, calendar
        self.data_dir, self.config_dir = Path(data_dir), Path(config_dir)
        self.folder = self.data_dir / "workspaces"
        self.index = self.folder / "index.json"
        idx = _read_json(self.index, {})
        self._next = int(idx.get("next", 2))
        items = idx.get("items") or [{"id": MAIN, "name": "Main"}]
        if not any(i["id"] == MAIN for i in items): items.insert(0, {"id": MAIN, "name": "Main"})
        self.tabs = {}
        for i in items:
            try: self.tabs[i["id"]] = self._make(i["id"], i["name"])
            except Exception as ex:
                if i["id"] == MAIN: raise
                print(f"Could not open tab '{i['name']}':", ex)

    def _make(self, wid, name):
        return Workspace(wid, name, self.base, self.calendar, self.data_dir, self.config_dir)

    def _save_index(self):
        _write_json(self.index, {"next": self._next, "items": [{"id": w.id, "name": w.name} for w in self.tabs.values()]})

    def get(self, wid):
        w = self.tabs.get(wid or MAIN)
        if not w: raise WorkspaceError("That session tab was closed")
        return w

    def all(self): return list(self.tabs.values())

    def create(self, name="", balance=None):
        """A new, blank tab: default account settings, no trades, drawings, saves or memory."""
        if len(self.tabs) >= MAX_TABS: raise WorkspaceError(f"You can have at most {MAX_TABS} session tabs. Close one first.")
        settings = {}
        if balance is not None:
            if not 1 <= float(balance) <= 1e9: raise WorkspaceError("Balance must be at least 1")
            settings["balance"] = float(balance)
        number = self._next
        while (self.folder / f"s{number}").exists(): number += 1      # never reuse a folder
        wid = f"s{number}"; self._next = number + 1
        _write_json(self.folder / wid / "user_settings.json", settings)
        w = self.tabs[wid] = self._make(wid, _clean_name(name, f"Session {number}"))
        w.ledger.save(w.broker); self._save_index()
        return w

    def rename(self, wid, name):
        w = self.get(wid); w.name = _clean_name(name, w.name); self._save_index(); return w

    def close(self, wid):
        """Take a tab off the bar. Its files are moved to data/workspaces/_closed, not deleted."""
        if wid == MAIN: raise WorkspaceError("The Main tab cannot be closed")
        w = self.get(wid); w.do_autosave()
        w.memory.data["auto_lessons"] = False
        dest = self.folder / "_closed" / f"{wid}-{int(time.time())}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(w.root), str(dest))
        del self.tabs[wid]; self._save_index()

    def apply_news(self):
        for w in self.all(): w.apply_news()

    def data_reloaded(self, last_text):
        """New price bars arrived: hand them to every tab's replay engine (clocks and trades stay where they are)."""
        for w in self.all():
            w.replay_engine.adopt_data(self.base); w.rules.set_bars(self.base.m1["t"])
            w.replay_engine.events.append(f"New price data loaded up to {last_text} (server/UTC).")
