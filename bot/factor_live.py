"""Live paper portfolios for the Nifty 500 multi-factor rules (bot/factor.py), run every Friday with the
weekly bot. Each version starts with ₹50,000 cash and no stocks, and picks only from the Nifty 500.

  factor_monthly - re-score the Nifty 500 on the first Friday of each month, hold the top 10
  factor_trail   - same, plus a 15% trailing stop checked every Friday
  factor_weekly  - re-score every Friday (more trades, more charges)

Every report lists the exact orders the rules made that Friday and the current top-ranked stocks, so the
list can be checked by hand. PAPER ONLY - nothing here can place an order.
"""
import json
import os

import numpy as np

from . import data, factor
from .swing import INDEX

ROOT = data.ROOT
STATE = os.path.join(ROOT, "state", "factor.json")
OUT = os.path.join(ROOT, "results", "factor-live.md")
CAPITAL = 50000.0
VERSIONS = {
    "factor_monthly": {"rebalance": "monthly"},
    "factor_trail": {"rebalance": "monthly", "trail": 0.15},
    "factor_weekly": {"rebalance": "weekly", "buffer": 15},
}
LABEL = {"factor_monthly": "re-scored on the first Friday of each month, top 10 held, kept while in the top 20",
         "factor_trail": "like factor_monthly, plus a 15% trailing stop checked every Friday",
         "factor_weekly": "re-scored every Friday, top 10 held, kept while in the top 15"}


def started():
    return os.path.exists(STATE)


def params(name):
    return {**factor.DEFAULT, **VERSIONS[name]}


def fmt(x):
    return f"₹{x:,.0f}"


def run(m, i, state, universe):
    today = m.dates[i]
    events, ranked = {}, []
    for name in VERSIONS:
        st = state.setdefault(name, {"cash": CAPITAL, "hold": {}, "charges": 0.0, "started": today,
                                     "trades": [], "history": [], "last_reb": None})
        if st.get("last_run") == today:
            events[name] = []
            continue
        p = params(name)
        reb = p["rebalance"] == "weekly" or not st["last_reb"] or st["last_reb"][:7] != today[:7]
        ev, rk = factor.step(m, i, st, p, reb, universe)
        if reb:
            st["last_reb"] = today
            ranked = rk or ranked
        for e in ev:
            e["week"] = today
        st["trades"].extend(ev)
        st["history"].append({"date": today, "value": round(factor.equity(m, i, st), 2),
                              "nifty": float(m.c[INDEX][i]) if not np.isnan(m.c[INDEX][i]) else None})
        st["last_run"] = today
        events[name] = ev
    if not ranked:
        ranked = factor.scores(m, i, factor.DEFAULT, universe)
    return events, ranked


def report(m, i, state, events, ranked):
    today = m.dates[i]
    on = factor.regime_on(m, i)
    L = [f"# Nifty 500 factor versions - {today}\n",
         "PAPER ONLY - pretend money. Each version started with **₹50,000 cash and no stocks**, picks only from the "
         "Nifty 500, and follows fixed rules: score every stock on **momentum** (6- and 12-month rise, adjusted for "
         "how much the price swings) and **low volatility** (calm prices), skip thinly traded stocks and stocks below "
         "their 200-day average, hold the 10 best scores in equal amounts.\n",
         f"**Market switch:** {'ON - new buys allowed' if on else 'OFF - Nifty 50 below its 200-day average, no new buys'}.\n",
         "## Scoreboard\n",
         "| version | value now | gain since start | Nifty 50 same period | worst fall | closed trades | profitable | charges |",
         "|---|---|---|---|---|---|---|---|"]
    for name in VERSIONS:
        st = state[name]
        h = st["history"]
        val = factor.equity(m, i, st)
        n0 = next((x["nifty"] for x in h if x.get("nifty")), None)
        nv = m.c[INDEX][i]
        peak, fall = CAPITAL, 0.0
        for x in h:
            peak = max(peak, x["value"])
            fall = max(fall, (peak - x["value"]) / peak * 100)
        closed = [t for t in st["trades"] if "profit" in t]
        wins = sum(1 for t in closed if t["profit"] > 0)
        L.append(f"| {name} | {fmt(val)} | {(val / CAPITAL - 1) * 100:+.1f}% | "
                 f"{((nv / n0 - 1) * 100) if n0 else 0:+.1f}% | {fall:.1f}% | {len(closed)} | {wins} | {fmt(st['charges'])} |")
    L.append("\nWin rate is not the goal: good systems often win under half their trades and make money because "
             "winners are bigger than losers. Judge on gain vs the Nifty and the worst fall, over many weeks.")
    for name in VERSIONS:
        st = state[name]
        L.append(f"\n## {name} - {LABEL[name]}\n")
        L.append(f"### Orders the rules made on {today}\n")
        ev = events.get(name) or []
        if not ev:
            L.append("None this week" + (" (not a re-scoring week)." if VERSIONS[name]["rebalance"] == "monthly" else "."))
        for e in ev:
            if "bought" in e:
                L.append(f"- **BUY {e['qty']} {e['bought']}** at about ₹{e['price']:,.2f} = {fmt(e['qty'] * e['price'])}. Why: {e['why']}.")
            else:
                L.append(f"- **SELL {e['qty']} {e['sym']}** at about ₹{e['sell_price']:,.2f} (bought ₹{e['buy_price']:,.2f} on "
                         f"{e['buy']}): {e['ret_pct']:+.1f}%, {fmt(e['profit'])}. Why: {e['why']}.")
        L.append("\n### Holdings\n\n| stock | qty | bought on | buy price | price now | change | value |\n|---|---|---|---|---|---|---|")
        for s, h in sorted(st["hold"].items()):
            now = factor._price(m, s, i) or h["entry"]
            L.append(f"| {s} | {h['qty']} | {h['date']} | {h['entry']:,.2f} | {now:,.2f} | {(now / h['entry'] - 1) * 100:+.1f}% | {fmt(h['qty'] * now)} |")
        L.append(f"| cash | | | | | | {fmt(st['cash'])} |\n| **total** | | | | | | **{fmt(factor.equity(m, i, st))}** |")
    if ranked:
        L += ["\n## Top 15 of the Nifty 500 by score this week\n",
              "| rank | stock | price | 6-month rise | 12-month rise | price swing a year | score |", "|---|---|---|---|---|---|---|"]
        for r in ranked[:15]:
            L.append(f"| {r['rank']} | {r['sym']} | {r['price']:,.2f} | {r['r6'] * 100:+.0f}% | {r['r12'] * 100:+.0f}% | "
                     f"{r['vol'] * 100:.0f}% | {r['score']:+.2f} |")
        L.append(f"\n{len(ranked)} stocks qualified this week.")
    return "\n".join(L)


def go(m, i, write=True):
    """Run (if not already run for this bar), save if write, and return the report."""
    universe = set(data.universe("universe500.txt"))
    state = json.load(open(STATE)) if started() else {}
    events, ranked = run(m, i, state, universe)
    md = report(m, i, state, events, ranked)
    if write:
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        json.dump(state, open(STATE, "w"), indent=1)
        open(OUT, "w").write(md)
    return md
