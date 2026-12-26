"""Multi-factor rules for the Nifty 500 - a simplified, rules-only version of how big systematic funds work.

Where the ideas come from (simplified, not copied - nobody outside those firms knows their exact models):
  * BlackRock-style systematic / factor investing: score every stock on traits that have historically
    separated winners from losers, hold the best-scoring ones, re-score on a fixed timetable.
    Here: MOMENTUM (6- and 12-month return, adjusted for how much the price swings - the same idea as
    NSE's Nifty200 Momentum 30 index) and LOW VOLATILITY (calm stocks, like Nifty100 Low Volatility 30).
    Quality (profits, debt) needs company accounts, which this bot does not download yet.
  * JPMorgan-style execution discipline (LOXM solves "trade big orders cheaply"; at our size the useful
    part is: never trade illiquid stocks, and don't trade when it isn't worth the costs):
      - liquidity filter: average daily traded value over 60 days must be at least min_value_cr crore
      - a "buffer": a stock you hold is kept until it falls out of the top `buffer` ranks, so small
        rank changes don't cause pointless buy/sell churn and charges
  * Market switch: when the Nifty 50 is below its 200-day average, new buys stop (regime="nobuy") or
    everything goes to cash (regime="cash").

PAPER ONLY. Decisions use the close of the decision day; fills at that close +/- 0.1% slippage,
whole shares, Indian delivery charges (swing.leg_cost).
"""
import datetime
import math

import numpy as np

from .swing import CH, INDEX, leg_cost, xirr

DEFAULT = {"n": 10, "buffer": 20, "w_mom": 0.65, "w_lowvol": 0.35, "min_value_cr": 5.0,
           "rebalance": "monthly", "regime": "nobuy", "trail": None, "trend_filter": True}


def _z(x):
    x = np.asarray(x, float)
    sd = np.nanstd(x)
    if not sd or np.isnan(sd):
        return np.zeros_like(x)
    return np.clip((x - np.nanmean(x)) / sd, -3, 3)


def _vol(c, i, L=252):
    w = c[i - L:i + 1]
    if np.isnan(w).any():
        return np.nan
    r = np.diff(np.log(w))
    return float(np.std(r) * math.sqrt(252))


def _traded_value(m, s, i, L=60):
    c, v = m.c[s][i - L + 1:i + 1], m.v[s][i - L + 1:i + 1]
    ok = ~(np.isnan(c) | np.isnan(v))
    if ok.sum() < L * 0.8:
        return np.nan
    return float(np.mean(c[ok] * v[ok]))


def scores(m, i, p, universe=None):
    """Rank every eligible stock on day i. Returns a list of dicts, best first."""
    rows = []
    for s in m.syms:
        if universe is not None and s not in universe:
            continue
        c = m.c[s]
        if i < 260 or np.isnan(c[i]) or np.isnan(c[i - 252]):
            continue
        tv = _traded_value(m, s, i)
        if not np.isnan(tv) and tv < p["min_value_cr"] * 1e7:
            continue  # too thinly traded (NaN volume = unknown, allowed: index data sometimes lacks volume)
        vol = _vol(c, i)
        if np.isnan(vol) or vol <= 0:
            continue
        sma = m.sma(s, 200)[i]
        if p.get("trend_filter") and (np.isnan(sma) or c[i] <= sma):
            continue
        r6, r12 = m.ret(s, i, 126), m.ret(s, i, 252)
        if np.isnan(r6) or np.isnan(r12):
            continue
        rows.append({"sym": s, "price": float(c[i]), "r6": r6, "r12": r12, "vol": vol, "sma200": float(sma)})
    if not rows:
        return []
    mom = 0.5 * _z([r["r6"] / r["vol"] for r in rows]) + 0.5 * _z([r["r12"] / r["vol"] for r in rows])
    low = _z([-r["vol"] for r in rows])
    for r, a, b in zip(rows, mom, low):
        r["mom_z"], r["lowvol_z"] = float(a), float(b)
        r["score"] = p["w_mom"] * float(a) + p["w_lowvol"] * float(b)
    rows.sort(key=lambda r: -r["score"])
    for k, r in enumerate(rows, 1):
        r["rank"] = k
    return rows


