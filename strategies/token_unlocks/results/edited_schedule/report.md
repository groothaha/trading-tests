# Token unlocks, schedule edited later: pass

134 trades on 129 days, 2022-07-01 to 2026-08-29. Mean per day after costs: 0.07073. Versions tried: 9.

| Check | Result | Rule | Numbers |
|---|---|---|---|
| mean | pass | t of the daily mean >= 2 | t 4.305, lags 8 |
| bootstrap | pass | 95% interval of the daily mean is above 0 | low 0.03934, high 0.1018 |
| costs | pass | mean stays above 0 with costs x1.5 | mean 0.06866, break_even_multiple 18.13 |
| periods | pass | both halves of the sample are above 0 | first_half 0.0633, second_half 0.07804, years_positive 5, years 5 |
| best_days | pass | mean stays above 0 without the best 3 days | mean 0.06312 |
| many_tries | pass | deflated Sharpe >= 0.95 after 9 tries | dsr 0.9934 |
| placebo | not run | no placebo returns were given |  |
| random_timing | not run | no random-timing comparison was given |  |

A pass does not rule out look-ahead, missing dead assets, or trades that could not be made.
