"""Live weekly paper portfolio - the Friday rule, run every Friday after the 15:30 close.

Starts from Mitesh's real holdings (at his average buy prices) + ₹3,000 cash, adds ₹1,000 each month,
and runs three versions side by side:
  friday_trend - losers are sold only when the price falls below its 200-day average
  friday_never - losers are never sold (the original idea)
  friday_trend_500 - like friday_trend, but chooses new buys from the Nifty 500 instead of the Nifty 50
Both: buy the strongest 6-month risers above their 200-day average, max 5 stocks, buy only while the
Nifty 50 is above its 200-day average, sell at +5% and pocket half the profit.
PAPER ONLY - nothing here can place an order.

    python -m bot.weekly_live            # acts only if today is a trading day that ends the week
    python -m bot.weekly_live --force
"""
import argparse
import datetime
import json
import os

from . import daily, data, weekly
from .swing import Market

ROOT = data.ROOT
STATE = os.path.join(ROOT, "state", "weekly.json")
OUT = os.path.join(ROOT, "results", "weekly-live.md")

START_HOLDINGS = {"MOTHERSON": (30, 156.30), "GROWW": (60, 180.475), "BEL": (15, 402.80), "SBIN": (20, 1156.10)}
START_CASH = 3000.0
MONTHLY = 1000.0
VERSIONS = {
    "friday_trend": {"buy": "momentum", "k": 5, "loser": "trend", "regime": True},
    "friday_never": {"buy": "momentum", "k": 5, "loser": "never", "regime": True},
    "friday_trend_500": {"buy": "momentum", "k": 5, "loser": "trend", "regime": True, "list": "universe500.txt"},
}
LABEL = {"friday_trend": "Nifty 50 list, losers cut below the 200-day average",
         "friday_never": "Nifty 50 list, losers never sold",
         "friday_trend_500": "Nifty 500 list, losers cut below the 200-day average"}


def params(name):
    p = dict(VERSIONS[name])
    p["universe"] = set(data.universe(p.pop("list", "universe.txt")))
    return p


def seed(today):
    return {"cash": START_CASH, "pocket": 0.0, "charges": 0.0, "started": today, "month": today[:7],
            "added": 0.0, "trades": [],
            "hold": {s: {"qty": q, "entry": px, "date": today, "cost": q * px} for s, (q, px) in START_HOLDINGS.items()}}


def px(m, s, i):
    import math
    v = float(m.c[s][i]) if s in m.c else float("nan")
    return None if math.isnan(v) else v


def run(m, i, state):
    today = m.dates[i]
    events = {}
    for name, p in VERSIONS.items():
        st = state.setdefault(name, seed(today))
        if today[:7] != st["month"]:
            st["month"] = today[:7]
            st["cash"] += MONTHLY
            st["added"] += MONTHLY
        evs = weekly.friday_step(m, i, st, params(name))
        for e in evs:
            e["week"] = today
        st["trades"].extend(evs)
        events[name] = evs
    return events


def report(m, i, state, events, write=True):
    today = m.dates[i]
    L = [f"# Weekly paper portfolio (Friday rule) - last run {today}\n",
         "PAPER ONLY. Started from your holdings at your average prices + ₹3,000; ₹1,000 added each month. "
         "Sell at +5% (half the profit pocketed); buy the strongest 6-month risers; max 5 stocks.\n"]
    for name, p in VERSIONS.items():
        st = state[name]
        val = {s: h["qty"] * (px(m, s, i) or h["entry"]) for s, h in st["hold"].items()}
        invested = sum(q * px for q, px in START_HOLDINGS.values()) + START_CASH + st["added"]
        total = st["cash"] + sum(val.values())
        closed = [t for t in st["trades"] if "profit" in t]
        wins = [t for t in closed if t["profit"] > 0]
        L.append(f"## {name} - {LABEL[name]}\n")
        L.append(f"- Money put in: ₹{invested:,.0f} | Value now: ₹{total:,.0f} | Pocketed so far: **₹{st['pocket']:,.0f}** | "
                 f"Total gain incl. pocketed: ₹{total + st['pocket'] - invested:,.0f} ({(total + st['pocket']) / invested * 100 - 100:+.1f}%)")
        L.append(f"- Closed trades: {len(closed)}, profitable: {len(wins)} | Cash: ₹{st['cash']:,.0f} | Charges paid: ₹{st['charges']:,.0f}")
        L.append("\n| stock | qty | bought | buy price | price now | change % |\n|---|---|---|---|---|---|")
        for s, h in sorted(st["hold"].items()):
            now = px(m, s, i)
            L.append(f"| {s} | {h['qty']} | {h.get('date', '')} | {h['entry']:.2f} | "
                     + (f"{now:.2f} | {(now / h['entry'] - 1) * 100:+.1f} |" if now else "no price today | |"))
        ev = events.get(name, [])
        L.append(f"\n**This week's actions ({today}):** " + ("none" if not ev else ""))
        for e in ev:
            if "bought" in e:
                L.append(f"- BUY {e['qty']} {e['bought']} @ ₹{e['price']}")
            else:
                L.append(f"- SELL {e['qty']} {e['sym']} @ ₹{e['sell_price']} ({e['kind']}, {e['ret_pct']:+.1f}%, profit ₹{e['profit']}, pocketed ₹{e['paid']})")
        L.append("")
    if write:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        open(OUT, "w").write("\n".join(L))
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry", action="store_true", help="download and show what would happen, save nothing")
    a = ap.parse_args()
    now = data.now_ist()
    if not (a.force or a.dry) and now.weekday() != 4:
        print("Not Friday - nothing to do.")
        return
    syms = sorted(set(data.universe()) | set(data.universe("universe500.txt")) | set(START_HOLDINGS))
    d = daily.fetch_daily(syms + ["^NSEI"], period="2y")
    m = Market(d)
    i = len(m.dates) - 1
    print(f"Downloaded {len(d)} symbols, last bar {m.dates[i]}")
    if a.dry:
        st = {}
        print(report(m, i, st, run(m, i, st), write=False))
        return
    if not a.force and not a.dry and m.dates[i] != now.strftime("%Y-%m-%d"):
        print(f"No price bar for today ({now:%Y-%m-%d}); market holiday or data not ready.")
        return
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    if any(st.get("last_run") == m.dates[i] for st in state.values()) and not a.force:
        print("Already ran for", m.dates[i])
        return
    events = run(m, i, state)
    for st in state.values():
        st["last_run"] = m.dates[i]
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump(state, open(STATE, "w"), indent=1)
    print(report(m, i, state, events))
    from . import live  # refresh the README so the weekly section shows up straight away
    cfg = json.load(open(os.path.join(ROOT, "config.json")))
    accts = json.load(open(live.STATE)) if os.path.exists(live.STATE) else {}
    live.write_outputs(cfg, accts, now)


if __name__ == "__main__":
    main()
