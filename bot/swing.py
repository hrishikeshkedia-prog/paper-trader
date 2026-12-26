"""Swing / position strategies on daily prices, checked weekly or every 2 weeks.

Decisions use data up to a day's close and are executed at the NEXT day's open. Whole shares only.
Indian delivery charges (STT 0.1% each side, stamp, exchange, GST, ₹15.93 DP fee per stock sold)
plus 0.1% slippage. "INDEX" = the Nifty 50 index traded like an index ETF (ETF STT is 0.001%;
the price index excludes dividends, so this understates the index by roughly 1%+ a year).
"""
import datetime
import hashlib
import math

import numpy as np

CH = {"brokerage": 0.0, "stt_pct": 0.1, "etf_stt_pct": 0.001, "exch_pct": 0.00297, "sebi_per_crore": 10,
      "stamp_buy_pct": 0.015, "gst_pct": 18, "dp_per_sell": 15.93, "slip_pct": 0.1}
INDEX = "^NSEI"


def leg_cost(value, side, etf=False):
    stt = value * (CH["etf_stt_pct"] if etf else CH["stt_pct"]) / 100
    if etf and side == "buy":
        stt = 0.0
    stamp = value * CH["stamp_buy_pct"] / 100 if side == "buy" else 0.0
    exch = value * CH["exch_pct"] / 100
    sebi = value * CH["sebi_per_crore"] / 1e7
    gst = (CH["brokerage"] + exch + sebi) * CH["gst_pct"] / 100
    dp = CH["dp_per_sell"] if side == "sell" else 0.0
    return CH["brokerage"] + stt + stamp + exch + sebi + gst + dp


class Market:
    """Aligned arrays on the Nifty trading calendar."""

    def __init__(self, daily):
        cal = [r[0] for r in daily[INDEX]]
        self.dates = cal
        pos = {d: i for i, d in enumerate(cal)}
        n = len(cal)
        self.syms = [s for s in daily if s not in (INDEX, "NIFTYBEES")]
        self.o, self.c, self.l, self.v = {}, {}, {}, {}
        for s in self.syms + [INDEX]:
            o = np.full(n, np.nan)
            c = np.full(n, np.nan)
            lo = np.full(n, np.nan)
            vol = np.full(n, np.nan)
            for r in daily[s]:
                i = pos.get(r[0])
                if i is not None:
                    o[i], lo[i], c[i] = r[1], r[3], r[4]
                    vol[i] = r[5] if len(r) > 5 else np.nan
            self.o[s], self.c[s], self.l[s], self.v[s] = o, c, lo, vol
        self._sma = {}

    def sma(self, s, w):
        k = (s, w)
        if k not in self._sma:
            c = self.c[s]
            out = np.full(len(c), np.nan)
            v = np.where(np.isnan(c), 0, c)
            cnt = (~np.isnan(c)).astype(float)
            cs, cc = np.cumsum(v), np.cumsum(cnt)
            for i in range(w - 1, len(c)):
                num = cs[i] - (cs[i - w] if i >= w else 0)
                den = cc[i] - (cc[i - w] if i >= w else 0)
                if den == w:
                    out[i] = num / w
            self._sma[k] = out
        return self._sma[k]

    def ret(self, s, i, L):
        c = self.c[s]
        if i - L < 0 or np.isnan(c[i]) or np.isnan(c[i - L]):
            return np.nan
        return c[i] / c[i - L] - 1

    def hi(self, s, i, H):
        if i - H < 0:
            return np.nan
        w = self.c[s][i - H:i]
        return np.nan if np.isnan(w).any() else w.max()

    def lo(self, s, i, X):
        if i - X < 0:
            return np.nan
        w = self.c[s][i - X:i]
        return np.nan if np.isnan(w).any() else w.min()


def regime_ok(m, i, ma):
    if not ma:
        return True
    s = m.sma(INDEX, ma)[i]
    return not np.isnan(s) and m.c[INDEX][i] > s


# ---------- strategies: return the list of symbols to hold after day i (equal weight) ----------

