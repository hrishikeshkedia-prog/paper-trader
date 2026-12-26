"""Live weekly paper portfolio - the Friday rule, run every Friday at about 15:00-15:15 IST on LIVE prices,
before the 15:30 close (so the list could be acted on for real before the market shuts).

Starts from Mitesh's real holdings (at his average buy prices) + ₹3,000 cash, adds ₹1,000 each month,
and runs five versions side by side:
  friday_trend     - Nifty 50 list; losers sold only when the price falls below its 200-day average
  friday_never     - Nifty 50 list; losers never sold (the original idea)
  friday_trend_500 - like friday_trend, but chooses new buys from the Nifty 500
  friday_trailing  - like friday_trend, but a stock that reaches +5% is not sold: its floor is locked at
                     the higher of +5% and 5% under its best Friday close, and it is sold when it closes at/below that
  trailing_daily   - like friday_trailing, but the floor is checked after every trading day's close
All: buy the strongest 6-month risers above their 200-day average, max 5 stocks, buy only while the
Nifty 50 is above its 200-day average, sell at +5% and pocket half the profit.
Each run writes a report (results/reports/DATE.md) explaining every trade, the balances, the
comparison with the Nifty, and what sold stocks did after they were sold.
PAPER ONLY - nothing here can place an order.

    python -m bot.weekly_live                  # acts only on Fridays (with a price bar for today)
    python -m bot.weekly_live --start-if-new   # first-ever run on any day (no-op once started), else dry
    python -m bot.weekly_live --dry            # download and show, save nothing
"""
import argparse
import json
import math
import os

import numpy as np

from . import daily, data, factor_live, weekly
from .swing import INDEX, Market

ROOT = data.ROOT
STATE = os.path.join(ROOT, "state", "weekly.json")
OUT = os.path.join(ROOT, "results", "weekly-live.md")
REPORTS = os.path.join(ROOT, "results", "reports")

START_HOLDINGS = {"MOTHERSON": (30, 156.30), "GROWW": (60, 180.475), "BEL": (15, 402.80), "SBIN": (20, 1156.10)}
START_CASH = 3000.0
MONTHLY = 1000.0
VERSIONS = {
    "friday_trend": {"buy": "momentum", "k": 5, "loser": "trend", "regime": True},
    "friday_never": {"buy": "momentum", "k": 5, "loser": "never", "regime": True},
    "friday_trend_500": {"buy": "momentum", "k": 5, "loser": "trend", "regime": True, "list": "universe500.txt"},
    "friday_trailing": {"buy": "momentum", "k": 5, "loser": "trend", "regime": True, "exit": "trail", "trail": 0.05},
    "trailing_daily": {"buy": "momentum", "k": 5, "loser": "trend", "regime": True, "exit": "trail", "trail": 0.05,
                       "daily_floor": "close"},
}
LABEL = {"friday_trend": "Nifty 50 list, losers cut below the 200-day average",
         "friday_never": "Nifty 50 list, losers never sold",
         "friday_trend_500": "Nifty 500 list, losers cut below the 200-day average",
         "friday_trailing": "Nifty 50 list, winners NOT sold at +5% - a trailing floor locks the gain and lets them run; floor checked on Fridays",
         "trailing_daily": "same as friday_trailing, but the floor is checked EVERY trading day: sold if a day closes at/below it (buys still only on Fridays)"}


def params(name):
    p = dict(VERSIONS[name])
    p["universe"] = set(data.universe(p.pop("list", "universe.txt")))
    return p


def px(m, s, i):
    v = float(m.c[s][i]) if s in m.c else float("nan")
    return None if math.isnan(v) else v


def seed(today):
    return {"cash": START_CASH, "pocket": 0.0, "charges": 0.0, "started": today, "month": today[:7],
            "added": 0.0, "trades": [], "history": [],
            "hold": {s: {"qty": q, "entry": p, "date": today, "cost": q * p} for s, (q, p) in START_HOLDINGS.items()}}


def invested(st):
    return sum(q * p for q, p in START_HOLDINGS.values()) + START_CASH + st["added"]


def value(m, i, st):
    return st["cash"] + sum(h["qty"] * (px(m, s, i) or h["entry"]) for s, h in st["hold"].items())


