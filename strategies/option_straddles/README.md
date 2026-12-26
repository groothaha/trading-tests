# Cheap and expensive option straddles

**Result: rejected.** The strategy earned money at the middle price and lost heavily at the prices one could actually trade.

**Idea.** Goyal and Saretto (2009) compare a stock's past volatility with the volatility its options imply. When implied volatility is low by comparison, options look cheap. Buy those and sell the dear ones.

**Rule.** At each month's end, rank stocks by log(past volatility / implied volatility). Buy one straddle (a call and a put at the same strike) on each stock in the cheapest tenth and sell one on each in the dearest tenth. Hold about 30 days, to expiry.

**Data.** Option quotes from DoltHub and stock prices from Yahoo: 89 months, 2019 to 2026, 16,474 straddles.

| Price used | Sharpe ratio per year |
|---|---|
| Model price, no real quotes | +2.05 |
| Middle of the real bid and ask | +0.97 (t 2.7) |
| **Bought at the ask, sold at the bid** | **−5.64** |

## What it means

Half the spread was typically 14% of the premium for the dear options and 9% for the cheap ones, more than the strategy earns. For stocks with a half-spread of at most 5%, the Sharpe ratio was +0.56 at the middle price (t 1.5) and +0.04 at real quotes.

**Shared checks: fail** in all six parts that ran. Here a "day" in the report is one month, because the strategy trades monthly.

## Limits

- This test was not registered in advance.
- 29% of the straddles had no later stock price, mostly delisted companies, and were dropped. That probably makes the short side look better than it was.
- Orders between the bid and the ask might fill better. I did not test that.
