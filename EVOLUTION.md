# How new trading versions are tried, kept or stopped

Set up 26 Dec 2026 at Mitesh's request: every week, try new versions, keep the ones that work, stop the ones that don't.
A weekly review (Saturday) follows these rules. They exist to stop the classic mistake of "always switch to whatever
did best last month", which only chases luck. PAPER ONLY throughout.

## Rules

1. **Getting into the live test.** A new idea is first added to `VARIANTS` in `bot/factor_backtest.py` and tested on the
   Nifty 500 history. It goes live (added to `VERSIONS` in `bot/factor_live.py`, starting with ₹50,000 and no stocks) only if:
   - it beats holding the Nifty 50 in **all three** backtest windows (since 2015, 2019, 2023), and
   - its yearly growth (CAGR) is at least as good as the best live factor version's in **two of the three** windows, and
   - its worst fall in the backtest is **35% or less**.
2. **Limits.** At most **5** live factor versions at once, and at most **1** new live version a week.
3. **Being stopped.** A live version is never stopped in its first **8 live weeks** (too little data). After that it is stopped if
   - since its start it is more than **3 percentage points behind the Nifty 50** *and* behind the best live factor version, or
   - its live worst fall reaches **25%** (stopped at any time, this one doesn't wait 8 weeks).
   A stopped version is removed from `VERSIONS`; its history stays in `state/factor.json` and is listed below.
4. **The original five Friday-rule versions** (`bot/weekly_live.py`) are not changed by this review; they are compared in the
   17 March 2027 verdict.
5. **Every change goes in through a pull request** for Mitesh to approve (he asked never to push without asking first).
   Each pull request says what was tried, the numbers, and which rule allowed the change.
6. **Ideas to try** (one or two a week): different momentum look-backs, adding a quality score once company accounts are
   available, sector limits (max 3 stocks per sector), volatility-scaled position sizes, a slower market switch (Nifty below its
   200-day average for 2+ weeks), equal-weight vs score-weight, and combinations with the trailing stop.

## Log

| date | change | why (numbers) |
|---|---|---|
| 2026-12-26 | Started factor_monthly, factor_trail, factor_weekly (₹50k each, from 24 Dec close) | first versions |
| 2026-12-26 | Nifty 500 backtest of 6 candidates: none promoted | no_switch worst fall 35.9%, top5 48.9%, momentum_only 38.6% (over the 35% limit); cash_switch and top15 and lowvol_heavy slower than the best live version in 2+ windows |
