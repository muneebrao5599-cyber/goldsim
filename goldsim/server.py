"""Web API. Run:  python -m uvicorn goldsim.server:app --port 8000"""
import asyncio, contextvars, json, subprocess, sys, threading, time
from pathlib import Path
import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from fastapi.staticfiles import StaticFiles
from typing import Optional
from .replay import ReplayEngine, TF_SECONDS
from .trading import TradeError
from .account import SettingsError
from .news import NewsCalendar, NewsError, TEMPLATE
from fastapi.responses import PlainTextResponse, FileResponse, Response, StreamingResponse, JSONResponse
from .journal import JournalError
from .stats import compute_stats
from .workspaces import Workspaces, WorkspaceError, MAIN
from . import assistant
from . import agent
from .timeframes import DISPLAY_ZONES, from_display

from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(_):
    with api_lock:
        for w in tabs.all(): w.restore_autosave()
    task = asyncio.create_task(background_loop())
    updater = asyncio.create_task(update_loop())     # new price data, by itself
    yield
    task.cancel(); updater.cancel()
    if api_lock.acquire(timeout=5):
        try:
            for w in tabs.all(): w.do_autosave()            # last save when you close the black window
        finally: api_lock.release()

app = FastAPI(title="GoldSim", lifespan=lifespan)
api_lock = threading.Lock()
data = ReplayEngine()                                   # the loaded price data; every session tab gets its own clock over it
calendar = NewsCalendar()
tabs = Workspaces(data, calendar)
CURRENT = contextvars.ContextVar("workspace", default=None)

def cur():
    """The session tab this request belongs to."""
    return CURRENT.get() or tabs.get(MAIN)

def background_work():
    with api_lock:
        for w in tabs.all():                             # every tab keeps running, on screen or not
            try: w.tick(assistant.call)
            except Exception as ex: print(f"background ({w.name}):", ex)

# ---------- new price data: fetched by itself at start-up and then every UPDATE_EVERY seconds ----------
UPDATE_EVERY = 1800
data_status = {"ok": None, "added": 0, "last": None, "error": "", "checked": 0}
_update_lock = threading.Lock()

def update_data():
    """Add the newest bars from the MT5 demo terminal, then let the running replays see them."""
    with _update_lock:
        try:
            p = subprocess.run([sys.executable, "-m", "goldsim.updater"], capture_output=True, text=True, timeout=300)
            res = json.loads(p.stdout.strip().splitlines()[-1])
        except Exception as ex:
            res = {"ok": False, "added": 0, "error": str(ex)}
        with api_lock:
            data_status.update({"error": "", **res, "checked": int(time.time())})
            if res["ok"] and int(pd.Timestamp(res["last"]).timestamp()) > data.data_end:
                data.reload(); tabs.data_reloaded(res["last"][:16])
        print("data update:", res)
        return data_status

async def update_loop():
    if Path("data/SAMPLE_PRICES.txt").exists(): return              # made-up prices: leave MetaTrader alone
    while True:
        await asyncio.get_running_loop().run_in_executor(None, update_data)
        await asyncio.sleep(UPDATE_EVERY)

async def background_loop():
    """Every 2 s: keep every tab's clock moving even if no browser is open (so SL/TP/limits fill), and autosave."""
    while True:
        await asyncio.sleep(2)
        try: await asyncio.get_running_loop().run_in_executor(None, background_work)
        except Exception as ex: print("background loop:", ex)

@app.middleware("http")
async def serialise_api(request, call_next):
    """Only one API call touches an engine at a time (the page, the background loop and your clicks)."""
    path = request.url.path
    if not path.startswith("/api/"):
        r = await call_next(request); r.headers["Cache-Control"] = "no-cache"; return r      # page files are always re-checked, so updates show up without a hard refresh
    if not path.startswith("/api/workspaces"):              # the tab bar works even if this page's tab was closed elsewhere
        try: CURRENT.set(tabs.get(request.headers.get("x-goldsim-tab") or request.query_params.get("ws")))
        except WorkspaceError as e: return JSONResponse({"detail": str(e)}, status_code=404)
    if path.startswith("/api/ai/"): return await call_next(request)    # Claude can take 40 s: it must not stop the clock
    await asyncio.get_running_loop().run_in_executor(None, api_lock.acquire)
    try: return await call_next(request)
    finally: api_lock.release()

async def bad_request(_, exc):
    return JSONResponse({"detail": str(exc)}, status_code=400)

