"""Strategies, charges and the trading simulator shared by the backtest and the live paper run.

Data shape: one trading day = {symbol: [bar, ...]} where bar = {"t": "HH:MM" (IST bar start),
"o", "h", "l", "c", "v"}. Bars are 5 minutes. Long only, intraday only, whole shares, no leverage.
"""
import hashlib
import math

SQUARE_OFF_DEFAULT = "15:15"


# ---------------- charges (Indian intraday equity, one leg) ----------------

def leg_charges(value, side, ch):
    brokerage = min(ch["brokerage_flat"], value * ch["brokerage_pct"] / 100)
    stt = value * ch["stt_sell_pct"] / 100 if side == "sell" else 0.0
    stamp = value * ch["stamp_buy_pct"] / 100 if side == "buy" else 0.0
    exch = value * ch["exchange_txn_pct"] / 100
    sebi = value * ch["sebi_per_crore"] / 1e7
    gst = (brokerage + exch + sebi) * ch["gst_pct"] / 100
    return brokerage + stt + stamp + exch + sebi + gst


# ---------------- per-day indicators (cached) ----------------

class Ind:
    def __init__(self, bars):
        self.bars = bars
        self.vwap = []
        pv = vv = 0.0
        for b in bars:
            tp = (b["h"] + b["l"] + b["c"]) / 3
            pv += tp * b["v"]
            vv += b["v"]
            self.vwap.append(pv / vv if vv else b["c"])
        self.rsi = [None] * len(bars)
        n = 14
        if len(bars) > n:
            g = l = 0.0
            for i in range(1, n + 1):
                d = bars[i]["c"] - bars[i - 1]["c"]
                g += max(d, 0); l += max(-d, 0)
            ag, al = g / n, l / n
            self.rsi[n] = 100 - 100 / (1 + ag / al) if al else 100.0
            for i in range(n + 1, len(bars)):
                d = bars[i]["c"] - bars[i - 1]["c"]
                ag = (ag * (n - 1) + max(d, 0)) / n
                al = (al * (n - 1) + max(-d, 0)) / n
                self.rsi[i] = 100 - 100 / (1 + ag / al) if al else 100.0


# ---------------- strategies ----------------
# Each returns None or {"stop", "target", "score", "why"} for a buy at the close of bar i.

def orb(sym, bars, i, ind, date):
    b = bars[i]
    if b["t"] < "09:45":
        return None
    rng = [x for x in bars[:i] if x["t"] < "09:45"]
    if len(rng) < 5:
        return None
    hi = max(x["h"] for x in rng)
    lo = min(x["l"] for x in rng)
    width = (hi - lo) / lo
    if not 0.002 <= width <= 0.015:
        return None
    after = [x for x in bars[:i] if x["t"] >= "09:45"]
    if b["c"] <= hi or any(x["c"] > hi for x in after):  # first close above the range only
        return None
    prev = bars[max(0, i - 10):i]
    avgv = sum(x["v"] for x in prev) / len(prev) if prev else 0
    if not avgv or b["v"] < 1.3 * avgv:
        return None
    risk = b["c"] - lo
    if risk <= 0:
        return None
    return {"stop": lo, "target": b["c"] + 2 * risk, "score": b["v"] / avgv,
            "why": f"broke above opening range {lo:.2f}-{hi:.2f} on {b['v'] / avgv:.1f}x volume"}


def vwap_pullback(sym, bars, i, ind, date):
    b = bars[i]
    if not "10:00" <= b["t"] <= "13:30" or i < 7:
        return None
    gain = b["c"] / bars[0]["o"] - 1
    vw = ind.vwap[i]
    if gain < 0.005 or vw <= ind.vwap[i - 6]:
        return None
    if not (b["l"] <= vw * 1.001 and b["c"] > vw and b["c"] > b["o"]):
        return None
    stop = min(b["l"], vw) * 0.998
    risk = b["c"] - stop
    if risk <= 0 or risk / b["c"] > 0.012:
        return None
    return {"stop": stop, "target": b["c"] + 2 * risk, "score": gain,
            "why": f"up {gain * 100:.1f}% today, bounced off VWAP {vw:.2f}"}


def mean_reversion(sym, bars, i, ind, date):
    b = bars[i]
    if not "10:30" <= b["t"] <= "14:00" or i < 16:
        return None
    r = ind.rsi[i - 1]
    vw = ind.vwap[i]
    if r is None or r >= 25 or b["c"] >= vw * 0.99 or b["c"] <= bars[i - 1]["h"]:
        return None
    stop = min(x["l"] for x in bars[i - 6:i + 1]) * 0.999
    risk = b["c"] - stop
    if risk <= 0 or (vw - b["c"]) < risk:
        return None
    return {"stop": stop, "target": vw, "score": (vw - b["c"]) / b["c"],
            "why": f"oversold (RSI {r:.0f}) {((vw - b['c']) / b['c']) * 100:.1f}% under VWAP, turned up"}


