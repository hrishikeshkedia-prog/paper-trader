"""Backtest the Nifty 500 factor rules on ~10+ years of daily prices and write results/factor-backtest.md.

    python -m bot.factor_backtest            # downloads Nifty 500 history from Yahoo (runs on GitHub Actions)
    python -m bot.factor_backtest --nifty50  # quick offline check on the saved Nifty 50 history

Big caveat, printed in the report: the stock list is TODAY's Nifty 500. Companies that collapsed or were
dropped from the index in past years are missing, so past results look better than reality ("survivorship
bias"). Treat the numbers as an upper bound and compare versions with each other, not with a promise.
"""
import argparse
import os

from . import daily, data, factor
from .swing import Market

ROOT = data.ROOT
OUT = os.path.join(ROOT, "results", "factor-backtest.md")
VARIANTS = {
    "factor_monthly": {},
    "factor_trail": {"trail": 0.15},
    "factor_weekly": {"rebalance": "weekly", "buffer": 15},
    "momentum_only": {"w_mom": 1.0, "w_lowvol": 0.0},
    "lowvol_heavy": {"w_mom": 0.35, "w_lowvol": 0.65},
    "cash_switch": {"regime": "cash"},
    "no_switch": {"regime": None},
    "top5": {"n": 5, "buffer": 10},
    "top15": {"n": 15, "buffer": 30},
}
WINDOWS = [("2015-01-01", "since 2015"), ("2019-01-01", "since 2019"), ("2023-01-01", "since 2023 (recent)")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nifty50", action="store_true")
    a = ap.parse_args()
    if a.nifty50:
        d, uni, label = data.load_cache(os.path.join(ROOT, "data", "daily.json.gz")), None, "Nifty 50 (saved history)"
    else:
        syms = data.universe("universe500.txt")
        d = daily.fetch_daily(syms + ["^NSEI"], period="max")
        uni, label = set(syms), f"Nifty 500 ({len(d) - 1} stocks with data)"
    m = Market(d)
    end = m.dates[-1]
    L = [f"# Nifty 500 factor rules - backtest to {end}\n",
         f"Stocks: {label}. Start money ₹50,000, no additions. Whole shares, Indian delivery charges, 0.1% slippage.\n",
         "**Read this first:** the list is today's index, so stocks that crashed out in past years are missing "
         "(survivorship bias). Past results are an upper bound, not a forecast. The Nifty 50 line is the price index "
         "(no dividends, about 1-1.5% a year less than an index fund really earned).\n"]
    best = {}
    for start, name in WINDOWS:
        nb = factor.index_buyhold(m, start, end)
        L += [f"## {name}\n", "| version | yearly growth (CAGR) | worst fall | trades | profitable trades | charges | ₹50k became |",
              "|---|---|---|---|---|---|---|",
              f"| Nifty 50 (hold) | {nb['cagr_pct']:.1f}% | {nb['max_drawdown_pct']:.1f}% | - | - | - | ₹{nb['final']:,.0f} |"]
        for v, p in VARIANTS.items():
            r = factor.simulate(m, p, start, end, universe=uni)
            best.setdefault(v, {})[start] = r
            L.append(f"| {v} | {r['cagr_pct']:.1f}% | {r['max_drawdown_pct']:.1f}% | {r['trades']} | {r['win_rate']}% | "
                     f"₹{r['charges']:,.0f} | ₹{r['final']:,.0f} |")
        L.append("")
    s0 = WINDOWS[0][0]
    nb = factor.index_buyhold(m, s0, end)
    years = sorted(nb["yearly"])
    L += ["## Year by year (since 2015)\n", "| year | Nifty 50 | " + " | ".join(VARIANTS) + " |",
          "|---|---|" + "---|" * len(VARIANTS)]
    for y in years:
        L.append(f"| {y} | {nb['yearly'][y]:+.1f}% | " + " | ".join(f"{best[v][s0]['yearly'].get(y, 0):+.1f}%" for v in VARIANTS) + " |")
    beat = {v: sum(1 for y in years if best[v][s0]["yearly"].get(y, 0) > nb["yearly"][y]) for v in VARIANTS}
    L += ["\n## Years beating the Nifty 50\n"] + [f"- {v}: {beat[v]} of {len(years)}" for v in VARIANTS]
    L.append("\nCAGR = average growth per year. Worst fall = biggest drop from a high point. A version is only worth "
             "using if it beats the Nifty across all three windows with a worst fall you could sit through.")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w").write("\n".join(L))
    print("\n".join(L))


if __name__ == "__main__":
    main()
