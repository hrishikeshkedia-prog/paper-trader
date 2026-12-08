"""Offline test of the Friday rule on a tiny made-up market."""
import datetime
import os
import tempfile

from bot import weekly, weekly_live
from bot.swing import Market


def make_daily(n=400):
    d0 = datetime.date(2025, 1, 1)
    days = []
    d = d0
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d.isoformat())
        d += datetime.timedelta(days=1)
    out = {"^NSEI": [[x, 100 + k * 0.1] * 1 + [100 + k * 0.1, 100 + k * 0.1, 100 + k * 0.1, 0] for k, x in enumerate(days)]}
    out["^NSEI"] = [[x, 100 + k * .1, 100 + k * .1, 100 + k * .1, 100 + k * .1, 0] for k, x in enumerate(days)]
    for s, slope in (("MOTHERSON", 0.3), ("GROWW", -0.1), ("BEL", 0.5), ("SBIN", 0.2), ("UP", 1.0)):
        base = {"MOTHERSON": 150, "GROWW": 180, "BEL": 400, "SBIN": 1150, "UP": 100}[s]
        out[s] = [[x, base + k * slope * base / 400] * 1 + [0] * 0 for k, x in enumerate(days)]
        out[s] = [[x] + [base * (1 + k * slope / 400)] * 4 + [1000] for k, x in enumerate(days)]
    return out


def test_friday_sells_winners_pockets_half_keeps_losers():
    m = Market(make_daily())
    st = weekly_live.seed(m.dates[300])
    for h in st["hold"].values():
        h["entry"] = h["cost"] / h["qty"]
    i = len(m.dates) - 1
    evs = weekly.friday_step(m, i, st, {"buy": "momentum", "k": 5, "loser": "never", "regime": True})
    sold = {e["sym"] for e in evs if "sym" in e}
    assert "BEL" in sold or "MOTHERSON" in sold          # risers sold at +5%
    assert "GROWW" in st["hold"]                         # loser kept with loser=never
    assert st["pocket"] > 0
    for e in evs:
        if e.get("profit", 0) > 0:
            assert abs(e["paid"] - e["profit"] / 2) < 0.02


def test_simulate_runs_and_reports():
    m = Market(make_daily())
    r = weekly.simulate(m, {"buy": "momentum", "k": 3, "loser": "trend", "regime": False}, m.dates[270], m.dates[-1])
    assert r["final_value"] > 0 and r["xirr_pct"] == r["xirr_pct"]


def test_trailing_keeps_winner_then_sells_on_pullback():
    daily = make_daily(320)
    dates = [r[0] for r in daily["^NSEI"]]
    path = [100.0] * 300 + [106, 110, 115, 120, 118, 117, 112, 108, 108, 108, 108, 108, 108, 108, 108, 108, 108, 108, 108, 108]
    daily["UP"] = [[d] + [p] * 4 + [1000] for d, p in zip(dates, path)]
    m = Market(daily)
    st = {"cash": 0.0, "pocket": 0.0, "charges": 0.0,
          "hold": {"UP": {"qty": 10, "entry": 100.0, "i": 290, "cost": 1000.0}}}
    p = {"buy": "momentum", "k": 1, "loser": "trend", "regime": False, "exit": "trail", "trail": 0.05}
    assert weekly.friday_step(m, 300, st, p) == [] and "UP" in st["hold"]   # +6%: not sold, floor locked
    assert weekly.friday_step(m, 303, st, p) == [] and "UP" in st["hold"]   # 120: still rising
    evs = weekly.friday_step(m, 306, st, p)                                    # 112 <= max(105, 120*0.95=114)
    assert evs and evs[0]["kind"] == "trailing stop" and evs[0]["profit"] > 0
    assert abs(evs[0]["paid"] - evs[0]["profit"] / 2) < 0.02


def test_daily_close_floor_sells_midweek():
    daily = make_daily(320)
    dates = [r[0] for r in daily["^NSEI"]]
    path = [100.0] * 300 + [106, 110, 115, 120, 120, 113, 113] + [113] * 13
    daily["UP"] = [[d, p, p, p, p, 1000] for d, p in zip(dates, path)]
    m = Market(daily)
    st = {"cash": 0.0, "pocket": 0.0, "charges": 0.0,
          "hold": {"UP": {"qty": 10, "entry": 100.0, "i": 290, "date": dates[290], "cost": 1000.0,
                          "peak": 120.0, "floor": 114.0}}}
    assert weekly.daily_floor_check(m, 304, st, mode="close") == []        # 120 close: above floor
    evs = weekly.daily_floor_check(m, 305, st, mode="close")                # 113 close <= 114 floor
    assert evs and evs[0]["kind"] == "floor hit (daily)" and "UP" not in st["hold"]
    assert abs(evs[0]["sell_price"] - 113 * 0.999) < 0.01
