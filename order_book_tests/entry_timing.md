# Imbalance timing on a Nasdaq-100 perpetual (L4 data)

**Registered verdict: failed** (25 December 2026)

**Question.** In the [order age test](order_age.md), waiting for a favourable imbalance saved 0.68 bp per entry at small size. Does that hold on the XYZ100 perpetual on Hyperliquid for a $50,000 order?

**Data.** My own recording of every order in the market, 20 to 24 December 2026: 67 weekday hours. Each fill walks the book for the full $50,000, one second after the decision.

| Result | Saving per entry | t |
|---|---|---|
| **XYZ100, $50,000 (needed 0.30 bp and t of 3)** | **+0.027 bp** | **1.93** |
| Part from the price moving the right way | +0.086 bp | 5.90 |
| S&P 500 perpetual, same rule | +0.008 bp | 0.64 |

**Reading.** The price did move the right way, but by the time the signal appeared the other side of the book was thinner. For $50,000 that took back about 0.06 of the 0.086 bp. The 95% range tops out near 0.055 bp, so a larger sample would be unlikely to reach the 0.30 bp bar.

**Change before the freeze.** The signal level of that test was reached in only 2.9% of windows here, so I lowered it. I chose the new level from how often it fired, before computing any savings. The original level did no better.

**Checks.** The rebuilt book matched an independent recount at 300 of 300 sampled times.

**Limits.** About four weekdays just before Christmas. The order age test differs in both market and order size, so the two effects cannot be separated.