def s_buyhold(m, i, p, held):
    return [INDEX]


def s_index_trend(m, i, p, held):
    s = m.sma(INDEX, p["ma"])[i]
    if np.isnan(s):
        return []
    band = p.get("band", 0.0)
    c = m.c[INDEX][i]
    if INDEX in held:
        return [INDEX] if c > s * (1 - band) else []
    return [INDEX] if c > s * (1 + band) else []


def s_momentum(m, i, p, held):
    if not regime_ok(m, i, p.get("regime")):
        return []
    scored = []
    for s in m.syms:
        r = m.ret(s, i, p["lookback"])
        if np.isnan(r) or r <= 0:
            continue
        if p.get("stock_ma"):
            sm = m.sma(s, 100)[i]
            if np.isnan(sm) or m.c[s][i] < sm:
                continue
        scored.append((r, s))
    scored.sort(reverse=True)
    return [s for _, s in scored[:p["k"]]]


def s_breakout(m, i, p, held):
    ok = regime_ok(m, i, p.get("regime"))
    keep = []
    for s in held:
        lo = m.lo(s, i, p["exit"])
        if not np.isnan(lo) and m.c[s][i] >= lo and ok:
            keep.append(s)
    if not ok:
        return []
    cands = []
    for s in m.syms:
        if s in keep:
            continue
        h = m.hi(s, i, p["entry"])
        if not np.isnan(h) and m.c[s][i] >= h:
            cands.append((m.ret(s, i, p["entry"]), s))
    cands.sort(reverse=True)
    return keep + [s for _, s in cands[:max(0, p["k"] - len(keep))]]


def s_random(m, i, p, held):
    if not regime_ok(m, i, p.get("regime")):
        return []
    avail = [s for s in m.syms if not np.isnan(m.c[s][i]) and i >= 252 and not np.isnan(m.c[s][i - 252])]
    avail.sort(key=lambda s: hashlib.md5(f"{p['seed']}{m.dates[i]}{s}".encode()).hexdigest())
    return avail[:p["k"]]


TYPES = {"buyhold": s_buyhold, "index_trend": s_index_trend, "momentum": s_momentum,
         "breakout": s_breakout, "random": s_random}

PLAIN = {
    "buyhold": "Buy the Nifty 50 index (like an index fund/ETF) and never sell.",
    "index_trend": "Hold the Nifty 50 index while it is above its N-day average price; otherwise sit in cash.",
    "momentum": "Every check, hold the K stocks that rose most over the lookback (only rising ones); optional cash switch when the Nifty is below its average.",
    "breakout": "Buy stocks closing at a new N-day high; sell when one closes under its X-day low; optional cash switch.",
    "random": "Random stocks, same checks and cash switch - the luck baseline.",
}


# ---------- simulator ----------

