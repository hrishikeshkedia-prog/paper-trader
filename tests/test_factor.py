import numpy as np

from bot import factor
from bot.swing import INDEX, Market


def make(n=400, syms=6, seed=1):
    rng = np.random.default_rng(seed)
    dates = [str(np.datetime64("2020-01-01") + np.timedelta64(k, "D")) for k in range(n)]
    d = {INDEX: [[dt, 100 + k * 0.1, 0, 100 + k * 0.1, 100 + k * 0.1, 0] for k, dt in enumerate(dates)]}
    for j in range(syms):
        drift = 0.002 * j - 0.003
        px = 100 * np.exp(np.cumsum(rng.normal(drift, 0.01, n)))
        d[f"S{j}"] = [[dt, p, p, p, p, 1e7] for dt, p in zip(dates, px)]
    return Market(d)


def test_scores_rank_strongest_first():
    m = make()
    r = factor.scores(m, 399, factor.DEFAULT)
    assert r and r[0]["sym"] in ("S5", "S4")  # highest drift
    assert [x["rank"] for x in r] == list(range(1, len(r) + 1))


def test_step_buys_whole_shares_and_keeps_cash_non_negative():
    m = make()
    st = {"cash": 50000.0, "hold": {}, "charges": 0.0}
    ev, _ = factor.step(m, 399, st, {**factor.DEFAULT, "n": 3, "buffer": 4}, True)
    buys = [e for e in ev if "bought" in e]
    assert 1 <= len(buys) <= 3 and st["cash"] >= 0
    assert all(isinstance(h["qty"], int) and h["qty"] >= 1 for h in st["hold"].values())


def test_trailing_stop_sells():
    m = make()
    st = {"cash": 0.0, "charges": 0.0,
          "hold": {"S0": {"qty": 1, "entry": 100.0, "date": "2020-01-01", "cost": 100.0, "peak": 10_000.0}}}
    ev, _ = factor.step(m, 399, st, {**factor.DEFAULT, "trail": 0.15}, False)
    assert any(e.get("kind") == "stop" for e in ev) and "S0" not in st["hold"]


def test_simulate_runs():
    m = make(n=700)
    r = factor.simulate(m, {"n": 3, "buffer": 4}, "2020-01-01", "2021-12-31")
    assert r["final"] > 0 and r["max_drawdown_pct"] >= 0
