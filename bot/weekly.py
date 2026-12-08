"""Mitesh's Friday rule, on daily prices.

Every Friday at the close (last trading day of the week):
  1. SELL any holding up 5%+ from its buy price. Half of the profit is paid out ("pocketed"),
     the other half stays invested with the original money.
  2. A holding that is DOWN is kept, unless the loser rule says its recovery may take long:
       never   - never sell at a loss
       trend   - sell if the price is below its 200-day average (long-term trend broken)
       timeN   - sell if it has been held more than N weeks without reaching +5%
       deepN   - sell if it is down more than N%
       trend+time26 - either of trend / held over 26 weeks
  3. BUY with free cash into empty slots (max K stocks), using a buy rule:
       momentum - strongest 6-month risers that are above their 200-day average
       dip      - strong stocks (above 200-day average, up over 6 months) that fell 3%+ this week
       random   - random stocks (the luck baseline)
  Optional market switch: only buy while the Nifty 50 is above its 200-day average.
Plus ₹1,000 added every month. Whole shares, Indian delivery charges and 0.1% slippage.
"""
import datetime
import hashlib
import math

import numpy as np

from .swing import CH, INDEX, Market, leg_cost, xirr  # noqa: F401


def week_ends(dates):
    out = set()
    for i, d in enumerate(dates):
        nxt = dates[i + 1] if i + 1 < len(dates) else None
        if nxt is None or datetime.date.fromisoformat(nxt).isocalendar()[1] != datetime.date.fromisoformat(d).isocalendar()[1]:
            out.add(i)
    return out


def loser_sell(m, s, i, pos, rule, weeks_held):
    c = m.c[s][i]
    ret = c / pos["entry"] - 1
    if ret >= 0 or rule == "never":
        return False
    trend = (lambda: (not np.isnan(m.sma(s, 200)[i])) and c < m.sma(s, 200)[i])
    if rule == "trend":
        return trend()
    if rule.startswith("time"):
        return weeks_held > int(rule[4:])
    if rule.startswith("deep"):
        return ret < -int(rule[4:]) / 100
    if rule == "trend+time26":
        return trend() or weeks_held > 26
    raise ValueError(rule)


def candidates(m, i, p, held):
    out = []
    uni = p.get("universe")
    for s in m.syms:
        if s in held or (uni is not None and s not in uni):
            continue
        c = m.c[s][i]
        if np.isnan(c) or i < 260:
            continue
        sm = m.sma(s, 200)[i]
        r126 = m.ret(s, i, 126)
        if p["buy"] == "random":
            if not np.isnan(m.c[s][i - 252]):
                out.append((hashlib.md5(f"{p['seed']}{m.dates[i]}{s}".encode()).hexdigest(), s))
            continue
        if np.isnan(sm) or c <= sm or np.isnan(r126) or r126 <= 0:
            continue
        if p["buy"] == "momentum":
            out.append((-r126, s))
        elif p["buy"] == "dip":
            r5 = m.ret(s, i, 5)
            if not np.isnan(r5) and r5 <= -0.03:
                out.append((-r126, s))
    out.sort()
    return [s for _, s in out]


