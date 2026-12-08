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
# Each takes params p and returns None or {"side": "long"|"short", "stop", "target", "score", "why"}
# for an entry at the close of bar i. p["side"] is "long", "short" or "both".

def _sides(p):
    s = p.get("side", "long")
    return ("long", "short") if s == "both" else (s,)


def orb(sym, bars, i, ind, date, p=None):
    p = {"range_end": "09:45", "min_width": 0.002, "max_width": 0.015, "vol_mult": 1.3, "rr": 2.0, **(p or {})}
    b = bars[i]
    re_ = p["range_end"]
    if b["t"] < re_:
        return None
    rng = [x for x in bars[:i] if x["t"] < re_]
    if len(rng) < 3:
        return None
    hi = max(x["h"] for x in rng)
    lo = min(x["l"] for x in rng)
    width = (hi - lo) / lo
    if not p["min_width"] <= width <= p["max_width"]:
        return None
    prev = bars[max(0, i - 10):i]
    avgv = sum(x["v"] for x in prev) / len(prev) if prev else 0
    if not avgv or b["v"] < p["vol_mult"] * avgv:
        return None
    after = [x for x in bars[:i] if x["t"] >= re_]
    for side in _sides(p):
        if side == "long" and b["c"] > hi and not any(x["c"] > hi for x in after):
            risk = b["c"] - lo
            return {"side": "long", "stop": lo, "target": b["c"] + p["rr"] * risk, "score": b["v"] / avgv,
                    "why": f"broke above opening range {lo:.2f}-{hi:.2f} on {b['v'] / avgv:.1f}x volume"}
        if side == "short" and b["c"] < lo and not any(x["c"] < lo for x in after):
            risk = hi - b["c"]
            return {"side": "short", "stop": hi, "target": b["c"] - p["rr"] * risk, "score": b["v"] / avgv,
                    "why": f"broke below opening range {lo:.2f}-{hi:.2f} on {b['v'] / avgv:.1f}x volume"}
    return None


def vwap_pullback(sym, bars, i, ind, date, p=None):
    p = {"min_gain": 0.005, "max_risk": 0.012, "rr": 2.0, **(p or {})}
    b = bars[i]
    if not "10:00" <= b["t"] <= "13:30" or i < 7:
        return None
    gain = b["c"] / bars[0]["o"] - 1
    vw = ind.vwap[i]
    for side in _sides(p):
        if side == "long" and gain >= p["min_gain"] and vw > ind.vwap[i - 6] \
                and b["l"] <= vw * 1.001 and b["c"] > vw and b["c"] > b["o"]:
            stop = min(b["l"], vw) * 0.998
            risk = b["c"] - stop
            if 0 < risk <= p["max_risk"] * b["c"]:
                return {"side": "long", "stop": stop, "target": b["c"] + p["rr"] * risk, "score": gain,
                        "why": f"up {gain * 100:.1f}% today, bounced off VWAP {vw:.2f}"}
        if side == "short" and -gain >= p["min_gain"] and vw < ind.vwap[i - 6] \
                and b["h"] >= vw * 0.999 and b["c"] < vw and b["c"] < b["o"]:
            stop = max(b["h"], vw) * 1.002
            risk = stop - b["c"]
            if 0 < risk <= p["max_risk"] * b["c"]:
                return {"side": "short", "stop": stop, "target": b["c"] - p["rr"] * risk, "score": -gain,
                        "why": f"down {-gain * 100:.1f}% today, rejected at VWAP {vw:.2f}"}
    return None


def mean_reversion(sym, bars, i, ind, date, p=None):
    p = {"rsi": 25, "dist": 0.01, "target": "vwap", **(p or {})}
    b = bars[i]
    if not "10:30" <= b["t"] <= "14:00" or i < 16:
        return None
    r = ind.rsi[i - 1]
    vw = ind.vwap[i]
    if r is None:
        return None
    for side in _sides(p):
        if side == "long" and r < p["rsi"] and b["c"] < vw * (1 - p["dist"]) and b["c"] > bars[i - 1]["h"]:
            stop = min(x["l"] for x in bars[i - 6:i + 1]) * 0.999
            risk = b["c"] - stop
            tgt = vw if p["target"] == "vwap" else b["c"] + float(p["target"]) * risk
            if risk > 0 and tgt - b["c"] >= risk * 0.99:
                return {"side": "long", "stop": stop, "target": tgt, "score": (vw - b["c"]) / b["c"],
                        "why": f"oversold (RSI {r:.0f}) {((vw - b['c']) / b['c']) * 100:.1f}% under VWAP, turned up"}
        if side == "short" and r > 100 - p["rsi"] and b["c"] > vw * (1 + p["dist"]) and b["c"] < bars[i - 1]["l"]:
            stop = max(x["h"] for x in bars[i - 6:i + 1]) * 1.001
            risk = stop - b["c"]
            tgt = vw if p["target"] == "vwap" else b["c"] - float(p["target"]) * risk
            if risk > 0 and b["c"] - tgt >= risk * 0.99:
                return {"side": "short", "stop": stop, "target": tgt, "score": (b["c"] - vw) / b["c"],
                        "why": f"overbought (RSI {r:.0f}) {((b['c'] - vw) / b['c']) * 100:.1f}% over VWAP, turned down"}
    return None