for _err in (SettingsError, JournalError, NewsError, TradeError, WorkspaceError):
    app.add_exception_handler(_err, bad_request)

# ---------------------------------------------------------------- session tabs
class TabReq(BaseModel):
    name: str = ""
    balance: Optional[float] = None

class NameReq(BaseModel): name: str

@app.get("/api/workspaces")
def tab_list(): return [w.summary() for w in tabs.all()]

@app.post("/api/workspaces")
def tab_new(r: TabReq): return tabs.create(r.name, r.balance).summary()

@app.post("/api/workspaces/{wid}/rename")
def tab_rename(wid: str, r: NameReq): return tabs.rename(wid, r.name).summary()

@app.delete("/api/workspaces/{wid}")
def tab_close(wid: str): tabs.close(wid); return {"ok": True}

class ViewReq(BaseModel):
    ui: dict = {}
    chat: list = []

@app.get("/api/view")
def view_get(): return cur().view()

@app.post("/api/view")
def view_set(r: ViewReq): cur().save_view({"ui": r.ui, "chat": r.chat[-40:]}); return {"ok": True}

class StartReq(BaseModel):
    time: str                      # "2026-03-18 18:00" typed by the user
    zone: str = "UTC (Exness server)"   # the zone the user typed it in
    balance: Optional[float] = None     # optional new starting balance

class SpeedReq(BaseModel): speed: float
class JumpReq(BaseModel): seconds: float

@app.get("/api/meta")
def meta():
    engine = cur().engine
    return {"zones": list(DISPLAY_ZONES), "timeframes": list(TF_SECONDS),
            "data_start": engine.data_start, "data_end": engine.data_end,
            "news_loaded": len(engine.news), "mode": "live" if getattr(engine, "live", False) else "replay", "live_available": __import__("goldsim.live", fromlist=["mt5"]).mt5 is not None}

@app.post("/api/start")
def start(r: StartReq):
    w = cur(); engine = w.engine
    if r.zone not in DISPLAY_ZONES: raise HTTPException(400, "unknown time zone")
    ts = from_display(pd.Timestamp(r.time), r.zone)
    if not (engine.data_start <= int(ts.timestamp()) <= engine.data_end):
        raise HTTPException(400, f"Pick a time between {pd.Timestamp(engine.data_start, unit='s')} and "
                                 f"{pd.Timestamp(engine.data_end, unit='s')} (UTC)")
    w.close_everything()                                # open trades are closed at market; this tab's ACCOUNT (balance + history) carries over
    if engine is not w.replay_engine: w.use_engine(w.replay_engine)
    w.engine.start(int(ts.timestamp())); w.broker.new_session(); w.journal.reset(); w.ledger.save(w.broker); w.do_autosave(); return full_state()

@app.post("/api/live/start")
def live_start():
    """Real-time mode: live XAUUSD ticks from your MT5 demo terminal, same paper broker, same account."""
    w = cur(); live = w.live()
    live.start()                                        # raises a clear message if MT5 is closed (before anything is touched)
    w.close_everything(); w.use_engine(live); live.start()
    w.broker.new_session(); w.journal.reset(); w.ledger.save(w.broker); w.do_autosave(); return full_state()

class ResetReq(BaseModel): balance: float

@app.post("/api/account/reset")
def account_reset(r: ResetReq):
    """Wipe the demo account (balance back to r.balance, history deleted)."""
    w = cur()
    w.manager.apply({"balance": r.balance}, reset=True)
    if w.engine.started: w.engine.quote()
    w.journal.reset(); w.ledger.save(w.broker); w.journal.clear_autosave(); w.do_autosave(); return full_state()

@app.get("/api/balance_history")
def balance_history():
    w = cur(); return {"deposit": w.broker.start_balance, "balance": round(w.broker.balance, 2), "rows": w.ledger.history(w.broker)}

def full_state():
    """Clock + prices + account + open positions, in one call (the page polls this)."""
    w = cur(); engine, broker = w.engine, w.broker
    s = engine.state(); s["mode"] = "live" if getattr(engine, "live", False) else "replay"
    if not s["started"]:                                # not started yet: still show the permanent account
        return dict(s, account=broker.account(), positions=[], pendings=[], queued=[], closed_count=len(broker.closed), log=[])
    return dict(s, **broker.snapshot(), news_seq=calendar.released_count(s["now"]), next_news=calendar.next_event(s["now"]))

