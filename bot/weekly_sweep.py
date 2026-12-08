"""Test every combination of the Friday rule, with a luck check and an unseen check period.

    python -m bot.weekly_sweep     # writes results/weekly.md and results/weekly.json
"""
import itertools
import json
import os

from . import data, weekly
from .swing import Market

ROOT = data.ROOT
PICK = ("2010-01-01", "2019-12-31")
CHECK = ("2020-01-01", "2099-12-31")
LOSERS = ["never", "trend", "time13", "time26", "deep20", "trend+time26"]


def main():
    daily = data.load_cache(os.path.join(ROOT, "data", "daily.json.gz"))
    daily = {k: v for k, v in daily.items() if k not in ("MOTHERSON", "GROWW")}  # keep the research universe fixed
    m = Market(daily)
    real = [{"buy": b, "k": k, "loser": l, "regime": r}
            for b, k, l, r in itertools.product(["momentum", "dip"], [3, 5, 8], LOSERS, [False, True])]
    rnd = [{"buy": "random", "k": k, "loser": l, "regime": r, "seed": s}
           for s, k, l, r in itertools.product(range(4), [3, 5, 8], LOSERS, [False, True])]
    res = []
    for p in real + rnd:
        a = weekly.simulate(m, p, *PICK)
        res.append((p, a))
    real_r = sorted([x for x in res if x[0]["buy"] != "random"], key=lambda x: -x[1]["xirr_pct"])
    rnd_r = sorted([x for x in res if x[0]["buy"] == "random"], key=lambda x: -x[1]["xirr_pct"])
    luck = rnd_r[0][1]["xirr_pct"]
    bench_pick = weekly.nifty_sip(m, *PICK)
    bench_check = weekly.nifty_sip(m, *CHECK)
    top = real_r[:10]
    checks = [weekly.simulate(m, p, *CHECK) for p, _ in top]
    rchecks = [weekly.simulate(m, p, *CHECK) for p, _ in rnd_r[:3]]
    # your exact idea with no loser selling, at its best settings
    never = [x for x in real_r if x[0]["loser"] == "never"][:1]

    def lab(p):
        return f"buy={p['buy']}, max stocks={p['k']}, losers={p['loser']}, market switch={'on' if p['regime'] else 'off'}"

    def row(p, a, c):
        return (f"| {lab(p)} | {a['xirr_pct']} | {a['win_rate']} | {a['avg_loss_pct']} | {a['pocketed_per_year']} | {a['max_drawdown_pct']} | "
                f"{a['avg_stuck_pct']} | {c['xirr_pct']} | {c['win_rate']} | {c['pocketed_per_year']} | {c['max_drawdown_pct']} | {c['avg_stuck_pct']} |")

    hdr = ("| rule | 2010-19 yearly return % | win % | avg loss % | pocketed ₹/yr | worst fall % | money stuck in losers % | "
           "2020-26 yearly return % | win % | pocketed ₹/yr | worst fall % | stuck % |\n|---|---|---|---|---|---|---|---|---|---|---|---|")
    L = ["# Friday rule: sell at +5%, half the profit pocketed, hold or cut losers\n",
         f"Start ₹47,700 (your holdings' cost + ₹3,000) plus ₹1,000 a month. Ranked on {PICK[0]}..{PICK[1]}; checked once on 2020..today. "
         "Yearly return = XIRR (counts pocketed money as returned to you and every monthly top-up). Stocks: today's Nifty 50 list "
         "(survivorship bias: flatters stock-picking rules).\n",
         "## Benchmark: just buy the Nifty 50 index + ₹1,000 a month, never sell\n",
         f"- 2010-19: **{bench_pick['xirr_pct']}%** a year, worst fall {bench_pick['max_drawdown_pct']}%",
         f"- 2020-today: **{bench_check['xirr_pct']}%** a year, worst fall {bench_check['max_drawdown_pct']}%",
         f"- (the index used excludes dividends, so the real index fund did roughly 1% a year better)\n",
         f"## Luck bar: best random-stock version in 2010-19: **{luck}%** a year\n",
         "## Top 10 rules (ranked on 2010-19 only)\n", hdr] + [row(p, a, c) for (p, a), c in zip(top, checks)] + \
        ["\n## Best 3 random versions (what luck looks like)\n", hdr] + [row(p, a, c) for (p, a), c in zip(rnd_r[:3], rchecks)]
    if never:
        p, a = never[0]
        c = weekly.simulate(m, p, *CHECK)
        L += ["\n## Your rule with losers never sold (best settings)\n", hdr, row(p, a, c),
              f"\nOpen losing positions at the end of 2020-today: {', '.join(c['open_underwater']) or 'none'}"]
    L.append("\n**Money stuck in losers** = average share of your money sitting in stocks more than 10% below their buy price.")
    md = "\n".join(L)
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    open(os.path.join(ROOT, "results", "weekly.md"), "w").write(md)
    json.dump({"top": [[p, {k: v for k, v in a.items() if k != "trades"}] for p, a in top],
               "checks": [{k: v for k, v in c.items() if k != "trades"} for c in checks],
               "luck": luck, "bench": [bench_pick, bench_check]},
              open(os.path.join(ROOT, "results", "weekly.json"), "w"), indent=1)
    print(md)


if __name__ == "__main__":
    main()
