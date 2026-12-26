# Making markets in Deribit options

**Result: rejected.** A model could tell bad fills from good ones on unseen days, but the fills it kept still lost money.

**Idea.** A market maker earns a small edge on each trade and loses when the price moves right after it. If those bad fills can be predicted, the rest may be profitable.

**Rule.** Take 5% of every incoming BTC or ETH option trade at the traded price, hedge delta at once with the perpetual, and value the position 5 minutes later. A logistic regression with 24 inputs, all from at least 100 ms before the trade, decides which fills to skip.

**Data.** My own recording of Deribit's public feed. Training: 29 November to 5 December 2026, 56,898 trades. Test: 6 to 10 December, 20,048 trades, used once.

| Test days | Result |
|---|---|
| All fills | −$23,253 |
| Fills the model kept | −$4,519 (95% range −$7,247 to −$2,271) |
| Gain over skipping the same volume at random | +$8,240 (95% range $6,527 to $9,841) |
| AUC, where 0.5 is guessing | 0.80 |

## Why it still lost

On the test days the book earned about $15,000 of edge at the moment of the fill and paid about $30,700 in fees. Skipping bad fills could not close that gap. Over all 12 days the full book lost $94,762 and no day was positive.

## Checks

- **Leak.** I trained the model 50 more times on shuffled labels. The middle result showed no real gain (P = 0.26, and 0.975 would have been suspicious).
- **Change to the plan.** The first plan used one shuffled model. On development days I saw that one can cross the line by chance, so I changed it to 50 before opening any training or test data. See [the amendment](original/PREREG_3d_tox_A1.md).
- **Shared checks: not judged.** They need 30 days and this has 12.

## Limits

- Two weeks from one market period, with gaps in the recording. The test had 118 usable hours and needed 72.
- Quotes were stored at most once per second, so faster effects are invisible.
- There is no queue model: the book simply gets a share of each trade. Market-maker fee discounts are not included.

`strategy.py` reads the per-trade table written by `original/tox3d.py`. That table is not included.