def random_entry(sym, bars, i, ind, date):
    """Coin-flip baseline: same exits as a real strategy, random entries. A strategy is only
    worth anything if it clearly beats this."""
    b = bars[i]
    if not "09:45" <= b["t"] <= "14:30":
        return None
    h = int(hashlib.md5(f"{date}{sym}{b['t']}".encode()).hexdigest()[:8], 16)
    if h % 1000 >= 8:
        return None
    return {"stop": b["c"] * 0.994, "target": b["c"] * 1.012, "score": h % 997, "why": "random baseline"}


STRATEGIES = {"orb": orb, "vwap_pullback": vwap_pullback, "mean_reversion": mean_reversion,
              "random": random_entry}

PLAIN = {
    "orb": "Opening range breakout: buy the first strong break above the 9:15-9:45 high; stop at the range low; target 2x risk.",
    "vwap_pullback": "VWAP pullback: on a stock already up 0.5%+ today, buy when it dips to its average traded price (VWAP) and bounces; target 2x risk.",
    "mean_reversion": "Mean reversion: buy a sharp intraday drop (RSI under 25, 1%+ below VWAP) once it turns up; target back at VWAP.",
    "random": "Random baseline: random buys with fixed stop/target. Anything real must beat this.",
}


# ---------------- account / day simulator ----------------

def new_account(capital):
    return {"cash": float(capital), "pos": None, "day": None, "trades_today": 0, "pnl_today": 0.0,
            "last_t": None, "trades": [], "pending": {}}


class Runner:
    """Steps one strategy's paper account through a day's bars.

    Entry: at the close of the bar that gave the signal (+ slippage).
    Exit: from the next bar on; stop first if stop and target are both inside one bar (conservative);
    a gap through the stop fills at the bar's open; square-off at the square_off bar's open.
    """

    def __init__(self, name, acct, cfg):
        self.name, self.a, self.cfg = name, acct, cfg
        self.fn = STRATEGIES[name]
        self.slip = cfg["slippage_pct"] / 100

    def start_day(self, date):
        if self.a["day"] != date:
            self.a.update(day=date, trades_today=0, pnl_today=0.0, last_t=None, pending={})

    def _size(self, price, stop):
        ch = self.cfg["charges"]
        risk = price - stop
        if risk <= 0 or price > self.cfg["max_price"]:
            return 0
        est_cps = (leg_charges(price, "buy", ch) + leg_charges(stop, "sell", ch))  # per 1 share (upper-ish)
        q_loss = math.floor(self.cfg["max_loss_per_trade"] / (risk + est_cps))
        q_cash = math.floor(self.a["cash"] / (price * 1.001))
        q = max(0, min(q_loss, q_cash))
        while q > 0 and q * risk + leg_charges(q * price, "buy", ch) + leg_charges(q * stop, "sell", ch) > self.cfg["max_loss_per_trade"]:
            q -= 1
        return q

    def _exit(self, date, t, price, reason):
        p = self.a["pos"]
        ch = self.cfg["charges"]
        fill = price * (1 - self.slip)
        value = p["qty"] * fill
        cost = leg_charges(value, "sell", ch)
        self.a["cash"] += value - cost
        pnl = p["qty"] * (fill - p["entry"]) - p["buy_cost"] - cost
        risk = p["qty"] * (p["entry"] - p["stop"])
        tr = {"date": date, "symbol": p["sym"], "qty": p["qty"], "in_t": p["t"], "entry": round(p["entry"], 2),
              "stop": round(p["stop"], 2), "target": round(p["target"], 2), "out_t": t, "exit": round(fill, 2),
              "reason": reason, "charges": round(p["buy_cost"] + cost, 2), "pnl": round(pnl, 2),
              "r": round(pnl / risk, 2) if risk > 0 else None, "why": p["why"]}
        self.a["trades"].append(tr)
        self.a["pnl_today"] += pnl
        self.a["pos"] = None
        return tr

    def _enter(self, date, t, sym, price, sig):
        ch = self.cfg["charges"]
        fill = price * (1 + self.slip)
        if not sig["stop"] < fill < sig["target"]:
            return None
        q = self._size(fill, sig["stop"])
        if q < 1:
            return None
        cost = leg_charges(q * fill, "buy", ch)
        self.a["cash"] -= q * fill + cost
        self.a["pos"] = {"sym": sym, "qty": q, "entry": fill, "stop": sig["stop"], "target": sig["target"],
                         "t": t, "buy_cost": cost, "why": sig["why"]}
        self.a["trades_today"] += 1
        return self.a["pos"]

    def can_enter(self, t):
        c = self.cfg
        return (self.a["pos"] is None and c["entry_start"] <= t <= c["entry_end"]
                and self.a["trades_today"] < c["max_trades_per_day"]
                and self.a["pnl_today"] > -c["max_daily_loss"])

    def step(self, date, t, day, inds, idx, live_latest=None):
        """Process the bar starting at time t for every symbol.

        live_latest: None for backtest. In live mode, a dict {sym: latest close}; entries found on
        older bars are held in 'pending' and filled only at the latest close (what you could
        actually have done when the run happened)."""
        events = []
        p = self.a["pos"]
        sq = self.cfg.get("square_off", SQUARE_OFF_DEFAULT)
        if p and p["t"] < t:
            i = idx[p["sym"]].get(t)
            if i is not None:
                b = day[p["sym"]][i]
                if t >= sq:
                    events.append(self._exit(date, t, b["o"], "square-off 15:15"))
                elif b["l"] <= p["stop"]:
                    events.append(self._exit(date, t, min(b["o"], p["stop"]), "stop"))
                elif b["h"] >= p["target"]:
                    events.append(self._exit(date, t, max(b["o"], p["target"]), "target"))
        if self.can_enter(t):
            best = None
            for sym, bars in day.items():
                i = idx[sym].get(t)
                if i is None or bars[i]["c"] > self.cfg["max_price"]:
                    continue
                sig = self.fn(sym, bars, i, inds[sym], date)
                if sig and (best is None or sig["score"] > best[1]["score"]):
                    best = (sym, sig, bars[i]["c"])
            if best:
                if live_latest is None:
                    pos = self._enter(date, t, best[0], best[2], best[1])
                    if pos:
                        events.append({"entered": dict(pos)})
                else:
                    self.a["pending"][best[0]] = best[1]
        self.a["last_t"] = t
        return events

    def live_fill_pending(self, date, t, latest):
        """Live mode: after stepping the new bars, try pending signals at the latest price."""
        if not self.a["pending"] or not self.can_enter(t):
            self.a["pending"] = {}
            return None
        order = sorted(self.a["pending"].items(), key=lambda kv: -kv[1]["score"])
        self.a["pending"] = {}
        for sym, sig in order:
            if sym in latest:
                pos = self._enter(date, t, sym, latest[sym], sig)
                if pos:
                    return {"entered": dict(pos)}
        return None


