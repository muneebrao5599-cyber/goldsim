"""New price data is only ever added: history stays, the forming minute is skipped, the clock and trades stay put."""
import pandas as pd, pytest
from goldsim import updater
from goldsim.replay import ReplayEngine


def bars(times, price=3000.0):
    return pd.DataFrame({"time": pd.to_datetime(times), "open": price, "high": price + 1, "low": price - 1, "close": price, "volume": 5, "spread": 200})


def test_merge_adds_only_new_finished_bars():
    old = bars(["2026-12-11 18:21", "2026-12-11 18:22"], 3000)
    new = bars(["2026-12-11 18:22", "2026-12-11 18:23", "2026-12-13 23:00", "2026-12-13 23:01"], 3100)
    out, n = updater.merge(old, new, pd.Timestamp("2026-12-13 23:01:30"))
    assert n == 2 and list(out.time.dt.strftime("%d %H:%M")) == ["11 18:21", "11 18:22", "11 18:23", "13 23:00"]
    assert out.close.iloc[1] == 3000                                  # the saved bar is not rewritten
    with pytest.raises(RuntimeError): updater.merge(old, bars(["2026-12-20 10:00"]), pd.Timestamp("2026-12-21"))     # a hole: history not synced
    assert updater.merge(old, old, pd.Timestamp("2026-12-21"))[1] == 0


def test_update_lets_a_finished_replay_continue_after_the_weekend(tmp_path):
    fri = pd.date_range("2026-12-11 18:00", "2026-12-11 18:22", freq="min")
    bars(fri).to_parquet(tmp_path / "xauusd_m1_server.parquet", index=False); updater.build(tmp_path)
    clock = [0.0]; e = ReplayEngine(data_dir=tmp_path, clock=lambda: clock[0])
    e.start(int(fri[-1].timestamp())); clock[0] += 120; e.quote()
    assert e.finished and not e.running
    stopped = e.t
    monday = list(pd.date_range("2026-12-13 23:00", periods=30, freq="min"))
    res = updater.run(tmp_path, fetcher=lambda since: bars(monday, 3010), now=pd.Timestamp("2026-12-14 08:00"))
    assert res["added"] == 30
    e.reload()
    assert e.t == stopped and not e.finished                          # clock not moved by the reload
    e.resume(); clock[0] += 120; e.quote()                            # past the last Friday minute -> jumps to the reopen
    assert e.t >= monday[0].timestamp() and e.running
