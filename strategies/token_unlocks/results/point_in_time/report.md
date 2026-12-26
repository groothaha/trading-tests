# Token unlocks, schedule known at the time: fail

59 trades on 53 days, 2023-06-16 to 2026-03-27. Mean per day after costs: 0.01102. Versions tried: 9.

| Check | Result | Rule | Numbers |
|---|---|---|---|
| mean | fail | t of the daily mean >= 2 | t 0.4523, lags 8 |
| bootstrap | fail | 95% interval of the daily mean is above 0 | low -0.05371, high 0.06549 |
| costs | pass | mean stays above 0 with costs x1.5 | mean 0.009095, break_even_multiple 3.866 |
| periods | fail | both halves of the sample are above 0 | first_half 0.03763, second_half -0.01461, years_positive 3, years 4 |
| best_days | fail | mean stays above 0 without the best 3 days | mean -0.005996 |
| many_tries | fail | deflated Sharpe >= 0.95 after 9 tries | dsr 0.1371 |
| placebo | fail | t of (strategy - placebo) >= 2 | t 0.6942, placebo_mean -0.004531, method same days |
| random_timing | not run | no random-timing comparison was given |  |

A pass does not rule out look-ahead, missing dead assets, or trades that could not be made.