def run(m, i, state, only=None):
    today = m.dates[i]
    events = {}
    for name in (only or VERSIONS):
        st = state.setdefault(name, seed(today))
        st.setdefault("history", [])
        added_now = 0.0
        if today[:7] != st["month"]:
            st["month"] = today[:7]
            st["cash"] += MONTHLY
            st["added"] += MONTHLY
            added_now = MONTHLY
        evs = []
        if VERSIONS[name].get("daily_floor"):
            evs += weekly.daily_floor_check(m, i, st, mode=VERSIONS[name]["daily_floor"])
        evs += weekly.friday_step(m, i, st, params(name))
        for e in evs:
            e["week"] = today
        st["trades"].extend(evs)
        st["history"].append({"date": today, "value": round(value(m, i, st), 2), "pocket": round(st["pocket"], 2),
                              "invested": round(invested(st), 2), "nifty": px(m, INDEX, i), "added": added_now})
        events[name] = evs
    return events


def fmt(x):
    return f"₹{x:,.0f}"


def _gain_pct(h):
    return (h["value"] + h["pocket"] - h["invested"]) / h["invested"] * 100


def comparison(m, i, state, today, write, count_week):
    """Head-to-head ranking + week-by-week table. Goes at the top of every Friday report."""
    import datetime as _dt
    L = ["## Head-to-head (since each version started)\n",
         "| rank | version | total gain % | pocketed | worst fall % | money stuck in losers % | profitable trades | weeks in 1st place |",
         "|---|---|---|---|---|---|---|---|"]
    rows = []
    for name in VERSIONS:
        st = state[name]
        inv, val = invested(st), value(m, i, st)
        g = (val + st["pocket"] - inv) / inv * 100
        hv = [x["value"] + x["pocket"] for x in st["history"]] or [val + st["pocket"]]
        peak, fall = hv[0], 0.0
        for v in hv:
            peak = max(peak, v)
            fall = max(fall, (peak - v) / peak * 100)
        stuck = (sum(h["qty"] * (px(m, s, i) or h["entry"]) for s, h in st["hold"].items()
                     if (px(m, s, i) or h["entry"]) < 0.9 * h["entry"]) / val * 100) if val else 0
        closed = [t for t in st["trades"] if "profit" in t]
        wr = f"{sum(1 for t in closed if t['profit'] > 0)}/{len(closed)}" if closed else "-"
        rows.append((g, name, st["pocket"], fall, stuck, wr))
    rows.sort(reverse=True)
    if write and count_week:
        state[rows[0][1]]["weeks_first"] = state[rows[0][1]].get("weeks_first", 0) + 1
    for r, (g, name, pk, fall, stuck, wr) in enumerate(rows, 1):
        L.append(f"| {r} | {name} | {g:+.1f}% | {fmt(pk)} | {fall:.1f} | {stuck:.0f} | {wr} | {state[name].get('weeks_first', 0)} |")
    L.append(f"\nLeader this week: **{rows[0][1]}**. Early weeks mean little - judge on many weeks, worst fall and money stuck, not just gain.")
    left = (_dt.date(2027, 3, 17) - _dt.date.fromisoformat(today)).days
    if left >= 0:
        L.append(f"\n**Final verdict on 17 March 2027** (the day after your boards): {left // 7} weeks to go.")
    L += ["\n### Week by week: total gain % (incl. pocketed)\n",
          "| week | " + " | ".join(VERSIONS) + " | Nifty 50 |", "|---|" + "---|" * (len(VERSIONS) + 1)]
    first = state[next(iter(VERSIONS))]["history"]
    n0 = next((x["nifty"] for x in first if x.get("nifty")), None)
    for dte in sorted({x["date"] for n in VERSIONS for x in state[n]["history"]}):
        cells = []
        for n in VERSIONS:
            h = next((x for x in state[n]["history"] if x["date"] == dte), None)
            cells.append(f"{_gain_pct(h):+.1f}%" if h else "")
        nv = next((x["nifty"] for n in VERSIONS for x in state[n]["history"] if x["date"] == dte and x.get("nifty")), None)
        cells.append(f"{(nv / n0 - 1) * 100:+.1f}%" if nv and n0 else "")
        L.append(f"| {dte} | " + " | ".join(cells) + " |")
    return L


