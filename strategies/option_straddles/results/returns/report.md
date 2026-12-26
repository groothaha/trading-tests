# Option straddles at bid and ask: fail

89 trades on 89 days, 2019-02-23 to 2026-07-31. Mean per day after costs: -0.1472. Versions tried: 6.

| Check | Result | Rule | Numbers |
|---|---|---|---|
| mean | fail | t of the daily mean >= 2 | t -14.15, lags 3 |
| bootstrap | fail | 95% interval of the daily mean is above 0 | low -0.1659, high -0.126 |
| costs | fail | mean stays above 0 with costs x1.5 | mean -0.2331, break_even_multiple 0.1431 |
| periods | fail | both halves of the sample are above 0 | first_half -0.1433, second_half -0.151, years_positive 0, years 8 |
| best_days | fail | mean stays above 0 without the best 3 days | mean -0.1569 |
| many_tries | fail | deflated Sharpe >= 0.95 after 6 tries | dsr 1.48e-09 |
| placebo | not run | no placebo returns were given |  |
| random_timing | not run | no random-timing comparison was given |  |

A pass does not rule out look-ahead, missing dead assets, or trades that could not be made.