@app.get("/api/state")
def state(): return full_state()

class OrderReq(BaseModel):
    side: str                       # buy | sell
    lots: float
    type: str = "market"            # market | limit | stop
    price: Optional[float] = None   # for pending orders
    sl: Optional[float] = None
    tp: Optional[float] = None
    source: str = "own"             # own | claude | hotkey  (decision memory)
    why: str = ""                   # your reason, optional
    tf: Optional[str] = None        # chart timeframe when you decided
    suggestion: str = ""            # Claude's suggestion text, when the idea came from a suggestion card

class ModReq(BaseModel):
    sl: Optional[float] = None
    tp: Optional[float] = None
    price: Optional[float] = None

class CloseReq(BaseModel):
    lots: Optional[float] = None    # omit = close everything (partial close if smaller)

@app.post("/api/order")
def order(r: OrderReq):
    w = cur()
    res = w.broker.place(r.side, r.lots, r.sl, r.tp, r.type, r.price)
    if isinstance(res, dict) and res.get("id"):
        w.memory.intent(res["id"], r.source, r.why, r.tf, r.suggestion); w.memory.scan(w.engine, w.broker, calendar)
    return res
@app.post("/api/position/{pid}/close")
def close_pos(pid: int, r: CloseReq = CloseReq()): return cur().broker.close_position(pid, r.lots)
@app.post("/api/position/{pid}/modify")
def mod_pos(pid: int, r: ModReq): return cur().broker.modify_position(pid, r.sl, r.tp)
@app.post("/api/pending/{oid}/modify")
def mod_pending(oid: int, r: ModReq): return cur().broker.modify_pending(oid, r.price, r.sl, r.tp)
@app.delete("/api/pending/{oid}")
def cancel_pending(oid: int): return cur().broker.cancel_pending(oid)
@app.post("/api/close_all")
def close_all(): return cur().broker.close_all()
class SettingsReq(BaseModel):
    settings: dict
    reset: bool = False

@app.get("/api/settings")
def get_settings(): return cur().manager.describe()
@app.post("/api/settings")
def set_settings(r: SettingsReq): return cur().manager.apply(r.settings, r.reset)

@app.get("/api/news")
def news(limit: int = 400):
    """Released events (full details) and the next upcoming ones (no actual/previous). Never returns the future."""
    w = cur(); now = int(w.engine.t)
    n = w.rules.cfg["news"]
    # shaded zone per impact (minutes before/after the event): the reduced-leverage window for high, the spread window for medium/low
    zones = {k: [n[k]["leverage_minutes_before"] or n[k]["spread_minutes_before"], n[k]["leverage_minutes_after"] or n[k]["spread_minutes_after"]] for k in ("high", "medium", "low")}
    return {"released": calendar.released(now, limit), "upcoming": calendar.upcoming(now, horizon_days=21, limit=80), "now": now, "total": len(calendar.df), "zones": zones}

class ImportReq(BaseModel):
    csv: str

@app.post("/api/news/import")
def news_import(r: ImportReq):
    n, warn = calendar.import_csv(r.csv); tabs.apply_news()
    return {"imported": n, "warnings": warn, "total": len(calendar.df)}

@app.get("/api/news/template", response_class=PlainTextResponse)
def news_template(): return TEMPLATE

# ---------------------------------------------------------------- journal / statistics / sessions
def journal_rows():
    w = cur(); broker, journal = w.broker, w.journal
    rows = []
    for p in broker.positions.values():
        rows.append({"ticket": p["id"], "status": "open", "side": p["side"], "lots": p["lots"], "open_time": p["open_time"], "open_price": p["open_price"],
                     "close_time": None, "close_price": None, "sl0": p.get("sl0"), "tp0": p.get("tp0"), "net": None, "r": None, "reason": "",
                     "note": journal.note(p["id"]), "shot": journal.has_shot(p["id"])})
    for c in reversed(broker.closed[-500:]):
        rows.append({"ticket": c["ticket"], "status": "closed", "side": c["side"], "lots": c["lots"], "open_time": c["open_time"], "open_price": c["open_price"],
                     "close_time": c["close_time"], "close_price": c["close_price"], "sl0": c.get("sl0"), "tp0": c.get("tp0"), "net": c["net"], "r": c.get("r"),
                     "reason": c["reason"], "note": journal.note(c["ticket"]), "shot": journal.has_shot(c["ticket"])})
    return rows

@app.get("/api/journal")
def get_journal(): return journal_rows()

