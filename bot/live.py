"""Live paper run. Called every 15 minutes in market hours by GitHub Actions.

Each run downloads today's 5-minute bars, steps every strategy's paper account through the bars
completed since the last run, and saves state/accounts.json, results/trades.csv and README.md.

Honesty rules: a signal on an older bar is only filled at the LATEST price (what you could have
done when the run happened). Stops/targets are checked on every bar, like orders resting at a broker.
No real orders exist anywhere in this code.

    python -m bot.live            # normal run (does nothing outside market hours)
    python -m bot.live --force    # run anyway (testing)
"""
import argparse
import csv
import datetime
import json
import os

from . import core, data

ROOT = data.ROOT
STATE = os.path.join(ROOT, "state", "accounts.json")


def complete_bars(day, now):
    cut = (now - datetime.timedelta(minutes=5)).strftime("%H:%M")
    return {s: [b for b in bars if b["t"] <= cut] for s, bars in day.items()}


def run(cfg, day, date, now, accts):
    day = complete_bars(day, now)
    day = {s: b for s, b in day.items() if b}
    if not day:
        return accts, []
    events = []
    nifty = day.get(data.NIFTY)
    day = {s: b for s, b in day.items() if s != data.NIFTY}
    if not day:
        return accts, []
    idx, times, inds = core.index_day(day)
    latest = {s: bars[-1]["c"] for s, bars in day.items()}
    for entry in cfg["strategies"]:
        n, stype, params = core.spec(entry)
        a = accts.setdefault(n, core.new_account(cfg["capital"]))
        if a["pos"] and a["day"] and a["day"] != date:  # left open by a missed run: close at entry (flat) and flag
            r0 = core.Runner(n, a, cfg, stype, params)
            events.append((n, r0._exit(a["day"], "15:15", a["pos"]["entry"], "closed next day (missed run, flat)")))
        r = core.Runner(n, a, cfg, stype, params)
        r.start_day(date)
        new = [t for t in times if a["last_t"] is None or t > a["last_t"]]
        for t in new:
            for e in r.step(date, t, day, inds, idx, live_latest=latest, nifty=nifty):
                events.append((n, e))
        if new:
            e = r.live_fill_pending(date, new[-1], latest)
            if e:
                events.append((n, e))
        if a["pos"] and now.strftime("%H:%M") >= "15:25":
            p = a["pos"]
            events.append((n, r._exit(date, day[p["sym"]][-1]["t"], latest[p["sym"]], "square-off (end of day)")))
    return accts, events


def write_outputs(cfg, accts, now):
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    rows = []
    for n, a in accts.items():
        for t in a["trades"]:
            rows.append({"strategy": n, **t})
    rows.sort(key=lambda r: (r["date"], r["out_t"]))
    keys = ["strategy", "date", "symbol", "qty", "in_t", "entry", "stop", "target", "out_t", "exit", "reason",
            "charges", "pnl", "r", "why"]
    with open(os.path.join(ROOT, "results", "trades.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k) for k in keys})

    cap = cfg["capital"]
    L = ["# Paper trader (NSE intraday) - PAPER ONLY, no real orders\n",
         f"Last update: {now.strftime('%Y-%m-%d %H:%M')} IST. Each strategy runs its own pretend ₹{cap:,} account. "
         "Prices: Yahoo Finance, free and possibly delayed.\n",
         "## Scoreboard since start\n",
         "| strategy | trades | win % | avg win ₹ | avg loss ₹ | net ₹ (after charges) | return % | profit factor | avg R | max drawdown ₹ | cash now ₹ |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for e in cfg["strategies"]:
        n = core.spec(e)[0]
        a = accts.get(n)
        if not a:
            continue
        s = core.stats(a["trades"], cap)
        if not s.get("trades"):
            L.append(f"| {n} | 0 | | | | | | | | | {a['cash']:.2f} |")
        else:
            L.append(f"| {n} | {s['trades']} | {s['win_rate']} | {s['avg_win']} | {s['avg_loss']} | {s['net']} | "
                     f"{s['return_pct']} | {s['profit_factor']} | {s['avg_r']} | {s['max_drawdown']} | {a['cash']:.2f} |")
    L.append("\n## Open positions\n")
    opened = [(n, a["pos"]) for n, a in accts.items() if a["pos"]]
    if not opened:
        L.append("None.")
    for n, p in opened:
        L.append(f"- **{n}**: {p['qty']} {p['sym']} @ {p['entry']:.2f} since {p['t']}, stop {p['stop']:.2f}, "
                 f"target {p['target']:.2f} - {p['why']}")
    today = now.strftime("%Y-%m-%d")
    L.append(f"\n## Today's closed trades ({today})\n")
    tt = [r for r in rows if r["date"] == today]
    if not tt:
        L.append("None yet.")
    for r in tt:
        L.append(f"- {r['strategy']}: {r['symbol']} {r['qty']} @ {r['entry']} -> {r['exit']} ({r['reason']}), "
                 f"P&L ₹{r['pnl']} after ₹{r['charges']} charges")
    L.append("\n## Strategies\n")
    for e in cfg["strategies"]:
        n, ty, pr = core.spec(e)
        L.append(f"- **{n}**: {core.PLAIN[ty]}" + (f" Settings: `{json.dumps(pr)}`" if pr else ""))
    L.append("\n## How to read this\n")
    L.append("- **Win %** alone misleads: with a 2:1 target you can lose 6 of 10 and still break even.")
    L.append("- **Profit factor** = money won / money lost. Above 1 means profitable after charges.")
    L.append("- **Avg R** = average result per trade as a multiple of what was risked.")
    L.append("- A strategy that doesn't clearly beat **random** after 50+ trades has no proven edge.")
    L.append("- Backtest: see `results/backtest.md`. Every trade: `results/trades.csv`.")
    wk = os.path.join(ROOT, "results", "weekly-live.md")
    if os.path.exists(wk):
        L = [open(wk).read(), "\n---\n"] + ["#" + L[0]] + L[1:]
    open(os.path.join(ROOT, "README.md"), "w").write("\n".join(L) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    cfg = json.load(open(os.path.join(ROOT, "config.json")))
    now = data.now_ist()
    hm = now.strftime("%H:%M")
    if not a.force and (now.weekday() >= 5 or not "09:20" <= hm <= "15:45"):
        print(f"Market closed ({now:%a %H:%M} IST). Nothing to do.")
        return
    date = now.strftime("%Y-%m-%d")
    allday = data.fetch(data.universe() + [data.NIFTY], "1d", "5m")
    day = allday.get(date)
    accts = json.load(open(STATE)) if os.path.exists(STATE) else {}
    if not day:
        print(f"No bars for {date} (holiday or data not ready).")
    else:
        accts, events = run(cfg, day, date, now, accts)
        for n, e in events:
            print(n, json.dumps(e, default=str))
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump(accts, open(STATE, "w"), indent=1)
    write_outputs(cfg, accts, now)


if __name__ == "__main__":
    main()
