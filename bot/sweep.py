"""Search every setting combination of every strategy - with a luck check.

1. Every combination is ranked on the PICK period (older 2/3 of days) only.
2. The same number of RANDOM strategies go through the identical search. The best random result
   shows how good pure luck looks after this many tries ("the luck bar").
3. Top picks are then run once on the CHECK period (newer 1/3) that played no part in ranking.

    python -m bot.sweep                    # uses data/bars-5m.json.gz, writes results/sweep.md + sweep.json
    python -m bot.sweep --workers 8
"""
import argparse
import itertools
import json
import multiprocessing as mp
import os

from . import backtest, core, data

ROOT = data.ROOT
SIDES = ["long", "short", "both"]
FILT = [False, True]


def grid():
    g = []
    for re_, mw, vm, rr, sd, f in itertools.product(["09:30", "09:45", "10:15"], [0.01, 0.015, 0.025],
                                                     [1.0, 1.3, 1.8], [1.0, 1.5, 2.0, 3.0], SIDES, FILT):
        g.append(("orb", {"range_end": re_, "max_width": mw, "vol_mult": vm, "rr": rr, "side": sd, "mkt_filter": f}))
    for mg, mr, rr, sd, f in itertools.product([0.003, 0.005, 0.01], [0.008, 0.012], [1.0, 1.5, 2.0, 3.0], SIDES, FILT):
        g.append(("vwap_pullback", {"min_gain": mg, "max_risk": mr, "rr": rr, "side": sd, "mkt_filter": f}))
    for r, d, tg, sd, f in itertools.product([20, 25, 30], [0.007, 0.01, 0.015], ["vwap", 1.0, 1.5], SIDES, FILT):
        g.append(("mean_reversion", {"rsi": r, "dist": d, "target": tg, "side": sd, "mkt_filter": f}))
    return g


def random_grid(n):
    base = list(itertools.product([0.004, 0.006, 0.01], [1.0, 1.5, 2.0, 3.0], SIDES, FILT))
    out = []
    seed = 0
    while len(out) < n:
        for sp, rr, sd, f in base:
            out.append(("random", {"stop_pct": sp, "rr": rr, "side": sd, "mkt_filter": f, "seed": seed}))
            if len(out) >= n:
                break
        seed += 1
    return out


_P = {}


def _init(pick, check, cfg):
    _P["pick"] = core.prepare(pick)
    _P["check"] = core.prepare(check)
    _P["cfg"] = cfg


def _run(job):
    k, (stype, params), period = job
    name = f"c{k}"
    acc = core.run_prepared(_P[period], _P["cfg"], [{"name": name, "type": stype, "params": params}])[name]
    return k, period, core.stats(acc["trades"], _P["cfg"]["capital"])


def label(stype, p):
    keys = [k for k in p if k not in ("seed",)]
    return stype + " " + ", ".join(f"{k}={p[k]}" for k in keys)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--min-trades", type=int, default=30)
    a = ap.parse_args()
    cfg0 = json.load(open(os.path.join(ROOT, "config.json")))
    cfg = backtest.scaled(cfg0, 50000)  # judge the rules without whole-share rounding at ₹1,000
    days = data.load_cache(os.path.join(ROOT, "data", "bars-5m.json.gz"))
    dates = sorted(days)[-60:]
    split = int(len(dates) * 2 / 3)
    pick = [(d, days[d]) for d in dates[:split]]
    check = [(d, days[d]) for d in dates[split:]]

    real = grid()
    rnd = random_grid(len(real))
    combos = real + rnd
    print(f"{len(real)} real combinations + {len(rnd)} random ones, pick {dates[0]}..{dates[split - 1]}, "
          f"check {dates[split]}..{dates[-1]}", flush=True)
    with mp.Pool(a.workers, _init, (pick, check, cfg)) as pool:
        res = pool.map(_run, [(k, c, "pick") for k, c in enumerate(combos)], chunksize=4)
        pick_stats = {k: s for k, _, s in res}

        def score(k):
            s = pick_stats[k]
            return s.get("avg_r") if s.get("trades", 0) >= a.min_trades and s.get("avg_r") is not None else -9

        real_ids = sorted(range(len(real)), key=score, reverse=True)
        rnd_ids = sorted(range(len(real), len(combos)), key=score, reverse=True)
        top = real_ids[:15]
        top_rnd = rnd_ids[:5]
        res2 = pool.map(_run, [(k, combos[k], "check") for k in top + top_rnd])
        check_stats = {k: s for k, _, s in res2}

    eligible_real = sum(1 for k in range(len(real)) if score(k) > -9)
    eligible_rnd = sum(1 for k in range(len(real), len(combos)) if score(k) > -9)
    luck_bar = score(rnd_ids[0])
    beats = [k for k in top if score(k) > luck_bar]
    profitable_pick = sum(1 for k in range(len(real)) if score(k) > 0)
    profitable_rnd = sum(1 for k in range(len(real), len(combos)) if score(k) > 0)

    def row(k):
        s, c = pick_stats[k], check_stats.get(k, {})
        f = lambda x, key: x.get(key, "") if x.get("trades") else ""
        return (f"| {label(*combos[k])} | {s.get('trades', 0)} | {f(s, 'win_rate')} | {f(s, 'avg_r')} | {f(s, 'profit_factor')} | "
                f"{f(s, 'return_pct')} | {c.get('trades', 0)} | {f(c, 'win_rate')} | {f(c, 'avg_r')} | {f(c, 'profit_factor')} | {f(c, 'return_pct')} |")

    hdr = ("| combination | pick trades | pick win % | pick avg R | pick PF | pick return % | check trades | check win % | "
           "check avg R | check PF | check return % |\n|---|---|---|---|---|---|---|---|---|---|---|")
    L = [f"# Strategy search ({len(real)} combinations, with luck check)\n",
         f"Data: {dates[0]} to {dates[-1]} (60 trading days, 5-minute bars, 50 Nifty stocks). "
         f"Pick period {dates[0]}..{dates[split - 1]}; check period {dates[split]}..{dates[-1]}. "
         f"Judged at ₹50,000 so whole-share rounding doesn't distort the rules; charges and 0.05% slippage included.\n",
         "## The answer in numbers\n",
         f"- Real combinations with {a.min_trades}+ trades in the pick period: {eligible_real}; "
         f"profitable there (avg R > 0): **{profitable_pick}**.",
         f"- Random combinations with {a.min_trades}+ trades: {eligible_rnd}; profitable there: **{profitable_rnd}**.",
         f"- **Luck bar** (best random avg R in the pick period): **{luck_bar:.3f}**.",
         f"- Real combinations in the top 15 that beat the luck bar: **{len(beats)}**.\n",
         "## Top 15 real combinations (ranked on the pick period only)\n", hdr] + [row(k) for k in top] + \
        ["\n## Top 5 random combinations (what luck looks like)\n", hdr] + [row(k) for k in top_rnd] + \
        ["\n**avg R** = average result per trade as a multiple of the amount risked. **PF** (profit factor) = money won / money lost; "
         "above 1 is profitable. A combination only counts as an edge if it beats the luck bar AND stays profitable in the check period.\n"]
    md = "\n".join(L)
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    open(os.path.join(ROOT, "results", "sweep.md"), "w").write(md)
    json.dump({"combos": [[c[0], c[1]] for c in combos], "pick": pick_stats, "check": check_stats,
               "top": top, "top_random": top_rnd, "luck_bar": luck_bar},
              open(os.path.join(ROOT, "results", "sweep.json"), "w"))
    print(md)


if __name__ == "__main__":
    main()
