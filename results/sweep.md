# Strategy search (954 combinations, with luck check)

Data: 2026-09-09 to 2026-12-08 (60 trading days, 5-minute bars, 50 Nifty stocks). Pick period 2026-09-09..2026-11-06; check period 2026-11-09..2026-12-08. Judged at ₹50,000 so whole-share rounding doesn't distort the rules; charges and 0.05% slippage included.

## The answer in numbers

- Real combinations with 30+ trades in the pick period: 790; profitable there (avg R > 0): **55**.
- Random combinations with 30+ trades: 946; profitable there: **20**.
- **Luck bar** (best random avg R in the pick period): **0.191**.
- Real combinations in the top 15 that beat the luck bar: **0**.

## Top 15 real combinations (ranked on the pick period only)

| combination | pick trades | pick win % | pick avg R | pick PF | pick return % | check trades | check win % | check avg R | check PF | check return % |
|---|---|---|---|---|---|---|---|---|---|---|
| orb range_end=09:30, max_width=0.01, vol_mult=1.3, rr=3.0, side=both, mkt_filter=False | 57 | 45.6 | 0.181 | 1.14 | 3.43 | 27 | 29.6 | -0.424 | 0.28 | -10.06 |
| orb range_end=10:15, max_width=0.015, vol_mult=1.3, rr=2.0, side=short, mkt_filter=False | 43 | 62.8 | 0.147 | 1.61 | 6.76 | 21 | 23.8 | -0.249 | 0.32 | -4.31 |
| orb range_end=09:45, max_width=0.01, vol_mult=1.0, rr=3.0, side=both, mkt_filter=True | 46 | 56.5 | 0.143 | 1.34 | 4.87 | 27 | 25.9 | -0.408 | 0.29 | -10.26 |
| orb range_end=09:45, max_width=0.01, vol_mult=1.3, rr=3.0, side=both, mkt_filter=False | 46 | 56.5 | 0.143 | 1.25 | 3.4 | 28 | 28.6 | -0.428 | 0.28 | -10.14 |
| orb range_end=09:30, max_width=0.01, vol_mult=1.8, rr=3.0, side=both, mkt_filter=False | 48 | 43.8 | 0.119 | 1.04 | 0.74 | 25 | 32.0 | -0.32 | 0.39 | -6.69 |
| orb range_end=09:45, max_width=0.01, vol_mult=1.0, rr=2.0, side=both, mkt_filter=True | 49 | 55.1 | 0.118 | 1.26 | 3.98 | 29 | 27.6 | -0.374 | 0.33 | -10.69 |
| orb range_end=10:15, max_width=0.01, vol_mult=1.8, rr=2.0, side=short, mkt_filter=False | 32 | 53.1 | 0.103 | 1.18 | 1.8 | 16 | 25.0 | -0.216 | 0.38 | -2.97 |
| orb range_end=10:15, max_width=0.015, vol_mult=1.0, rr=2.0, side=short, mkt_filter=False | 45 | 57.8 | 0.101 | 1.36 | 4.69 | 22 | 13.6 | -0.366 | 0.13 | -7.96 |
| orb range_end=10:15, max_width=0.015, vol_mult=1.3, rr=3.0, side=short, mkt_filter=False | 41 | 65.9 | 0.097 | 1.44 | 4.6 | 21 | 23.8 | -0.249 | 0.32 | -4.31 |
| orb range_end=09:30, max_width=0.01, vol_mult=1.0, rr=2.0, side=short, mkt_filter=True | 35 | 48.6 | 0.094 | 1.28 | 3.26 | 13 | 23.1 | -0.216 | 0.36 | -3.69 |
| orb range_end=09:45, max_width=0.01, vol_mult=1.3, rr=1.5, side=both, mkt_filter=False | 52 | 57.7 | 0.085 | 1.11 | 1.69 | 30 | 30.0 | -0.404 | 0.3 | -10.83 |
| orb range_end=10:15, max_width=0.01, vol_mult=1.3, rr=2.0, side=short, mkt_filter=False | 35 | 48.6 | 0.085 | 1.12 | 1.35 | 18 | 27.8 | -0.282 | 0.33 | -4.14 |
| orb range_end=10:15, max_width=0.015, vol_mult=1.3, rr=1.5, side=short, mkt_filter=False | 44 | 63.6 | 0.083 | 1.35 | 4.03 | 21 | 23.8 | -0.249 | 0.32 | -4.31 |
| orb range_end=09:30, max_width=0.01, vol_mult=1.3, rr=2.0, side=both, mkt_filter=False | 62 | 45.2 | 0.078 | 0.99 | -0.33 | 29 | 31.0 | -0.381 | 0.33 | -10.43 |
| orb range_end=09:45, max_width=0.01, vol_mult=1.3, rr=3.0, side=long, mkt_filter=True | 33 | 51.5 | 0.078 | 1.08 | 0.94 | 18 | 38.9 | -0.291 | 0.51 | -4.83 |

## Top 5 random combinations (what luck looks like)

| combination | pick trades | pick win % | pick avg R | pick PF | pick return % | check trades | check win % | check avg R | check PF | check return % |
|---|---|---|---|---|---|---|---|---|---|---|
| random stop_pct=0.006, rr=2.0, side=short, mkt_filter=True | 40 | 60.0 | 0.191 | 1.41 | 4.81 | 20 | 30.0 | -0.315 | 0.45 | -4.13 |
| random stop_pct=0.01, rr=3.0, side=both, mkt_filter=True | 49 | 55.1 | 0.143 | 1.44 | 7.08 | 29 | 31.0 | -0.2 | 0.56 | -5.95 |
| random stop_pct=0.01, rr=2.0, side=both, mkt_filter=True | 51 | 56.9 | 0.138 | 1.47 | 7.21 | 29 | 34.5 | -0.211 | 0.54 | -6.22 |
| random stop_pct=0.006, rr=3.0, side=short, mkt_filter=True | 34 | 52.9 | 0.102 | 1.17 | 2.14 | 22 | 27.3 | -0.59 | 0.12 | -7.95 |
| random stop_pct=0.01, rr=1.5, side=both, mkt_filter=True | 53 | 54.7 | 0.102 | 1.35 | 5.58 | 30 | 36.7 | -0.21 | 0.52 | -6.4 |

**avg R** = average result per trade as a multiple of the amount risked. **PF** (profit factor) = money won / money lost; above 1 is profitable. A combination only counts as an edge if it beats the luck bar AND stays profitable in the check period.