def friday_step(m, i, st, p, target=0.05, payout=0.5):
    """One Friday-close decision. st = {"cash", "hold", "pocket", "charges"} (changed in place).
    hold: {sym: {"qty", "entry", "i" (buy day index) or "date", "cost"}}. Returns closed trades."""
    d = m.dates[i]
    out = []
    hold = st["hold"]
    for s in list(hold):
        pos = hold[s]
        c = m.c[s][i] if s in m.c else np.nan
        if np.isnan(c):
            continue
        bi = pos["i"] if "i" in pos else m.dates.index(max(x for x in m.dates if x <= pos["date"]))
        weeks = (i - bi) / 5
        win = c / pos["entry"] - 1 >= target
        trail_hit = False
        if p.get("exit") == "trail":
            # Don't sell at +target: lock a floor and let it run. Floor = higher of (buy +target) and
            # (highest Friday close since reaching the target - trail %). Sell when a Friday close is at/below it.
            if "peak" in pos:
                pos["peak"] = max(pos["peak"], c)
                floor = max(pos["entry"] * (1 + target), pos["peak"] * (1 - p.get("trail", 0.05)))
                trail_hit = c <= floor
                pos["floor"] = round(floor, 2)
            elif win:
                pos["peak"] = c
                pos["floor"] = round(max(pos["entry"] * (1 + target), c * (1 - p.get("trail", 0.05))), 2)
            win = False
        if win or trail_hit or ("peak" not in pos and loser_sell(m, s, i, pos, p["loser"], weeks)):
            fill = c * (1 - CH["slip_pct"] / 100)
            v = pos["qty"] * fill
            cst = leg_cost(v, "sell")
            st["charges"] += cst
            profit = v - cst - pos["cost"]
            paid = payout * profit if profit > 0 else 0.0
            st["pocket"] += paid
            st["cash"] += v - cst - paid
            if trail_hit:
                why = (f"trailing stop: it had risen to {pos['peak']:.2f}, then closed at {c:.2f}, at/below its locked floor "
                       f"{pos['floor']:.2f} ({(c / pos['entry'] - 1) * 100:+.1f}% from the buy price)")
            elif win:
                why = f"reached the +{target * 100:.0f}% target ({(c / pos['entry'] - 1) * 100:+.1f}% from the buy price)"
            else:
                sm = m.sma(s, 200)[i]
                why = (f"down {(c / pos['entry'] - 1) * 100:.1f}% and the price {c:.2f} fell below its 200-day average {sm:.2f}"
                       if p["loser"] in ("trend", "trend+time26") and not np.isnan(sm) and c < sm
                       else f"down {(c / pos['entry'] - 1) * 100:.1f}% after {weeks:.0f} weeks (loser rule: {p['loser']})")
            out.append({"sym": s, "qty": pos["qty"], "buy": m.dates[bi], "sell": d, "weeks": round(weeks, 1), "why": why,
                        "buy_price": round(pos["entry"], 2), "sell_price": round(fill, 2),
                        "ret_pct": round((v - cst) / pos["cost"] * 100 - 100, 2), "profit": round(profit, 2),
                        "paid": round(paid, 2), "kind": "target" if win else "trailing stop" if trail_hit else "cut loss" if profit < 0 else "sold"})
            del hold[s]
    if not p.get("regime") or (not np.isnan(m.sma(INDEX, 200)[i]) and m.c[INDEX][i] > m.sma(INDEX, 200)[i]):
        free = p["k"] - len(hold)
        if free > 0:
            eq = st["cash"] + sum(h["qty"] * m.c[s][i] for s, h in hold.items() if s in m.c and not np.isnan(m.c[s][i]))
            slot = eq / p["k"]
            cands = candidates(m, i, p, set(hold))
            for rank, s in enumerate(cands[:free], 1):
                fill = m.c[s][i] * (1 + CH["slip_pct"] / 100)
                q = math.floor(min(slot, st["cash"]) / (fill * 1.0003))
                if q < 1:
                    continue
                v = q * fill
                cst = leg_cost(v, "buy")
                st["cash"] -= v + cst
                st["charges"] += cst
                hold[s] = {"qty": q, "entry": fill, "i": i, "date": d, "cost": v + cst}
                r6 = m.ret(s, i, 126)
                sm = m.sma(s, 200)[i]
                why = (f"#{rank} strongest riser: up {r6 * 100:.0f}% over 6 months, price {m.c[s][i]:.2f} above its 200-day average {sm:.2f}"
                       if p["buy"] != "random" else "random pick")
                out.append({"bought": s, "qty": q, "price": round(fill, 2), "date": d, "why": why})
    return out


def daily_floor_check(m, i, st, payout=0.5, mode="low"):
    """Every trading day: a holding with a locked floor (trailing version) is sold.
    mode="low":   the moment the day's low touches the floor (like a standing broker order); gaps fill at the open.
    mode="close": only if the day CLOSES at/below the floor; sold at that close."""
    out = []
    d = m.dates[i]
    for s in list(st["hold"]):
        pos = st["hold"][s]
        fl = pos.get("floor")
        if not fl or s not in m.l:
            continue
        if mode == "close":
            lo = op = m.c[s][i]
            if np.isnan(lo) or lo > fl:
                continue
            price = lo
        else:
            lo, op = m.l[s][i], m.o[s][i]
            if np.isnan(lo) or np.isnan(op) or lo > fl:
                continue
            price = min(op, fl)
        fill = price * (1 - CH["slip_pct"] / 100)
        v = pos["qty"] * fill
        cst = leg_cost(v, "sell")
        st["charges"] += cst
        profit = v - cst - pos["cost"]
        paid = payout * profit if profit > 0 else 0.0
        st["pocket"] += paid
        st["cash"] += v - cst - paid
        bd = pos.get("date") or m.dates[pos["i"]]
        why = ((f"daily floor check: closed at {price:,.2f}, at/below its locked floor {fl:,.2f}" if mode == "close"
                else f"daily floor check: price touched its locked floor {fl:,.2f}"
                + (f" (opened lower at {op:,.2f} after a gap)" if op < fl else ""))
               + f"; it had peaked at {pos.get('peak', 0):,.2f} on a Friday close")
        import datetime as _dt
        wk = (_dt.date.fromisoformat(d) - _dt.date.fromisoformat(bd)).days / 7
        out.append({"sym": s, "qty": pos["qty"], "buy": bd, "sell": d, "weeks": round(wk, 1), "week": d,
                    "why": why, "buy_price": round(pos["entry"], 2), "sell_price": round(fill, 2),
                    "ret_pct": round((v - cst) / pos["cost"] * 100 - 100, 2), "profit": round(profit, 2),
                    "paid": round(paid, 2), "kind": "floor hit (daily)"})
        del st["hold"][s]
    return out