class NoteReq(BaseModel): text: str
class ShotReq(BaseModel): data: str

@app.post("/api/journal/{ticket}/note")
def set_note(ticket: int, r: NoteReq): cur().journal.set_note(ticket, r.text); return {"ok": True}

@app.post("/api/journal/{ticket}/shot")
def set_shot(ticket: int, r: ShotReq): cur().journal.save_shot(ticket, r.data); return {"ok": True}

@app.get("/api/journal/{ticket}/shot")
def get_shot(ticket: int):
    journal = cur().journal
    if not journal.has_shot(ticket): raise HTTPException(404, "no screenshot")
    return FileResponse(journal.shot_path(ticket), media_type="image/jpeg")

@app.get("/api/journal.csv")
def journal_csv():
    import csv, io
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["ticket", "status", "side", "lots", "open_time_utc", "open_price", "close_time_utc", "close_price", "initial_sl", "initial_tp", "net_pl", "r_multiple", "close_reason", "note"])
    fmt = lambda t: "" if t is None else pd.Timestamp(int(t), unit="s").strftime("%Y-%m-%d %H:%M:%S")
    for r in journal_rows():
        w.writerow([r["ticket"], r["status"], r["side"], r["lots"], fmt(r["open_time"]), r["open_price"], fmt(r["close_time"]), r["close_price"],
                    r["sl0"], r["tp0"], r["net"], r["r"], r["reason"], r["note"]])
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=goldsim_journal.csv"})

@app.get("/api/stats")
def stats(zone: str = "UTC (Exness server)", scope: str = "all"):
    if zone not in DISPLAY_ZONES: raise HTTPException(400, "unknown time zone")
    w = cur(); engine, broker = w.engine, w.broker
    if engine.started: broker.snapshot()                # bring the clock and equity sample up to date
    if scope == "all":                                  # whole account history: curve = balance after each closed trade
        rows = broker.closed; curve = [(i + 1, c["balance_after"], c["balance_after"]) for i, c in enumerate(rows)]; start = broker.start_balance
    else:                                               # this session only
        rows = [c for c in broker.closed if c.get("sess") == broker.session]; curve = broker.equity_curve
        prev = [c for c in broker.closed if c.get("sess") != broker.session]; start = prev[-1]["balance_after"] if prev else broker.start_balance
    s = compute_stats(rows, curve, start, DISPLAY_ZONES[zone])
    if s.get("profit_factor") == float("inf"): s["profit_factor"] = "∞"      # JSON cannot carry infinity
    return s

class DrawReq(BaseModel): drawings: list = []

@app.get("/api/drawings")
def drawings_get():
    """Your chart drawings live on disk too (not only in the browser), so they survive a different browser / port / cleared cache."""
    return {"drawings": cur().drawings()}

@app.post("/api/drawings")
def drawings_set(r: DrawReq):
    cur().save_drawings(r.drawings); return {"ok": True, "n": len(r.drawings)}

class SaveReq(BaseModel):
    name: str
    drawings: list = []
    ui: dict = {}

class LoadReq(BaseModel):
    name: str
    mode: str = "continue"          # continue | restart (replay the same day again from its start)

@app.get("/api/sessions")
def sessions(): return cur().journal.list_sessions()

@app.post("/api/session/save")
def session_save(r: SaveReq):
    w = cur(); engine, broker = w.engine, w.broker
    if not engine.started: raise HTTPException(400, "Start a replay before saving")
    if getattr(engine, "live", False): raise HTTPException(400, "Live mode is saved automatically. Named sessions are for replay mode.")
    broker.snapshot()
    return w.journal.save_session(r.name, engine, broker, w.manager.settings, r.drawings, r.ui)

@app.post("/api/session/load")
def session_load(r: LoadReq):
    w = cur()
    st = w.journal.load_session(r.name)
    w.close_everything()
    if w.engine is not w.replay_engine: w.use_engine(w.replay_engine)
    w.manager.apply(st["settings"], reset=False)        # account type, leverage, spread mode ... as saved
    if r.mode == "restart":                             # same day again; YOUR ACCOUNT (balance + history) carries on
        w.engine.start(st["engine"]["start_t"]); w.broker.new_session(); w.journal.reset()
    else:                                               # carry on exactly where it stopped (paused)
        e = st["engine"]; w.engine.restore(e["t"], e["speed"], e["start_t"]); w.broker.from_state(st["broker"]); w.journal.adopt(r.name, st)
    return {"mode": r.mode, "drawings": st.get("drawings"), "ui": st.get("ui"), "state": full_state()}

