"""Price data from Yahoo Finance (free, unofficial, may be delayed). Returns {date: {symbol: [bars]}}."""
import datetime
import gzip
import json
import os

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def universe(name="universe.txt"):
    with open(os.path.join(ROOT, name)) as f:
        return [l.strip() for l in f if l.strip() and not l.startswith("#")]


def now_ist():
    return datetime.datetime.now(IST)


def fetch(symbols, period="60d", interval="5m"):
    import yfinance as yf
    tick = [s if s.startswith("^") else s + ".NS" for s in symbols]
    df = yf.download(tick, period=period, interval=interval, group_by="ticker", auto_adjust=False,
                     threads=True, progress=False)
    out = {}
    for s, tk in zip(symbols, tick):
        try:
            sub = df[tk].dropna(subset=["Open", "High", "Low", "Close"])
        except KeyError:
            continue
        if sub.empty:
            continue
        idx = sub.index
        idx = idx.tz_convert("Asia/Kolkata") if idx.tz is not None else idx.tz_localize("Asia/Kolkata")
        for ts, row in zip(idx, sub.itertuples()):
            t = ts.strftime("%H:%M")
            if not "09:15" <= t < "15:30":
                continue
            d = ts.strftime("%Y-%m-%d")
            out.setdefault(d, {}).setdefault(s, []).append(
                {"t": t, "o": float(row.Open), "h": float(row.High), "l": float(row.Low),
                 "c": float(row.Close), "v": float(row.Volume or 0)})
    for d in out:
        for s in out[d]:
            out[d][s].sort(key=lambda b: b["t"])
    return out


NIFTY = "^NSEI"


def save_cache(days, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path, "wt") as f:
        json.dump(days, f, separators=(",", ":"))


def load_cache(path):
    with gzip.open(path, "rt") as f:
        return json.load(f)


def merge(old, new):
    """Keep every day seen so far (Yahoo only serves the last 60 days of 5-minute bars)."""
    out = dict(old)
    out.update(new)
    return out