def report(m, i, state, events, write=True, count_week=True, asof=None):
    today = m.dates[i]
    sm = m.sma(INDEX, 200)[i]
    nifty = px(m, INDEX, i)
    switch_on = not np.isnan(sm) and nifty > sm
    L = [f"# Weekly comparison of the {len(VERSIONS)} versions - {today}\n",
         f"Prices: live market prices taken at about {asof} IST, before the 15:30 close (Yahoo Finance, can lag a few minutes) - "
         "not the official closing price.\n" if asof else "",
         "PAPER ONLY - pretend money, no real orders. Rule: every Friday sell anything up 5%+ (half the profit is "
         "pocketed, half reinvested) - except friday_trailing, which lets winners run above a locked floor; deal with "
         "losers by the version's rule; buy the strongest 6-month risers into empty slots (max 5 stocks).\n",
         f"**Market switch:** Nifty 50 at {nifty:,.0f} vs its 200-day average {sm:,.0f} -> "
         + ("**ON** (new buys allowed)." if switch_on else "**OFF** (Nifty below its average, so no new buys this week; cash waits).") + "\n"]
    L += comparison(m, i, state, today, write, count_week)
    L += ["\n## Money details\n",
          "| version | money put in | value now | pocketed (total) | total gain incl. pocketed | this week | trades closed | profitable |",
          "|---|---|---|---|---|---|---|---|"]
    for name in VERSIONS:
        st = state[name]
        h = st["history"]
        inv, val = invested(st), value(m, i, st)
        gain = val + st["pocket"] - inv
        week = ""
        if len(h) >= 2:
            prev = h[-2]
            wk = (val + st["pocket"] - h[-1]["added"]) - (prev["value"] + prev["pocket"])
            week = f"{fmt(wk)} ({wk / (prev['value'] + prev['pocket']) * 100:+.1f}%)"
        closed = [t for t in st["trades"] if "profit" in t]
        wins = [t for t in closed if t["profit"] > 0]
        L.append(f"| {name} | {fmt(inv)} | {fmt(val)} | **{fmt(st['pocket'])}** | {fmt(gain)} ({gain / inv * 100:+.1f}%) | "
                 f"{week or 'first week'} | {len(closed)} | {len(wins)} |")
    first = state[next(iter(VERSIONS))]["history"][0]
    if first.get("nifty") and nifty:
        L.append(f"\nNifty 50 since start ({first['date']}): {(nifty / first['nifty'] - 1) * 100:+.1f}%.")
    for name in VERSIONS:
        st = state[name]
        L.append(f"\n## {name} - {LABEL[name]}\n")
        hist = st["history"]
        since = hist[-2]["date"] if len(hist) >= 2 else ""
        ev = [t for t in st["trades"] if t.get("week", "") > since]
        L.append(f"### Trades this week (up to {today})\n")
        if not ev:
            L.append("None." + ("" if switch_on else " (Market switch OFF: no buys.)"))
        for e in ev:
            if "bought" in e:
                L.append(f"- **BUY** {e['qty']} {e['bought']} @ ₹{e['price']:,} = {fmt(e['qty'] * e['price'])}. Why: {e['why']}.")
            else:
                L.append(f"- **SELL** {e['qty']} {e['sym']} @ ₹{e['sell_price']:,} (bought ₹{e['buy_price']:,} on {e['buy']}, "
                         f"held {e['weeks']:.0f} weeks): {e['ret_pct']:+.1f}%, profit {fmt(e['profit'])}, pocketed {fmt(e['paid'])}. "
                         f"Why: {e.get('why', e['kind'])}.")
        L.append("\n### Holdings and balance at the close\n")
        L.append("| stock | qty | bought on | buy price | price now | change | locked floor | value |\n|---|---|---|---|---|---|---|---|")
        for s, h in sorted(st["hold"].items()):
            now = px(m, s, i)
            fl = f"{h['floor']:,.2f}" if h.get("floor") else ""
            L.append(f"| {s} | {h['qty']} | {h.get('date', '')} | {h['entry']:,.2f} | "
                     + (f"{now:,.2f} | {(now / h['entry'] - 1) * 100:+.1f}% | {fl} | {fmt(h['qty'] * now)} |" if now
                        else f"no price | | {fl} | {fmt(h['qty'] * h['entry'])} |"))
        L.append(f"| cash | | | | | | | {fmt(st['cash'])} |")
        L.append(f"| **total** | | | | | | | **{fmt(value(m, i, st))}** |")
        L.append(f"\nPocketed so far: **{fmt(st['pocket'])}** | Charges paid so far: {fmt(st['charges'])}")
        sold = [t for t in st["trades"] if "profit" in t]
        if sold:
            L.append("\n### After the sale: profit missed or saved\n")
            L.append("| stock | sold on | sold at | price now | move since sale | on those shares |\n|---|---|---|---|---|---|")
            missed = 0.0
            for t in sold[-15:]:
                now = px(m, t["sym"], i)
                if not now:
                    continue
                diff = (now - t["sell_price"]) * t["qty"]
                missed += diff
                L.append(f"| {t['sym']} | {t['sell']} | {t['sell_price']:,.2f} | {now:,.2f} | {(now / t['sell_price'] - 1) * 100:+.1f}% | "
                         f"{'missed ' if diff > 0 else 'saved '}{fmt(abs(diff))} |")
            L.append(f"\nNet across these sales: {'missed' if missed > 0 else 'saved'} **{fmt(abs(missed))}** by selling instead of holding until today.")
    L.append("\n---\n**How to read:** *pocketed* = half of each winning trade's profit, taken out for you. *Total gain* counts "
             "pocketed money plus what's still invested, minus everything put in. *Worst fall* = the biggest drop from a "
             "high point so far. *Locked floor* (trailing version) = the price at which a winner gets sold. *Missed/saved* "
             "compares each sale with today's price.")
    md = "\n".join(L)
    if write:
        os.makedirs(REPORTS, exist_ok=True)
        open(os.path.join(REPORTS, f"{today}.md"), "w").write(md)
        open(OUT, "w").write(md)
    return md