@app.delete("/api/session/{name}")
def session_delete(name: str): cur().journal.delete_session(name); return {"ok": True}

@app.get("/api/closed")
def closed(): return cur().broker.closed[-500:][::-1]

@app.get("/api/candles")
def candles(tf: str = "M1", count: int = 1000):
    if tf not in TF_SECONDS: raise HTTPException(400, "unknown timeframe")
    return cur().engine.candles(tf, min(count, 5000))

@app.post("/api/pause")
def pause(): cur().engine.pause(); return full_state()
@app.post("/api/resume")
def resume(): cur().engine.resume(); return full_state()
@app.post("/api/speed")
def speed(r: SpeedReq): cur().engine.set_speed(r.speed); return full_state()
@app.post("/api/jump")
def jump(r: JumpReq):
    if r.seconds <= 0: raise HTTPException(400, "can only jump forward")
    cur().engine.jump(r.seconds); return full_state()
def move_clock(target):
    """Move the replay clock of the CURRENT session to any moment. Back: trades/orders opened after it are removed; closed trades stay
    in the history (their money stays in the balance). Forward: SL/TP fill on the way, exactly as if you had waited."""
    w = cur(); engine, broker = w.engine, w.broker
    if getattr(engine, "live", False): raise HTTPException(400, "live mode cannot move in time")
    if not engine.started: raise HTTPException(400, "Press Start first")
    engine.quote()
    if target < engine.t: engine.rewind(engine.t - target); broker.rewind_to(engine.t)
    else: engine.jump(target - engine.t)
    w.ledger.save(broker); w.do_autosave(); return full_state()

@app.post("/api/rewind")
def rewind(r: JumpReq):
    if r.seconds <= 0: raise HTTPException(400, "give a positive number of seconds to go back")
    return move_clock(cur().engine.t - r.seconds)

@app.post("/api/goto")
def goto(r: StartReq):
    """Jump to a date/time inside this session (no new session, nothing is closed)."""
    if r.zone not in DISPLAY_ZONES: raise HTTPException(400, "unknown time zone")
    ts = int(from_display(pd.Timestamp(r.time), r.zone).timestamp())
    engine = cur().engine
    if not (engine.data_start <= ts <= engine.data_end):
        raise HTTPException(400, f"Pick a time between {pd.Timestamp(engine.data_start, unit='s')} and {pd.Timestamp(engine.data_end, unit='s')} (UTC)")
    return move_clock(ts)

class AskReq(BaseModel):
    question: str
    history: list = []
    ui: dict = {}
    drawings: list = []
    chip: bool = False                 # a quick-question button: answers only, never trades

@app.get("/api/ai/status")
def ai_status(force: bool = False): return assistant.status(force)

@app.post("/api/ai/ask")
def ai_ask(r: AskReq):
    """Ask Claude about what the platform shows right now. The snapshot comes from the replay engine, so it contains no future prices.
    If you told Claude to trade and the 🤖 switch allows it, the actions in its answer are carried out on the practice account."""
    w = cur()
    q, st, snap, as_of = ai_prepare(w, r)
    try: ans = assistant.ask(q[:4000], r.history, snap)
    except Exception as e: raise HTTPException(502, str(e))
    return ai_finish(w, r, q, ans, snap, st, as_of)

def ai_prepare(w, r):
    engine = w.engine
    if not engine.started: raise HTTPException(400, "Press Start first, then ask.")
    q = r.question.strip()
    if not q: raise HTTPException(400, "Type a question.")
    st = agent.load_settings()
    with api_lock:                     # only the snapshot needs the engine; waiting for Claude happens without the lock
        snap = assistant.snapshot(engine, w.broker, calendar, r.ui, r.drawings, w.journal.notes, w.memory, st)
        _, bid0, ask0 = engine.quote(); as_of = {"time": int(engine.t), "bid": bid0, "ask": ask0}
    return q, st, snap, as_of

def ai_finish(w, r, q, ans, snap, st, as_of):
    acts = agent.parse(ans); out = {"answer": agent.strip(ans) if acts else ans, "snapshot_chars": len(snap), "mode": st["mode"], "as_of": as_of}
    if acts:
        if r.chip: out["actions_blocked"] = "Quick buttons never trade. Type or say what you want Claude to do."
        elif st["mode"] == "off": out["actions_blocked"] = "Claude trading is off (🤖). Nothing was done."
        elif st["mode"] == "confirm": out["actions_pending"] = [{"action": a, "text": agent.describe(a)} for a in acts]
        else: out["actions_done"] = run_actions(w, acts, q, ans, (r.ui or {}).get("tf"), st)
    return out