def random_entry(sym, bars, i, ind, date, p=None):
    """Coin-flip baseline: random entries, fixed stop/target. Real rules must clearly beat it."""
    p = {"stop_pct": 0.006, "rr": 2.0, "seed": 0, "rate": 8, **(p or {})}
    b = bars[i]
    if not "09:45" <= b["t"] <= "14:30":
        return None
    h = int(hashlib.md5(f"{p['seed']}{date}{sym}{b['t']}".encode()).hexdigest()[:8], 16)
    if h % 1000 >= p["rate"]:
        return None
    side = _sides(p)[(h >> 11) % len(_sides(p))]
    d = b["c"] * p["stop_pct"]
    if side == "long":
        return {"side": "long", "stop": b["c"] - d, "target": b["c"] + p["rr"] * d, "score": h % 997, "why": "random baseline"}
    return {"side": "short", "stop": b["c"] + d, "target": b["c"] - p["rr"] * d, "score": h % 997, "why": "random baseline"}


TYPES = {"orb": orb, "vwap_pullback": vwap_pullback, "mean_reversion": mean_reversion, "random": random_entry}
STRATEGIES = TYPES  # backwards name

PLAIN = {
    "orb": "Opening range breakout: trade the first strong break out of the early-morning high/low range; stop at the other side of the range.",
    "vwap_pullback": "VWAP pullback: on a stock already moving strongly today, enter when it comes back to its average traded price (VWAP) and turns away again.",
    "mean_reversion": "Mean reversion: fade a sharp stretched move (extreme RSI, far from VWAP) once it turns; target back toward VWAP.",
    "random": "Random baseline: random entries with fixed stop/target. Anything real must beat this.",
}


def spec(entry):
    """Config entry -> (name, type, params). Accepts "orb" or {"name","type","params"}."""
    if isinstance(entry, str):
        return entry, entry, {}
    return entry["name"], entry["type"], entry.get("params", {})


# ---------------- account / day simulator ----------------

def new_account(capital):
    return {"cash": float(capital), "pos": None, "day": None, "trades_today": 0, "pnl_today": 0.0,
            "last_t": None, "trades": [], "pending": {}}


def market_dir(nifty_bars, t):
    """+1 if the Nifty 50 is above today's open at the bar starting t, -1 if below, 0 unknown."""
    if not nifty_bars:
        return 0
    last = None
    for b in nifty_bars:
        if b["t"] > t:
            break
        last = b
    if last is None:
        return 0
    o = nifty_bars[0]["o"]
    return 1 if last["c"] > o else -1 if last["c"] < o else 0