def simulate(m, p, start, end, capital=47700.0, monthly=1000.0, start_holdings=None, target=0.05, payout=0.5):
    """start_holdings: {sym: (qty, avg_price)} - positions you already own at the start."""
    ends = week_ends(m.dates)
    i0 = max(next(i for i, d in enumerate(m.dates) if d >= start), 260)
    i1 = max(i for i, d in enumerate(m.dates) if d <= end)
    cash = float(capital)
    hold = {}
    flows = [(m.dates[i0], -capital)]
    if start_holdings:
        for s, (q, px) in start_holdings.items():
            hold[s] = {"qty": q, "entry": px, "i": i0, "cost": q * px}
            flows[0] = (m.dates[i0], flows[0][1] - q * px)
    pocket = 0.0
    trades, charges = [], 0.0
    eq_curve, stuck = [], []
    month = m.dates[i0][:7]
    for i in range(i0, i1 + 1):
        d = m.dates[i]
        if d[:7] != month:
            month = d[:7]
            if monthly:
                cash += monthly
                flows.append((d, -monthly))
        if p.get("daily_floor") and i > i0:
            st = {"cash": cash, "hold": hold, "pocket": pocket, "charges": charges}
            mode = p["daily_floor"] if isinstance(p["daily_floor"], str) else "low"
            for ev in daily_floor_check(m, i, st, payout, mode):
                if ev.get("paid"):
                    flows.append((d, ev["paid"]))
                trades.append(ev)
            cash, pocket, charges = st["cash"], st["pocket"], st["charges"]
        if i in ends and i < i1:
            st = {"cash": cash, "hold": hold, "pocket": pocket, "charges": charges}
            for ev in friday_step(m, i, st, p, target, payout):
                if ev.get("paid"):
                    flows.append((d, ev["paid"]))
                trades.append(ev)
            cash, pocket, charges = st["cash"], st["pocket"], st["charges"]
        val = {s: h["qty"] * (m.c[s][i] if not np.isnan(m.c[s][i]) else h["entry"]) for s, h in hold.items()}
        eq = cash + sum(val.values())
        eq_curve.append(eq)
        stuck.append(sum(v for s, v in val.items() if v < 0.9 * hold[s]["cost"]) / eq if eq else 0)
    final = eq_curve[-1]
    flows.append((m.dates[i1], final))
    eq = np.array(eq_curve)
    peak = np.maximum.accumulate(eq)
    trades = [t for t in trades if "profit" in t]
    wins = [t for t in trades if t["profit"] > 0]
    losses = [t for t in trades if t["profit"] <= 0]
    invested = -sum(v for _, v in flows if v < 0)
    years = (datetime.date.fromisoformat(m.dates[i1]) - datetime.date.fromisoformat(m.dates[i0])).days / 365.25
    open_under = [s for s, h in hold.items() if not np.isnan(m.c[s][i1]) and m.c[s][i1] < h["entry"]]
    return {
        "from": m.dates[i0], "to": m.dates[i1], "invested": round(invested, 2), "final_value": round(final, 2),
        "pocketed": round(pocket, 2), "pocketed_per_year": round(pocket / years, 2) if years else None,
        "xirr_pct": round(xirr(flows) * 100, 2), "closed_trades": len(trades),
        "win_rate": round(len(wins) / len(trades) * 100, 1) if trades else None,
        "avg_weeks_to_win": round(sum(t["weeks"] for t in wins) / len(wins), 1) if wins else None,
        "avg_loss_pct": round(sum(t["ret_pct"] for t in losses) / len(losses), 1) if losses else None,
        "max_drawdown_pct": round(float(((peak - eq) / peak).max()) * 100, 1),
        "avg_stuck_pct": round(float(np.mean(stuck)) * 100, 1),
        "open_positions": len(hold), "open_underwater": open_under, "charges": round(charges, 2),
        "trades": trades,
    }


def nifty_sip(m, start, end, capital=47700.0, monthly=1000.0):
    """Benchmark: put everything in the Nifty 50 index on day one and add ₹1,000 a month."""
    i0 = max(next(i for i, d in enumerate(m.dates) if d >= start), 260)
    i1 = max(i for i, d in enumerate(m.dates) if d <= end)
    units = capital / m.c[INDEX][i0]
    flows = [(m.dates[i0], -capital)]
    month = m.dates[i0][:7]
    eq = []
    for i in range(i0, i1 + 1):
        d = m.dates[i]
        if d[:7] != month:
            month = d[:7]
            units += monthly / m.c[INDEX][i]
            flows.append((d, -monthly))
        eq.append(units * m.c[INDEX][i])
    flows.append((m.dates[i1], eq[-1]))
    eq = np.array(eq)
    peak = np.maximum.accumulate(eq)
    return {"invested": round(-sum(v for _, v in flows if v < 0), 2), "final_value": round(float(eq[-1]), 2),
            "xirr_pct": round(xirr(flows) * 100, 2), "max_drawdown_pct": round(float(((peak - eq) / peak).max()) * 100, 1)}