@app.post("/api/ai/ask_stream")
def ai_ask_stream(r: AskReq):
    """Same as /api/ai/ask, but the answer is sent while Claude writes it: lines of JSON {"t":"delta","text":..}, then {"t":"done",...} (or {"t":"error"})."""
    w = cur()                                           # the answer (and any action in it) stays with the tab that asked
    q, st, snap, as_of = ai_prepare(w, r)
    def gen():
        parts = []
        try:
            for piece in assistant.call_stream(assistant.SYSTEM, assistant._prompt(q[:4000], r.history, snap)):
                parts.append(piece); yield json.dumps({"t": "delta", "text": piece}) + "\n"
            out = ai_finish(w, r, q, "".join(parts).strip(), snap, st, as_of)
            yield json.dumps({"t": "done", **out}) + "\n"
        except HTTPException as e: yield json.dumps({"t": "error", "message": e.detail}) + "\n"
        except Exception as e: yield json.dumps({"t": "error", "message": str(e)[:400]}) + "\n"
    return StreamingResponse(gen(), media_type="application/x-ndjson", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

def run_actions(w, acts, why, answer, tf, st):
    with api_lock:
        if not w.engine.started: raise HTTPException(400, "Press Start first.")
        res = agent.execute(acts, w.broker, st["max_lots"], w.memory, why, answer, tf)
        try: w.memory.scan(w.engine, w.broker, calendar); w.do_autosave()
        except Exception as ex: print("after actions:", ex)
    return res

class ActReq(BaseModel):
    actions: list
    question: str = ""
    answer: str = ""
    tf: Optional[str] = None

@app.post("/api/ai/act")
def ai_act(r: ActReq):
    """'Do it' in confirm mode: carry out actions Claude proposed (still limited by the 🤖 settings)."""
    st = agent.load_settings()
    if st["mode"] == "off": raise HTTPException(400, "Claude trading is off. Switch it on with 🤖 first.")
    return {"actions_done": run_actions(cur(), r.actions, r.question, r.answer, r.tf, st)}

class TradingSet(BaseModel):
    mode: Optional[str] = None
    max_lots: Optional[float] = None

@app.get("/api/ai/trading")
def ai_trading(): return agent.load_settings()

@app.post("/api/ai/trading")
def ai_trading_set(r: TradingSet):
    try: return agent.save_settings({k: v for k, v in r.model_dump().items() if v is not None})
    except ValueError as e: raise HTTPException(400, str(e))

@app.get("/api/ai/memory")
def ai_memory():
    """What Claude remembers: the same summary it gets with every question, plus the records (none from later simulated dates)."""
    w = cur(); engine, broker, memory = w.engine, w.broker, w.memory
    with api_lock:
        now = int(engine.t) if engine.started else 2**62
        memory.scan(engine, broker, calendar) if engine.started else None
        recs = sorted([r for r in memory.decisions.values() if r.get("closed") and r["close_time"] <= now], key=lambda r: r["close_time"])
        return {"auto_lessons": memory.data.get("auto_lessons", True), "summary": memory.summary(now), "count": len(memory.decisions),
                "decisions": recs[-50:], "waiting_for_lesson": len(memory.pending_lessons(now))}

class MemSet(BaseModel):
    auto_lessons: bool

@app.post("/api/ai/memory/settings")
def ai_memory_settings(r: MemSet):
    memory = cur().memory
    memory.data["auto_lessons"] = r.auto_lessons; memory.save(); return {"auto_lessons": r.auto_lessons}

@app.get("/api/data")
def data_info(): return {**data_status, "data_end": data.data_end}

@app.post("/api/ai/update_data")           # under /api/ai/ so it does not hold the engine lock while MT5 is read
def data_update_now(): return update_data()

@app.post("/api/jump_news")
def jump_news():
    t = cur().engine.jump_to_next_news()
    if t is None: raise HTTPException(404, "No further high/medium news events in the calendar")
    return full_state()

if Path("web").exists():                       # the browser UI (Phase 3)
    app.mount("/", StaticFiles(directory="web", html=True), name="web")
