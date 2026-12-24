"""Session tabs: each keeps its own clock, money, trades and drawings; all keep running; everything survives a restart."""
import json, shutil
from pathlib import Path
import pandas as pd
import pytest
from goldsim.replay import ReplayEngine
from goldsim.news import NewsCalendar
from goldsim.workspaces import Workspaces, WorkspaceError


@pytest.fixture(scope="module")
def market():
    return ReplayEngine(), NewsCalendar()


@pytest.fixture
def make(market, tmp_path):
    cfg = tmp_path / "config"; cfg.mkdir()
    for f in ("account.json", "account_types.json", "rules.json"): shutil.copy(Path("config") / f, cfg / f)
    (cfg / "user_settings.json").write_text(json.dumps({"balance": 1000, "slippage": "off"}), encoding="utf8")
    return lambda: Workspaces(market[0], market[1], tmp_path / "data", cfg)


def start(w, when):
    w.engine.start(int(pd.Timestamp(when).timestamp())); w.broker.new_session()


def test_two_tabs_are_independent_and_both_keep_running(make):
    tabs = make(); a = tabs.get("main"); b = tabs.create("Second", 500)
    start(a, "2026-05-12 12:00"); start(b, "2026-03-18 14:00")
    a.broker.place("buy", 0.01)
    assert len(a.broker.positions) == 1 and not b.broker.positions
    assert a.broker.balance == 1000 and b.broker.balance == 500
    t = b.engine.t; b.engine.jump(600)
    assert b.engine.t == t + 600 and abs(a.engine.t - pd.Timestamp("2026-05-12 12:00").timestamp()) < 30
    b.broker.place("sell", 0.02); b.broker.close_all()
    assert len(b.broker.closed) == 1 and not a.broker.closed and len(a.broker.positions) == 1
    assert a.engine.m1 is b.engine.m1                       # one copy of the price data


def test_tabs_survive_a_restart(make):
    tabs = make(); a = tabs.get("main"); b = tabs.create("Second", 500)
    start(a, "2026-05-12 12:00"); start(b, "2026-03-18 14:00")
    b.broker.place("buy", 0.01); b.engine.pause(); b.do_autosave(); a.do_autosave()
    b.save_drawings([{"type": "hline"}]); b.save_view({"ui": {"tf": "H1"}, "chat": []})
    again = make()
    for w in again.all(): w.restore_autosave()
    r = again.get(b.id)
    assert r.name == "Second" and r.broker.balance == 500 and len(r.broker.positions) == 1 and not r.engine.running
    assert int(r.engine.t) == int(b.engine.t) and r.drawings() == [{"type": "hline"}] and r.view()["ui"]["tf"] == "H1"
    assert again.get("main").drawings() is None and not again.get("main").broker.positions


def test_a_new_tab_is_blank(make):
    tabs = make(); a = tabs.get("main"); start(a, "2026-05-12 12:00")
    a.manager.apply({"leverage": 500}, reset=False); a.save_drawings([{"type": "hline"}]); a.save_view({"ui": {"tf": "H1"}, "chat": []})
    a.broker.place("buy", 0.01); a.journal.set_note(100001, "mine"); a.journal.save_session("main only", a.engine, a.broker, a.manager.settings, [])
    b = tabs.create()
    assert b.manager.settings["leverage"] == 200 and b.drawings() is None and b.view() == {}
    assert not b.broker.positions and not b.broker.closed and not b.memory.decisions and not b.journal.notes
    assert b.journal.list_sessions() == [] and [s["name"] for s in a.journal.list_sessions()] == ["main only"]


def test_closing_keeps_the_files_and_main_stays(make, tmp_path):
    tabs = make(); b = tabs.create("Gone")
    with pytest.raises(WorkspaceError): tabs.close("main")
    tabs.close(b.id)
    with pytest.raises(WorkspaceError): tabs.get(b.id)
    assert list((tmp_path / "data" / "workspaces" / "_closed").glob(b.id + "-*/account/ledger.json"))
    assert tabs.create().id != b.id and [w.id for w in make().all()][0] == "main"


def test_tab_limit_and_new_data_reaches_every_tab(make, market):
    tabs = make()
    for _ in range(7): tabs.create()
    with pytest.raises(WorkspaceError): tabs.create()
    tabs.data_reloaded("2026-12-21 10:01")
    assert all(w.engine.m1 is market[0].m1 and w.engine.events for w in tabs.all())
