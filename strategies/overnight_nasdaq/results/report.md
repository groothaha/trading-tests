# Overnight Nasdaq: fail

6991 trades on 6991 days, 1999-03-11 to 2026-12-23. Mean per day after costs: 0.0003558. Versions tried: 67.

| Check | Result | Rule | Numbers |
|---|---|---|---|
| mean | pass | t of the daily mean >= 2 | t 3.651, lags 10 |
| bootstrap | pass | 95% interval of the daily mean is above 0 | low 0.000162, high 0.0005475 |
| costs | pass | mean stays above 0 with costs x1.5 | mean 0.0002558, break_even_multiple 2.779 |
| periods | pass | both halves of the sample are above 0 | first_half 0.0003862, second_half 0.0003255, years_positive 22, years 28 |
| best_days | pass | mean stays above 0 without the best 3 days | mean 0.0003264 |
| many_tries | fail | deflated Sharpe >= 0.95 after 67 tries | dsr 0.8134 |
| placebo | pass | t of (strategy - placebo) >= 2 | t 3.178, placebo_mean -0.000215, method same days |
| random_timing | not run | no random-timing comparison was given |  |

A pass does not rule out look-ahead, missing dead assets, or trades that could not be made.