def regime_on(m, i):
    sm = m.sma(INDEX, 200)[i]
    return not np.isnan(sm) and m.c[INDEX][i] > sm


def _price(m, s, i):
    v = m.c[s][i] if s in m.c else np.nan
    return None if np.isnan(v) else float(v)


def equity(m, i, st):
    return st["cash"] + sum(h["qty"] * (_price(m, s, i) or h["entry"]) for s, h in st["hold"].items())


def _sell(m, i, st, s, why, kind):
    h = st["hold"].pop(s)
    c = _price(m, s, i) or h["entry"]
    fill = c * (1 - CH["slip_pct"] / 100)
    v = h["qty"] * fill
    cst = leg_cost(v, "sell")
    st["cash"] += v - cst
    st["charges"] += cst
    profit = v - cst - h["cost"]
    return {"sym": s, "qty": h["qty"], "buy": h["date"], "sell": m.dates[i], "buy_price": round(h["entry"], 2),
            "sell_price": round(fill, 2), "profit": round(profit, 2), "ret_pct": round(profit / h["cost"] * 100, 2),
            "why": why, "kind": kind}


def step(m, i, st, p, rebalance_day, universe=None):
    """One decision on day i (a Friday close). st = {"cash", "hold", "charges"} changed in place.
    Returns (events, ranked list used)."""
    out, ranked = [], []
    d = m.dates[i]
    # 1. trailing stop (optional): checked every Friday
    if p.get("trail"):
        for s in list(st["hold"]):
            c = _price(m, s, i)
            if c is None:
                continue
            h = st["hold"][s]
            h["peak"] = max(h.get("peak", h["entry"]), c)
            floor = h["peak"] * (1 - p["trail"])
            h["floor"] = round(floor, 2)
            if c <= floor:
                out.append(_sell(m, i, st, s, f"trailing stop: fell {p['trail'] * 100:.0f}% from its best Friday close "
                                              f"{h['peak']:,.2f} (now {c:,.2f})", "stop"))
    on = regime_on(m, i)
    if p.get("regime") == "cash" and not on:
        for s in list(st["hold"]):
            out.append(_sell(m, i, st, s, "market switch OFF (Nifty 50 below its 200-day average): move to cash", "switch"))
        return out, ranked
    if not rebalance_day:
        return out, ranked
    ranked = scores(m, i, p, universe)
    rank = {r["sym"]: r for r in ranked}
    # 2. sell holdings that dropped out of the buffer zone
    for s in list(st["hold"]):
        r = rank.get(s)
        if r is None or r["rank"] > p["buffer"]:
            why = (f"dropped to rank {r['rank']} (keep only while in the top {p['buffer']})" if r else
                   "no longer qualifies (below its 200-day average, too illiquid, or no price)")
            out.append(_sell(m, i, st, s, why, "rebalance"))
    if p.get("regime") and not on:
        return out, ranked  # switch OFF: keep what still qualifies, buy nothing new
    # 3. fill empty slots with the best-ranked stocks not held
    free = p["n"] - len(st["hold"])
    if free <= 0:
        return out, ranked
    slot = equity(m, i, st) / p["n"]
    for r in ranked:
        if free <= 0:
            break
        s = r["sym"]
        if s in st["hold"]:
            continue
        fill = r["price"] * (1 + CH["slip_pct"] / 100)
        q = math.floor(min(slot, st["cash"]) / (fill * 1.0003))
        if q < 1:
            continue  # one share costs more than a slot - skip to the next-best stock
        v = q * fill
        cst = leg_cost(v, "buy")
        if v + cst > st["cash"]:
            continue
        st["cash"] -= v + cst
        st["charges"] += cst
        st["hold"][s] = {"qty": q, "entry": fill, "date": d, "cost": v + cst, "peak": fill}
        free -= 1
        out.append({"bought": s, "qty": q, "price": round(fill, 2), "date": d, "rank": r["rank"],
                    "why": (f"rank #{r['rank']} of {len(ranked)}: up {r['r6'] * 100:.0f}% in 6 months and "
                            f"{r['r12'] * 100:.0f}% in 12, price swing {r['vol'] * 100:.0f}% a year, above its 200-day average")})
    return out, ranked


