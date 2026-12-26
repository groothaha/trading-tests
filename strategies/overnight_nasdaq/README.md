# Overnight Nasdaq

**Result: not shown.** It passes six of the seven checks that ran and fails the one that corrects for how many versions I tried.

**Idea.** Stock indices have earned much of their return while the US market is closed. This is well known; I did not discover it.

**Rule.** Buy QQQ at the close and sell at the next open, every night. No filter, no stop, no leverage. Cost: 1 bp to buy and 1 bp to sell.

| 1999-03-11 to 2026-12-23 | Yearly return | Sharpe | Worst fall |
|---|---|---|---|
| Overnight, after costs | 8.3% | 0.62 | −39% |
| Daytime, before costs | −3.0% | −0.02 | −88% |
| Buy and hold | 10.5% | 0.50 | −83% |

## What supports it

- t = 3.65 over 6,991 nights. Both halves of the sample are positive, and so are 22 of 28 years.
- Nights beat days on the same dates (t = 3.18).

- It is not only market exposure. Measured against buying and holding QQQ, the strategy has a beta of 0.28, and 2.1 bp per day is left over (t = 2.5).

## What does not

- **Many tries.** I had tried 67 versions of this idea in earlier private research. After correcting for that, the deflated Sharpe ratio is 0.81 and the rule needs 0.95.
- **Costs.** The average night earns 5.6 bp before costs, so costs of about 2.8 times my assumption would remove all of it. The verdict also depends on them: see the table below.
- **Long falls.** 2022 lost 10.7 bp per night on average.
- **It earned less than buying and holding,** with smaller falls.

| Cost per night | Deflated Sharpe ratio (needs 0.95) | Shared checks |
|---|---|---|
| 0.5 bp | 0.99 | pass |
| 1 bp | 0.96 | pass |
| **2 bp, used here** | **0.81** | **fail** |
| 3 bp | 0.49 | fail |

I made this table after seeing the result. Earlier private versions, tested at a lower futures cost, passed.

## Limits

I knew this effect existed before running this script, so this is a re-check and not a blind test. The rule, cost and number of tries were set before the shared checks were run and were not changed afterwards. Daily open and close prices may not be fillable at size, and interest on idle cash is not counted.

Run: `python strategies/overnight_nasdaq/strategy.py`. Numbers may move slightly because Yahoo revises adjusted prices.
