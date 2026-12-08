"""Daily price history (adjusted for splits/bonuses and dividends) for swing research.

    python -m bot.daily     # downloads max history for universe + Nifty 50 index + NIFTYBEES ETF
"""
import os

from . import data

EXTRA = ["^NSEI", "NIFTYBEES"]
PATH = os.path.join(data.ROOT, "data", "daily.json.gz")


def fetch_daily(symbols, period="max"):
    import yfinance as yf
    tick = [s if s.startswith("^") else s + ".NS" for s in symbols]
    df = yf.download(tick, period=period, interval="1d", group_by="ticker", auto_adjust=True,
                     threads=True, progress=False)
    out = {}
    for s, tk in zip(symbols, tick):
        try:
            sub = df[tk].dropna(subset=["Open", "High", "Low", "Close"])
        except KeyError:
            continue
        rows = []
        for ts, r in zip(sub.index, sub.itertuples()):
            if r.Close <= 0:
                continue
            rows.append([ts.strftime("%Y-%m-%d"), round(float(r.Open), 4), round(float(r.High), 4),
                         round(float(r.Low), 4), round(float(r.Close), 4), float(r.Volume or 0)])
        if rows:
            out[s] = rows
    return out


def main():
    d = fetch_daily(data.universe() + EXTRA)
    data.save_cache(d, PATH)
    print({k: (v[0][0], v[-1][0], len(v)) for k, v in d.items()})


if __name__ == "__main__":
    main()