class Runner:
    """Steps one strategy's paper account through a day's bars.

    Entry: at the close of the signal bar (+/- slippage). Exits from the next bar on: stop first if
    stop and target are both inside one bar (conservative); a gap through the stop fills at the
    bar's open; square-off at the square_off bar's open. Shorts are intraday only (sold first,
    bought back the same day). No leverage: a short ties up cash equal to its value.
    """

    def __init__(self, name, acct, cfg, stype=None, params=None):
        self.name, self.a, self.cfg = name, acct, cfg
        self.fn = TYPES[stype or name]
        self.p = params or {}
        self.slip = cfg["slippage_pct"] / 100
        self.mkt_filter = bool(self.p.get("mkt_filter"))

    def start_day(self, date):
        if self.a["day"] != date:
            self.a.update(day=date, trades_today=0, pnl_today=0.0, last_t=None, pending={})

    def _cost(self, qty, entry, exit_, side):
        ch = self.cfg["charges"]
        if side == "long":
            return leg_charges(qty * entry, "buy", ch), leg_charges(qty * exit_, "sell", ch)
        return leg_charges(qty * entry, "sell", ch), leg_charges(qty * exit_, "buy", ch)

    def _size(self, price, stop, side):
        risk = abs(price - stop)
        if risk <= 0 or price > self.cfg["max_price"]:
            return 0
        c_in, c_out = self._cost(1, price, stop, side)
        q = math.floor(self.cfg["max_loss_per_trade"] / (risk + c_in + c_out))
        q = max(0, min(q, math.floor(self.a["cash"] / (price * 1.001))))
        while q > 0 and q * risk + sum(self._cost(q, price, stop, side)) > self.cfg["max_loss_per_trade"]:
            q -= 1
        return q

    def _exit(self, date, t, price, reason):
        p = self.a["pos"]
        side = p.get("side", "long")
        fill = price * (1 - self.slip) if side == "long" else price * (1 + self.slip)
        _, c_out = self._cost(p["qty"], p["entry"], fill, side)
        move = (fill - p["entry"]) if side == "long" else (p["entry"] - fill)
        pnl = p["qty"] * move - p["buy_cost"] - c_out
        self.a["cash"] += p["qty"] * p["entry"] + p["qty"] * move - c_out
        risk = p["qty"] * abs(p["entry"] - p["stop"])
        tr = {"date": date, "symbol": p["sym"], "side": side, "qty": p["qty"], "in_t": p["t"],
              "entry": round(p["entry"], 2), "stop": round(p["stop"], 2), "target": round(p["target"], 2),
              "out_t": t, "exit": round(fill, 2), "reason": reason, "charges": round(p["buy_cost"] + c_out, 2),
              "pnl": round(pnl, 2), "r": round(pnl / risk, 2) if risk > 0 else None, "why": p["why"]}
        self.a["trades"].append(tr)
        self.a["pnl_today"] += pnl
        self.a["pos"] = None
        return tr

    def _enter(self, date, t, sym, price, sig):
        side = sig.get("side", "long")
        fill = price * (1 + self.slip) if side == "long" else price * (1 - self.slip)
        ok = sig["stop"] < fill < sig["target"] if side == "long" else sig["target"] < fill < sig["stop"]
        if not ok:
            return None
        q = self._size(fill, sig["stop"], side)
        if q < 1:
            return None
        c_in, _ = self._cost(q, fill, fill, side)
        self.a["cash"] -= q * fill + c_in
        self.a["pos"] = {"sym": sym, "side": side, "qty": q, "entry": fill, "stop": sig["stop"],
                         "target": sig["target"], "t": t, "buy_cost": c_in, "why": sig["why"]}
        self.a["trades_today"] += 1
        return self.a["pos"]

    def can_enter(self, t):
        c = self.cfg
        return (self.a["pos"] is None and c["entry_start"] <= t <= c["entry_end"]
                and self.a["trades_today"] < c["max_trades_per_day"]
                and self.a["pnl_today"] > -c["max_daily_loss"])

    def _allowed(self, sig, mdir):
        if not self.mkt_filter:
            return True
        return (sig["side"] == "long" and mdir > 0) or (sig["side"] == "short" and mdir < 0)

    def step(self, date, t, day, inds, idx, live_latest=None, nifty=None):
        events = []
        p = self.a["pos"]
        sq = self.cfg.get("square_off", SQUARE_OFF_DEFAULT)
        if p and p["t"] < t:
            i = idx[p["sym"]].get(t)
            if i is not None:
                b = day[p["sym"]][i]
                long_ = p.get("side", "long") == "long"
                if t >= sq:
                    events.append(self._exit(date, t, b["o"], "square-off 15:15"))
                elif (b["l"] <= p["stop"]) if long_ else (b["h"] >= p["stop"]):
                    events.append(self._exit(date, t, min(b["o"], p["stop"]) if long_ else max(b["o"], p["stop"]), "stop"))
                elif (b["h"] >= p["target"]) if long_ else (b["l"] <= p["target"]):
                    events.append(self._exit(date, t, max(b["o"], p["target"]) if long_ else min(b["o"], p["target"]), "target"))
        if self.can_enter(t):
            mdir = market_dir(nifty, t) if self.mkt_filter else 0
            best = None
            for sym, bars in day.items():
                i = idx[sym].get(t)
                if i is None or bars[i]["c"] > self.cfg["max_price"]:
                    continue
                sig = self.fn(sym, bars, i, inds[sym], date, self.p)
                if sig and self._allowed(sig, mdir) and (best is None or sig["score"] > best[1]["score"]):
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


def prepare(days):
    """[(date, day)] -> list of (date, day_without_index, idx, times, inds, nifty_bars). Reusable across runs."""
    NIFTY = "^NSEI"
    out = []
    for date, day in days:
        nifty = day.get(NIFTY)
        d = {s: b for s, b in day.items() if s != NIFTY}
        idx, times, inds = index_day(d)
        out.append((date, d, idx, times, inds, nifty))
    return out


def run_prepared(prep, cfg, entries):
    accts = {}
    specs = [spec(e) for e in entries]
    for name, _, _ in specs:
        accts[name] = new_account(cfg["capital"])
    for date, day, idx, times, inds, nifty in prep:
        for name, stype, params in specs:
            r = Runner(name, accts[name], cfg, stype, params)
            r.start_day(date)
            for t in times:
                r.step(date, t, day, inds, idx, nifty=nifty)
            if accts[name]["pos"]:
                p = accts[name]["pos"]
                last = day[p["sym"]][-1]
                r._exit(date, last["t"], last["c"], "end of data")
    return accts


def run_days(days, cfg, names=None):
    """Backtest: days = [(date, day_dict)] oldest first. Returns {name: account}."""
    return run_prepared(prepare(days), cfg, names or cfg["strategies"])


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