def simulate(m, stype, p, start, end, capital=1_000_000, monthly=0.0, every=5):
    fn = TYPES[stype]
    i0 = max(m.dates.index(next(d for d in m.dates if d >= start)), 260)
    i1 = max(i for i, d in enumerate(m.dates) if d <= end)
    cash = float(capital)
    hold = {}  # sym -> qty
    flows = [(m.dates[i0], -capital)]
    trades = 0
    charges = 0.0
    eq_curve = []
    in_mkt = 0
    month = m.dates[i0][:7]
    pending = None
    for i in range(i0, i1 + 1):
        d = m.dates[i]
        # execute yesterday's decision at today's open
        if pending is not None:
            target = pending
            pending = None
            for s in list(hold):
                if s not in target:
                    px = m.o[s][i]
                    if np.isnan(px):
                        continue
                    fill = px * (1 - CH["slip_pct"] / 100)
                    v = hold[s] * fill
                    cst = leg_cost(v, "sell", etf=(s == INDEX))
                    cash += v - cst
                    charges += cst
                    trades += 1
                    del hold[s]
            if target:
                eq = cash + sum(q * m.o[s][i] for s, q in hold.items() if not np.isnan(m.o[s][i]))
                slot = eq / len(target)
                for s in target:
                    if s in hold:
                        continue
                    px = m.o[s][i]
                    if np.isnan(px):
                        continue
                    fill = px * (1 + CH["slip_pct"] / 100)
                    q = math.floor(min(slot, cash) / (fill * 1.0003))
                    if q >= 1:
                        v = q * fill
                        cst = leg_cost(v, "buy", etf=(s == INDEX))
                        cash -= v + cst
                        charges += cst
                        hold[s] = q
                        trades += 1
                # put leftover cash to work one share at a time in the lightest holding
                while True:
                    ts = [s for s in target if s in hold and not np.isnan(m.o[s][i])]
                    if not ts:
                        break
                    s = min(ts, key=lambda x: hold[x] * m.o[x][i])
                    fill = m.o[s][i] * (1 + CH["slip_pct"] / 100)
                    cst = leg_cost(fill, "buy", etf=(s == INDEX))
                    if cash < fill + cst or (cash < slot * 0.5 and len(ts) == len(target) and cash < fill * 3):
                        break
                    cash -= fill + cst
                    charges += cst
                    hold[s] += 1
        # monthly contribution
        if monthly and d[:7] != month:
            month = d[:7]
            cash += monthly
            flows.append((d, -monthly))
        eq = cash + sum(q * (m.c[s][i] if not np.isnan(m.c[s][i]) else m.o[s][i]) for s, q in hold.items())
        eq_curve.append(eq)
        in_mkt += 1 if hold else 0
        if (i - i0) % every == 0 and i < i1:
            pending = fn(m, i, p, set(hold))
            if not pending and not hold:
                pending = None
    flows.append((m.dates[i1], eq_curve[-1]))
    return summarize(m.dates[i0], m.dates[i1], eq_curve, flows, trades, charges, in_mkt, capital, monthly,
                     m.dates[i0:i1 + 1])


def xirr(flows):
    t0 = datetime.date.fromisoformat(flows[0][0])
    ts = [((datetime.date.fromisoformat(d) - t0).days / 365.25, v) for d, v in flows]

    def npv(r):
        return sum(v / (1 + r) ** t for t, v in ts)
    lo, hi = -0.99, 5.0
    if npv(lo) * npv(hi) > 0:
        return float("nan")
    for _ in range(100):
        mid = (lo + hi) / 2
        if npv(lo) * npv(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def summarize(d0, d1, eq, flows, trades, charges, in_mkt, capital, monthly, dates):
    eq = np.array(eq)
    peak = np.maximum.accumulate(eq)
    mdd = float(((peak - eq) / peak).max()) if len(eq) else 0.0
    years = (datetime.date.fromisoformat(d1) - datetime.date.fromisoformat(d0)).days / 365.25
    out = {"from": d0, "to": d1, "final": round(float(eq[-1]), 2), "trades": trades, "charges": round(charges, 2),
           "max_drawdown_pct": round(mdd * 100, 1), "time_in_market_pct": round(in_mkt / len(eq) * 100, 1)}
    if monthly:
        out["invested"] = round(capital + monthly * (len(flows) - 2), 2)
        out["xirr_pct"] = round(xirr(flows) * 100, 2)
    else:
        out["cagr_pct"] = round(((eq[-1] / capital) ** (1 / years) - 1) * 100, 2) if years > 0 else None
        yearly = {}
        start_val = capital
        last_year = dates[0][:4]
        for d, v in zip(dates, eq):
            if d[:4] != last_year:
                yearly[last_year] = round((prev / start_val - 1) * 100, 1)
                start_val, last_year = prev, d[:4]
            prev = v
        yearly[last_year] = round((eq[-1] / start_val - 1) * 100, 1)
        out["yearly_pct"] = yearly
        full = [v for y, v in yearly.items() if y not in (d0[:4], d1[:4])]
        out["years_over_10_pct"] = f"{sum(1 for v in full if v > 10)}/{len(full)}"
        out["worst_year_pct"] = min(full) if full else None
    return out
