"""Backtest every strategy on the last ~60 trading days of 5-minute data (Yahoo's free limit).

The days are split: the older 2/3 ("pick" period) is used to choose a strategy; the newer 1/3
("check" period) is never used for choosing, so it shows how the choice holds up on unseen days.
Run twice: with your real capital (1,000) and with 50,000 so whole-share rounding doesn't hide
whether the rules themselves work.

    python -m bot.backtest              # writes results/backtest.md and results/backtest.json
    python -m bot.backtest --cache data.json   # reuse / save downloaded data
"""
import argparse
import json
import os

from . import core, data

ROOT = data.ROOT


def scaled(cfg, capital):
    c = json.loads(json.dumps(cfg))
    f = capital / cfg["capital"]
    c["capital"] = capital
    c["max_loss_per_trade"] = cfg["max_loss_per_trade"] * f
    c["max_daily_loss"] = cfg["max_daily_loss"] * f
    if capital > cfg["capital"]:
        c["max_price"] = 100000
    return c


def table(rows):
    h = "| strategy | trades | win % | avg win | avg loss | net ₹ | return % | profit factor | avg R | max drawdown ₹ | charges ₹ |\n"
    h += "|---|---|---|---|---|---|---|---|---|---|---|\n"
    for name, s in rows:
        if not s.get("trades"):
            h += f"| {name} | 0 | | | | | | | | | |\n"
            continue
        h += (f"| {name} | {s['trades']} | {s['win_rate']} | {s['avg_win']} | {s['avg_loss']} | {s['net']} | "
              f"{s['return_pct']} | {s['profit_factor']} | {s['avg_r']} | {s['max_drawdown']} | {s['charges']} |\n")
    return h


def run(days_data, cfg):
    dates = sorted(days_data)
    split = int(len(dates) * 2 / 3)
    periods = {"pick": dates[:split], "check": dates[split:], "all": dates}
    out = {"dates": [dates[0], dates[-1]] if dates else [], "n_days": len(dates), "split_date": dates[split] if dates else None,
           "runs": {}}
    for cap in (cfg["capital"], 50000):
        c = scaled(cfg, cap)
        out["runs"][cap] = {}
        for pname, ds in periods.items():
            accts = core.run_days([(d, days_data[d]) for d in ds], c)
            out["runs"][cap][pname] = {n: {"stats": core.stats(a["trades"], cap), "trades": a["trades"]}
                                       for n, a in accts.items()}
    # choose on the pick period at real capital... unless it barely trades there; use 50k for the choice
    pick = out["runs"][50000]["pick"]
    rnd = pick.get("random", {}).get("stats", {}).get("avg_r") or 0
    cands = [(n, v["stats"]) for n, v in pick.items() if not n.startswith("random") and v["stats"].get("trades", 0) >= 10]
    cands = [(n, s) for n, s in cands if (s.get("avg_r") or -9) > rnd]
    out["chosen"] = max(cands, key=lambda x: x[1]["avg_r"])[0] if cands else None
    return out


def report(out, cfg):
    lines = [f"# Backtest: {out['dates'][0]} to {out['dates'][1]} ({out['n_days']} trading days)\n",
             f"Pick period: before {out['split_date']}. Check period (unseen when choosing): from {out['split_date']}.\n",
             "Intraday, long only, whole shares, 0.05% slippage each side, Indian intraday charges included. "
             "Stop is assumed hit first when stop and target fall in the same 5-minute bar.\n"]
    for cap, per in out["runs"].items():
        lines.append(f"\n## Capital ₹{int(cap):,}\n")
        for pname in ("pick", "check", "all"):
            lines.append(f"\n### {pname} period\n")
            lines.append(table([(n, v["stats"]) for n, v in per[pname].items()]))
    lines.append("\n## Strategies\n")
    for e in cfg["strategies"]:
        n, ty, pr = core.spec(e)
        lines.append(f"- **{n}**: {core.PLAIN[ty]}" + (f" Settings: `{json.dumps(pr)}`" if pr else ""))
    lines.append(f"\n**Chosen on the pick period (best average R that beats random, 10+ trades):** {out['chosen'] or 'none - no strategy beat the random baseline'}\n")
    lines.append("\nHow to read: *win %* alone misleads. *profit factor* = money won / money lost (above 1 = profitable). "
                 "*avg R* = average result per trade in units of the amount risked (0.2 means +20% of the risk per trade). "
                 "*max drawdown* = worst fall from a high point.\n")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache")
    a = ap.parse_args()
    cfg = json.load(open(os.path.join(ROOT, "config.json")))
    store = os.path.join(ROOT, "data", "bars-5m.json.gz")
    if a.cache and os.path.exists(a.cache):
        days_data = json.load(open(a.cache))
    else:
        fresh = data.fetch(data.universe() + [data.NIFTY], "60d", "5m")
        old = data.load_cache(store) if os.path.exists(store) else {}
        days_data = data.merge(old, fresh)
        data.save_cache(days_data, store)  # grows past Yahoo's 60-day window over time
    days_data = {d: {s: b for s, b in day.items() if s != data.NIFTY} for d, day in days_data.items()}
    days_data = dict(sorted(days_data.items())[-60:])  # the summary table always covers the latest 60 days
    if not days_data:
        raise SystemExit("No data downloaded.")
    out = run(days_data, cfg)
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    slim = json.loads(json.dumps(out))
    json.dump(slim, open(os.path.join(ROOT, "results", "backtest.json"), "w"), indent=1)
    md = report(out, cfg)
    open(os.path.join(ROOT, "results", "backtest.md"), "w").write(md)
    print(md)


if __name__ == "__main__":
    main()
