"""Offline tests with hand-built 5-minute bars."""
import datetime
import json
import os
import random

from bot import core, live

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, "config.json")))


def times():
    t = datetime.datetime(2026, 12, 8, 9, 15)
    out = []
    while t.strftime("%H:%M") < "15:30":
        out.append(t.strftime("%H:%M"))
        t += datetime.timedelta(minutes=5)
    return out


def flat_day(price=400.0, vol=1000):
    return [{"t": t, "o": price, "h": price + 0.5, "l": price - 0.5, "c": price, "v": vol} for t in times()]


def breakout_day(after="target"):
    bars = flat_day(400)
    # opening range 9:15-9:40: 399.5-401 (0.38% wide)
    for b in bars[:6]:
        b.update(h=401, l=399.5)
    i = [b["t"] for b in bars].index("10:00")
    for b in bars[i + 1:]:
        b.update(o=402, h=402.5, l=401.5, c=402)              # holds above the range afterwards
    bars[i].update(o=400.5, h=402.2, l=400.4, c=402, v=5000)  # breakout close above 401, 5x volume
    if after == "target":
        bars[i + 2].update(o=402.5, h=408, l=402.3, c=407.5)    # target = 402.08 + 2*(402.08-399.5) ~ 407.2
    elif after == "stop":
        bars[i + 2].update(o=401, h=401.2, l=399, c=399.2)
    return bars


def test_charges_small_order():
    c = core.leg_charges(400, "buy", CFG["charges"]) + core.leg_charges(400, "sell", CFG["charges"])
    assert 0 < c < 1.5  # intraday on ₹400 is well under ₹1.5


def test_orb_target_trade():
    acc = core.run_days([("2026-12-08", {"X": breakout_day("target")})], CFG, ["orb"])["orb"]
    tr = acc["trades"]
    assert len(tr) == 1 and tr[0]["reason"] == "target" and tr[0]["pnl"] > 0
    assert tr[0]["qty"] >= 1


def test_orb_stop_trade_loss_within_limit():
    acc = core.run_days([("2026-12-08", {"X": breakout_day("stop")})], CFG, ["orb"])["orb"]
    tr = acc["trades"][0]
    assert tr["reason"] == "stop" and tr["pnl"] < 0
    assert -tr["pnl"] <= CFG["max_loss_per_trade"] + 1  # small slippage tolerance


def test_square_off_when_nothing_hits():
    acc = core.run_days([("2026-12-08", {"X": breakout_day("none")})], CFG, ["orb"])["orb"]
    assert acc["trades"][0]["reason"].startswith("square-off")


def test_no_trade_on_flat_day_and_cash_unchanged():
    acc = core.run_days([("2026-12-08", {"X": flat_day()})], CFG, ["orb", "vwap_pullback", "mean_reversion"])
    for a in acc.values():
        assert a["trades"] == [] and a["cash"] == CFG["capital"]


def test_price_above_max_skipped():
    bars = breakout_day("target")
    for b in bars:
        for k in "ohlc":
            b[k] *= 3  # ~1200, above max_price 1000
    acc = core.run_days([("2026-12-08", {"X": bars})], CFG, ["orb"])["orb"]
    assert acc["trades"] == []


def test_daily_loss_limit_and_trade_cap_hold_on_noise():
    random.seed(1)
    day = {}
    for s in "ABCDEFGH":
        p = 300 + random.random() * 400
        bars = []
        for t in times():
            o = p
            p = p * (1 + random.gauss(0, 0.004))
            bars.append({"t": t, "o": o, "h": max(o, p) * 1.002, "l": min(o, p) * 0.998, "c": p, "v": random.randint(500, 5000)})
        day[s] = bars
    accts = core.run_days([("2026-12-08", day)], CFG)
    for n, a in accts.items():
        assert len(a["trades"]) <= CFG["max_trades_per_day"]
        net = sum(t["pnl"] for t in a["trades"])
        # can overshoot the daily limit by at most one trade's loss
        assert net > -(CFG["max_daily_loss"] + CFG["max_loss_per_trade"] + 2), n
        assert a["pos"] is None


def test_live_matches_rules_and_fills_at_latest():
    day = {"X": breakout_day("target")}
    accts = {}
    tz = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    # run at 10:12: bars up to 10:05 are complete; signal was on the 10:00 bar
    now = datetime.datetime(2026, 12, 8, 10, 12, tzinfo=tz)
    accts, ev = live.run(CFG, day, "2026-12-08", now, accts)
    p = accts["orb"]["pos"]
    assert p is not None and p["t"] == "10:05"  # filled at the latest complete bar, not the past
    now2 = datetime.datetime(2026, 12, 8, 10, 30, tzinfo=tz)
    accts, ev = live.run(CFG, day, "2026-12-08", now2, accts)
    assert accts["orb"]["pos"] is None and accts["orb"]["trades"][0]["reason"] == "target"


def test_no_broker_code():
    for f in os.listdir(os.path.join(ROOT, "bot")):
        if f.endswith(".py"):
            src = open(os.path.join(ROOT, "bot", f)).read().lower()
            for w in ("place_order", "kiteconnect", "dhanhq", "alpaca", "requests.post", "smartapi"):
                assert w not in src


def breakdown_day():
    bars = flat_day(400)
    for b in bars[:6]:
        b.update(h=400.5, l=399)
    i = [b["t"] for b in bars].index("10:00")
    for b in bars[i + 1:]:
        b.update(o=398, h=398.5, l=397.5, c=398)
    bars[i].update(o=399.5, h=399.6, l=397.8, c=398, v=5000)
    bars[i + 2].update(o=397.5, h=397.6, l=392, c=392.5)  # target ~ 398 - 2*(400.5-398)= 393
    return bars


def test_short_trade_profits_on_breakdown():
    e = {"name": "orb_s", "type": "orb", "params": {"side": "short"}}
    acc = core.run_days([("2026-12-08", {"X": breakdown_day()})], CFG, [e])["orb_s"]
    tr = acc["trades"][0]
    assert tr["side"] == "short" and tr["reason"] == "target" and tr["pnl"] > 0
    assert abs(acc["cash"] - (CFG["capital"] + tr["pnl"])) < 0.01


def test_market_filter_blocks_long_on_down_day():
    nifty = [{"t": b["t"], "o": 24000, "h": 24000, "l": 23900, "c": 23900, "v": 0} for b in flat_day()]
    e = {"name": "orb_f", "type": "orb", "params": {"mkt_filter": True}}
    acc = core.run_days([("2026-12-08", {"X": breakout_day("target"), "^NSEI": nifty})], CFG, [e])["orb_f"]
    assert acc["trades"] == []