def rebalance_days(dates, how):
    """Indices of decision days: the last trading day of each week; monthly = first such day of each month."""
    ends = []
    for k, d in enumerate(dates):
        nxt = dates[k + 1] if k + 1 < len(dates) else None
        if nxt is None or datetime.date.fromisoformat(nxt).isocalendar()[1] != datetime.date.fromisoformat(d).isocalendar()[1]:
            ends.append(k)
    reb, last_month = set(), None
    for k in ends:
        if how == "weekly" or dates[k][:7] != last_month:
            reb.add(k)
            last_month = dates[k][:7]
    return ends, reb


def simulate(m, p, start, end, capital=50000.0, universe=None):
    p = {**DEFAULT, **p}
    i0 = max(next(k for k, d in enumerate(m.dates) if d >= start), 260)
    i1 = max(k for k, d in enumerate(m.dates) if d <= end)
    ends, reb = rebalance_days(m.dates, p["rebalance"])
    ends = set(ends)
    st = {"cash": float(capital), "hold": {}, "charges": 0.0}
    trades, eq = [], []
    for k in range(i0, i1 + 1):
        if k in ends:
            ev, _ = step(m, k, st, p, k in reb, universe)
            trades += [e for e in ev if "profit" in e]
        eq.append(equity(m, k, st))
    eq = np.array(eq)
    peak = np.maximum.accumulate(eq)
    flows = [(m.dates[i0], -capital), (m.dates[i1], float(eq[-1]))]
    wins = [t for t in trades if t["profit"] > 0]
    years = {}
    for k in range(i0, i1 + 1):
        years.setdefault(m.dates[k][:4], [k, k])[1] = k
    yearly = {y: round((eq[b - i0] / eq[max(a - i0 - 1, 0)] - 1) * 100, 1) for y, (a, b) in years.items()}
    return {"from": m.dates[i0], "to": m.dates[i1], "final": round(float(eq[-1]), 2),
            "cagr_pct": round(xirr(flows) * 100, 2), "max_drawdown_pct": round(float(((peak - eq) / peak).max()) * 100, 1),
            "trades": len(trades), "win_rate": round(len(wins) / len(trades) * 100, 1) if trades else None,
            "charges": round(st["charges"], 2), "yearly": yearly, "open": len(st["hold"])}


def index_buyhold(m, start, end, capital=50000.0):
    i0 = max(next(k for k, d in enumerate(m.dates) if d >= start), 260)
    i1 = max(k for k, d in enumerate(m.dates) if d <= end)
    c = m.c[INDEX][i0:i1 + 1]
    eq = capital * c / c[0]
    peak = np.maximum.accumulate(eq)
    years = {}
    for k in range(i0, i1 + 1):
        years.setdefault(m.dates[k][:4], [k, k])[1] = k
    yearly = {y: round((eq[b - i0] / eq[max(a - i0 - 1, 0)] - 1) * 100, 1) for y, (a, b) in years.items()}
    return {"final": round(float(eq[-1]), 2), "cagr_pct": round(xirr([(m.dates[i0], -capital), (m.dates[i1], float(eq[-1]))]) * 100, 2),
            "max_drawdown_pct": round(float(((peak - eq) / peak).max()) * 100, 1), "yearly": yearly}
