# Order age and book imbalance (L4 data)

Registered verdict: **failed** (23 December 2026)

Question: when there are more bids than asks near the price, it tends to rise. Many orders last under a second, though. Is the signal better if those are ignored?

Data: a public dataset of individual Hyperliquid orders ([Zenodo 10.5281/zenodo.18184441](https://doi.org/10.5281/zenodo.18184441), CC BY 4.0). BTC, ETH and SOL, December 2025, four fixed hours a day: 20,019 usable one-minute windows over 31 days.

Method: I rebuilt the order book from the individual orders. In each 60-second window a trader must buy and sell once, and waits for a favourable imbalance. If none appears, they trade at the end. All fills are 0.5 s after the decision.

| Saving per entry | Mean | t |
|---|---|---|
| Orders at least 1 s old, vs trading at once | +0.60 bp | 15.5 |
| All orders, vs trading at once | +0.68 bp | 12.1 |
| Aged minus all (had to be above 0) | **−0.08 bp** | **−3.35** |

Reading: imbalance helped the timing, but my reason for the test was wrong. Removing the young orders made it slightly worse. The all-orders rule was only the comparison, so its saving does not count as a pass. The [entry timing test](entry_timing.md) checks it in another market.

Checks: the rebuilt book matched an event-by-event replay at 55 of 55 sampled times. A planted effect passed and random data failed, as they should.

Limits: small size at the best price, one month and three coins. The data does not record partial fills, so a partly filled order keeps its original size until it ends.
