# Limit-up short, backtest: pass

2034 trades on 357 days, 2025-04-01 to 2026-09-23. Mean per day after costs: 0.03427. Versions tried: 14.

| Check | Result | Rule | Numbers |
|---|---|---|---|
| mean | pass | t of the daily mean >= 2 | t 8.232, lags 5 |
| bootstrap | pass | 95% interval of the daily mean is above 0 | low 0.02611, high 0.04251 |
| costs | pass | mean stays above 0 with costs x1.5 | mean 0.02994, break_even_multiple 4.958 |
| periods | pass | both halves of the sample are above 0 | first_half 0.02759, second_half 0.04091, years_positive 2, years 2 |
| best_days | pass | mean stays above 0 without the best 3 days | mean 0.03292 |
| many_tries | pass | deflated Sharpe >= 0.95 after 14 tries | dsr 1 |
| placebo | not run | no placebo returns were given |  |
| random_timing | not run | no random-timing comparison was given |  |

A pass does not rule out look-ahead, missing dead assets, or trades that could not be made.
