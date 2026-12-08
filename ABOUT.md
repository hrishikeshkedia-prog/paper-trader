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
