# Shorting tokens before a large unlock

**Result: failed.** The idea looked strong until I used unlock schedules as they were visible at the time.

**Idea.** When locked tokens are released, new sellers may appear. So short the token before the date.

**Rule.** Short $10,000 seven days before an unlock of at least 10% of supply, and close one day after it. Costs are 5 bp in fees plus slippage per side, and funding is included. If the price doubles, the whole stake is lost.

| Schedule used | Trades | Average | t | Winners |
|---|---|---|---|---|
| Dataset as it looks today, edited later | 134 | +6.80% | 4.1 | 72% |
| **As visible one day before entry** | **59** | **+1.78%** | **0.6** | **64%** |

## How I found it

The unlock dates come from DefiLlama, whose schedule files are public and change over time. I took every saved version since 2023 and allowed an unlock only if the version in force one day before entry already listed it. The test was written and hashed before I calculated any return on this set. It needed t of at least 2.

The two samples cover different coins and years, so **not all of the difference comes from edited dates**. The 21 unlocks that were later moved or removed averaged +4.17%, and the 38 still in today's data +0.47%.

## Other results

- Compared with shorting a basket of the other coins over the same days, the average gain was +1.80% (t 0.82).
- One trade lost everything: CYBER, August 2025.
- 82 unlocks of at least 1% since October 2026 made +4.44%, but 0.55% less than the basket. Shorting almost any of these coins worked then.

## Shared checks

They **fail** the point-in-time test and **pass** the edited one. The tool reads returns only and cannot see that a date was not known yet.

## Limits

With 59 trades the test was weak: simulations showed that a true gain of 5% per trade would pass only 36% of the time. So this does not prove the effect is zero.

`strategy.py` holds the trade rule. The code that rebuilt the schedules is in `original/`. There, `engine.py` (prices and funding from Binance) comes from an earlier study and was not part of the hashed set.
