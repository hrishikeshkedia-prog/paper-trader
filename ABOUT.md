# About this bot

**Paper trading only.** There is no broker connection and no code that can place a real order.

- Every 15 minutes in NSE market hours (Mon-Fri), GitHub Actions runs `bot/live.py` on GitHub's servers.
- It downloads 5-minute prices for the Nifty 50 stocks in `universe.txt` from Yahoo Finance (free, can be delayed).
- Four strategies each trade their own pretend ₹1,000 account (`config.json`), long only, intraday only,
  whole shares, max ₹20 loss a trade, max ₹40 loss a day, max 5 trades a day, everything sold by 15:15.
- Results go to `README.md` (scoreboard), `results/trades.csv` (every trade) and `state/accounts.json`.
- `random` is a coin-flip baseline. A strategy is only interesting if it clearly beats it over 50+ trades.
- `bot/backtest.py` (run from the Actions tab: backtest -> Run workflow) tests all strategies on the last
  ~60 days and checks the choice on days it was not chosen on.

Known optimism: Yahoo data delays, GitHub's timer can start runs late, and fills ignore order-book depth.
Real results would be somewhat worse than paper.

## Nifty 500 factor versions (added 26 Dec 2026)

`bot/factor.py` scores every Nifty 500 stock on momentum (6- and 12-month rise adjusted for price swings) and
low volatility, skips thinly traded stocks and stocks below their 200-day average, and holds the 10 best scores
in equal amounts. Three live versions (`bot/factor_live.py`, state in `state/factor.json`) each start with
₹50,000 cash and no stocks and run every Friday with the weekly bot; their section is added to the Friday report.
`bot/factor_backtest.py` (Actions -> factor-backtest) tests them and six other combinations on 10+ years of
Nifty 500 history and writes `results/factor-backtest.md`. That history uses today's index list, so it is
optimistic (survivorship bias).
