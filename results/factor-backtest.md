# Nifty 500 factor rules - backtest to 2026-12-24

Stocks: Nifty 500 (499 stocks with data). Start money ₹50,000, no additions. Whole shares, Indian delivery charges, 0.1% slippage.

**Read this first:** the list is today's index, so stocks that crashed out in past years are missing (survivorship bias). Past results are an upper bound, not a forecast. The Nifty 50 line is the price index (no dividends, about 1-1.5% a year less than an index fund really earned).

## since 2015

| version | yearly growth (CAGR) | worst fall | trades | profitable trades | charges | ₹50k became |
|---|---|---|---|---|---|---|
| Nifty 50 (hold) | 9.6% | 38.4% | - | - | - | ₹150,560 |
| factor_monthly | 23.3% | 31.9% | 302 | 45.7% | ₹21,665 | ₹614,823 |
| factor_trail | 20.2% | 33.1% | 342 | 42.4% | ₹20,046 | ₹452,188 |
| factor_weekly | 22.0% | 38.2% | 596 | 38.9% | ₹39,252 | ₹541,447 |
| momentum_only | 27.0% | 38.6% | 304 | 41.4% | ₹28,442 | ₹876,736 |
| lowvol_heavy | 13.7% | 27.5% | 230 | 46.5% | ₹9,505 | ₹233,305 |
| cash_switch | 19.3% | 33.9% | 373 | 47.2% | ₹20,677 | ₹412,066 |
| no_switch | 26.1% | 35.9% | 371 | 46.1% | ₹30,836 | ₹807,724 |
| top5 | 25.9% | 48.9% | 177 | 47.5% | ₹23,783 | ₹788,812 |
| top15 | 19.5% | 40.7% | 427 | 42.9% | ₹18,500 | ₹423,017 |

## since 2019

| version | yearly growth (CAGR) | worst fall | trades | profitable trades | charges | ₹50k became |
|---|---|---|---|---|---|---|
| Nifty 50 (hold) | 11.3% | 38.4% | - | - | - | ₹117,120 |
| factor_monthly | 23.2% | 28.4% | 218 | 42.7% | ₹10,309 | ₹263,814 |
| factor_trail | 24.3% | 32.7% | 245 | 41.6% | ₹12,039 | ₹282,777 |
| factor_weekly | 28.5% | 38.2% | 409 | 38.4% | ₹24,216 | ₹370,069 |
| momentum_only | 32.5% | 39.4% | 213 | 41.3% | ₹15,354 | ₹470,173 |
| lowvol_heavy | 15.1% | 22.2% | 175 | 42.9% | ₹6,092 | ₹152,945 |
| cash_switch | 23.0% | 32.8% | 261 | 47.1% | ₹12,451 | ₹260,746 |
| no_switch | 28.6% | 35.2% | 266 | 44.7% | ₹15,505 | ₹370,815 |
| top5 | 32.6% | 49.7% | 120 | 45.8% | ₹13,420 | ₹475,721 |
| top15 | 20.9% | 34.8% | 303 | 41.6% | ₹11,070 | ₹227,324 |

## since 2023 (recent)

| version | yearly growth (CAGR) | worst fall | trades | profitable trades | charges | ₹50k became |
|---|---|---|---|---|---|---|
| Nifty 50 (hold) | 8.6% | 15.8% | - | - | - | ₹69,461 |
| factor_monthly | 27.3% | 26.5% | 114 | 42.1% | ₹4,318 | ₹130,649 |
| factor_trail | 25.6% | 28.3% | 124 | 40.3% | ₹4,549 | ₹123,592 |
| factor_weekly | 20.5% | 27.7% | 217 | 31.3% | ₹7,711 | ₹104,970 |
| momentum_only | 20.4% | 37.3% | 112 | 40.2% | ₹4,042 | ₹104,573 |
| lowvol_heavy | 20.1% | 21.2% | 82 | 41.5% | ₹2,887 | ₹103,671 |
| cash_switch | 28.2% | 23.2% | 149 | 45.0% | ₹5,693 | ₹134,333 |
| no_switch | 28.5% | 29.3% | 139 | 42.4% | ₹5,290 | ₹135,406 |
| top5 | 38.0% | 28.5% | 64 | 40.6% | ₹4,734 | ₹179,772 |
| top15 | 18.4% | 33.3% | 163 | 39.3% | ₹4,695 | ₹97,986 |

## Year by year (since 2015)

| year | Nifty 50 | factor_monthly | factor_trail | factor_weekly | momentum_only | lowvol_heavy | cash_switch | no_switch | top5 | top15 |
|---|---|---|---|---|---|---|---|---|---|---|
| 2015 | -5.3% | +7.1% | +2.5% | -1.6% | +4.2% | +11.9% | -1.5% | +11.1% | +5.5% | +3.2% |
| 2016 | +3.0% | +8.6% | +6.2% | -2.6% | -1.0% | -3.3% | +2.6% | -0.1% | +14.8% | +6.6% |
| 2017 | +28.6% | +67.3% | +56.5% | +89.8% | +90.0% | +34.5% | +56.5% | +75.6% | +52.5% | +50.0% |
| 2018 | +3.2% | +0.6% | -1.2% | -18.2% | +0.1% | +4.6% | -5.8% | -3.6% | -9.5% | -1.7% |
| 2019 | +12.0% | -1.3% | -1.6% | +6.3% | +10.0% | +1.5% | -6.1% | +10.4% | +13.0% | -5.7% |
| 2020 | +14.9% | +31.4% | +31.9% | +61.3% | +112.8% | +23.0% | +41.9% | +69.1% | +53.9% | +51.5% |
| 2021 | +24.1% | +121.2% | +109.1% | +118.8% | +106.5% | +11.6% | +101.5% | +101.6% | +110.8% | +86.5% |
| 2022 | +4.3% | -6.3% | -15.1% | -8.3% | -10.5% | -1.9% | -12.5% | -6.6% | -27.3% | -5.9% |
| 2023 | +20.0% | +99.0% | +100.8% | +109.0% | +82.0% | +79.7% | +90.4% | +88.3% | +114.8% | +90.3% |
| 2024 | +8.8% | +41.2% | +44.3% | +21.8% | +44.0% | +35.2% | +29.3% | +53.7% | +64.2% | +32.8% |
| 2025 | +10.5% | -17.0% | -20.0% | -17.0% | -21.3% | -3.9% | -12.4% | -17.4% | +1.4% | -15.9% |
| 2026 | -3.2% | +0.4% | +0.8% | +0.3% | +0.3% | -4.0% | +9.5% | +2.5% | -1.0% | -1.9% |

## Years beating the Nifty 50

- factor_monthly: 8 of 12
- factor_trail: 8 of 12
- factor_weekly: 7 of 12
- momentum_only: 7 of 12
- lowvol_heavy: 6 of 12
- cash_switch: 7 of 12
- no_switch: 7 of 12
- top5: 9 of 12
- top15: 8 of 12

CAGR = average growth per year. Worst fall = biggest drop from a high point. A version is only worth using if it beats the Nifty across all three windows with a worst fall you could sit through.