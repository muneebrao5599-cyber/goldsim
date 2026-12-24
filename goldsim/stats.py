"""Trading statistics from the closed-trade list and the sampled equity curve.

Every closed row counts as one trade (a partial close is its own row).  `net` = profit + commission + swap.
Max drawdown is measured on the equity curve, which is sampled about once per simulated minute plus at every
open/close, so a very fast spike inside a minute can be missed.
"""
import numpy as np
import pandas as pd

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _streak(flags):
    best = cur = 0
    for f in flags:
        cur = cur + 1 if f else 0
        best = max(best, cur)
    return best


def compute_stats(closed, equity_curve, start_balance, tz="UTC"):
    n = len(closed)
    out = {"trades": n, "start_balance": start_balance}
    eq = pd.DataFrame(equity_curve, columns=["t", "balance", "equity"]) if len(equity_curve) else pd.DataFrame(columns=["t", "balance", "equity"])
    out["equity_curve"] = [[int(r.t), float(r.equity)] for r in eq.itertuples()]
    # ---- drawdown (on equity)
    if len(eq):
        vals = np.concatenate([[start_balance], eq["equity"].to_numpy(dtype=float)])
        peak = np.maximum.accumulate(vals)
        dd = peak - vals
        out["max_drawdown"] = round(float(dd.max()), 2)
        out["max_drawdown_pct"] = round(float((dd / np.where(peak > 0, peak, 1)).max() * 100), 2)
    else:
        out["max_drawdown"] = out["max_drawdown_pct"] = 0.0
    if n == 0:
        out.update(wins=0, losses=0, win_rate=None, net_profit=0.0, profit_factor=None, avg_win=None, avg_loss=None,
                   risk_reward=None, expectancy=None, by_hour=[], by_weekday=[])
        return out
    d = pd.DataFrame(closed)
    net = d["net"].astype(float)
    wins, losses = net[net > 0], net[net < 0]
    gp, gl = float(wins.sum()), float(-losses.sum())
    out.update(
        wins=int(len(wins)), losses=int(len(losses)), breakeven=int((net == 0).sum()),
        win_rate=round(len(wins) / n * 100, 1), net_profit=round(float(net.sum()), 2),
        gross_profit=round(gp, 2), gross_loss=round(gl, 2),
        profit_factor=round(gp / gl, 2) if gl > 0 else (None if gp == 0 else float("inf")),
        avg_win=round(float(wins.mean()), 2) if len(wins) else None,
        avg_loss=round(float(losses.mean()), 2) if len(losses) else None,
        largest_win=round(float(net.max()), 2), largest_loss=round(float(net.min()), 2),
        expectancy=round(float(net.mean()), 2),
        max_consec_wins=_streak((net > 0).tolist()), max_consec_losses=_streak((net < 0).tolist()),
        avg_hold_minutes=round(float(((d["close_time"] - d["open_time"]) / 60).mean()), 1),
        commission=round(float(d["commission"].sum()), 2), swap=round(float(d["swap"].sum()), 2),
    )
    out["risk_reward"] = round(float(wins.mean() / -losses.mean()), 2) if len(wins) and len(losses) else None   # avg win / avg loss
    r = d["r"].dropna().astype(float) if "r" in d else pd.Series(dtype=float)
    out["avg_r"] = round(float(r.mean()), 2) if len(r) else None                                              # only trades that had an SL
    out["trades_with_sl"] = int(len(r))
    # ---- by entry hour / weekday, in the chosen display zone
    ot = pd.to_datetime(d["open_time"], unit="s", utc=True).dt.tz_convert(tz)
    d["hour"], d["wd"] = ot.dt.hour, ot.dt.dayofweek
    def bucket(col, keys):
        res = []
        for k in keys:
            g = d[d[col] == k]
            res.append({"key": int(k), "trades": int(len(g)), "net": round(float(g["net"].sum()), 2),
                        "win_rate": round(float((g["net"] > 0).mean() * 100), 1) if len(g) else None})
        return res
    out["by_hour"] = bucket("hour", range(24))
    out["by_weekday"] = [dict(b, name=WEEKDAYS[b["key"]]) for b in bucket("wd", range(7))]
    return out