def index_day(day):
    idx = {s: {b["t"]: i for i, b in enumerate(bars)} for s, bars in day.items()}
    times = sorted({b["t"] for bars in day.values() for b in bars})
    inds = {s: Ind(bars) for s, bars in day.items()}
    return idx, times, inds


def run_days(days, cfg, names=None):
    """Backtest: days = [(date, day_dict)] oldest first. Returns {name: account}."""
    names = names or cfg["strategies"]
    accts = {n: new_account(cfg["capital"]) for n in names}
    for date, day in days:
        idx, times, inds = index_day(day)
        for n in names:
            r = Runner(n, accts[n], cfg)
            r.start_day(date)
            for t in times:
                r.step(date, t, day, inds, idx)
            if accts[n]["pos"]:  # data ended before square-off
                p = accts[n]["pos"]
                last = day[p["sym"]][-1]
                r._exit(date, last["t"], last["c"], "end of data")
    return accts


def stats(trades, capital):
    n = len(trades)
    if not n:
        return {"trades": 0}
    wins = [x for x in trades if x["pnl"] > 0]
    loss = [x for x in trades if x["pnl"] <= 0]
    net = sum(x["pnl"] for x in trades)
    eq = peak = capital
    dd = 0.0
    for x in trades:
        eq += x["pnl"]
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    gross_w = sum(x["pnl"] for x in wins)
    gross_l = -sum(x["pnl"] for x in loss)
    rs = [x["r"] for x in trades if x["r"] is not None]
    return {
        "trades": n, "win_rate": round(len(wins) / n * 100, 1),
        "avg_win": round(gross_w / len(wins), 2) if wins else 0.0,
        "avg_loss": round(-gross_l / len(loss), 2) if loss else 0.0,
        "net": round(net, 2), "return_pct": round(net / capital * 100, 2),
        "profit_factor": round(gross_w / gross_l, 2) if gross_l else None,
        "avg_r": round(sum(rs) / len(rs), 3) if rs else None,
        "max_drawdown": round(dd, 2), "charges": round(sum(x["charges"] for x in trades), 2),
    }