def daily_checks(now):
    """Mon-Thu at about 15:00 IST: daily floor check on live prices for versions that use it. No buys."""
    if not os.path.exists(STATE) or now.weekday() >= 5:
        print("Nothing to check today.")
        return
    state = json.load(open(STATE))
    names = [n for n, p in VERSIONS.items() if p.get("daily_floor") and n in state]
    syms = sorted({s for n in names for s, h in state[n]["hold"].items() if h.get("floor")})
    if not syms:
        print("No locked floors to check today.")
        return
    m = Market(daily.fetch_daily(syms + ["^NSEI"], period="1mo"))
    i = len(m.dates) - 1
    if m.dates[i] != now.strftime("%Y-%m-%d"):
        print(f"No price bar for today ({now:%Y-%m-%d}).")
        return
    for n in names:
        st = state[n]
        if st.get("last_daily") == m.dates[i]:
            continue
        evs = weekly.daily_floor_check(m, i, st, mode=VERSIONS[n]["daily_floor"])
        st["trades"].extend(evs)
        st["last_daily"] = m.dates[i]
        for e in evs:
            print(n, "SELL", e["sym"], e["sell_price"], e["why"])
    json.dump(state, open(STATE, "w"), indent=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry", action="store_true", help="download and show what would happen, save nothing")
    ap.add_argument("--start-if-new", action="store_true", help="start on any day if never started, else dry")
    a = ap.parse_args()
    now = data.now_ist()
    started = os.path.exists(STATE)
    missing = []
    if a.start_if_new:
        if started:
            missing = [n for n in VERSIONS if n not in json.load(open(STATE))]
            a.dry = not missing
            a.force = bool(missing)
        else:
            a.force = True
    if not (a.force or a.dry) and now.weekday() != 4:
        daily_checks(now)
        return
    syms = sorted(set(data.universe()) | set(data.universe("universe500.txt")) | set(START_HOLDINGS))
    d = daily.fetch_daily(syms + ["^NSEI"], period="2y")
    m = Market(d)
    i = len(m.dates) - 1
    print(f"Downloaded {len(d)} symbols, last bar {m.dates[i]}")
    if a.dry:
        st = json.load(open(STATE)) if started else {}
        print(report(m, i, st, run(m, i, st), write=False, asof=now.strftime('%H:%M')))
        # Nifty 500 factor versions: start them the first time this runs after a code push, else just show
        print(factor_live.go(m, i, write=a.start_if_new and not factor_live.started()))
        return
    if not a.force and m.dates[i] != now.strftime("%Y-%m-%d"):
        print(f"No price bar for today ({now:%Y-%m-%d}); market holiday or data not ready.")
        return
    state = json.load(open(STATE)) if started else {}
    if missing:  # a newly added version: start just that one today
        events = run(m, i, state, only=missing)
    else:
        if any(st.get("last_run") == m.dates[i] for st in state.values()):
            print("Already ran for", m.dates[i])
            return
        events = run(m, i, state)
    for st in state.values():
        st["last_run"] = m.dates[i]
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump(state, open(STATE, "w"), indent=1)
    print(report(m, i, state, events, count_week=not missing, asof=now.strftime('%H:%M')))
    fmd = factor_live.go(m, i, write=True)
    for path in (os.path.join(REPORTS, f"{m.dates[i]}.md"), OUT):
        open(path, "a").write("\n\n---\n\n" + fmd)
    print(fmd)
    open(os.path.join(ROOT, "results", "LAST_REPORT"), "w").write(m.dates[i])
    from . import live  # refresh the README so the weekly section shows up straight away
    cfg = json.load(open(os.path.join(ROOT, "config.json")))
    accts = json.load(open(live.STATE)) if os.path.exists(live.STATE) else {}
    live.write_outputs(cfg, accts, now)


if __name__ == "__main__":
    main()
