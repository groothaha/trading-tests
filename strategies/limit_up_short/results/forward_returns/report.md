# Limit-up short, paper forward test: pass

150 trades on 56 days, 2026-09-28 to 2026-12-22. Mean per day after costs: 0.03611. Versions tried: 1.

| Check | Result | Rule | Numbers |
|---|---|---|---|
| mean | pass | t of the daily mean >= 2 | t 3.548, lags 3 |
| bootstrap | pass | 95% interval of the daily mean is above 0 | low 0.01634, high 0.05633 |
| costs | pass | mean stays above 0 with costs x1.5 | mean 0.03171, break_even_multiple 5.104 |
| periods | pass | both halves of the sample are above 0 | first_half 0.03968, second_half 0.03255, years_positive 1, years 1 |
| best_days | pass | mean stays above 0 without the best 3 days | mean 0.02878 |
| many_tries | pass | deflated Sharpe >= 0.95 after 1 tries | dsr 0.9984 |
| placebo | not run | no placebo returns were given |  |
| random_timing | not run | no random-timing comparison was given |  |

A pass does not rule out look-ahead, missing dead assets, or trades that could not be made.
