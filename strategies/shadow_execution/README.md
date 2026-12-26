# Shadow execution on Hyperliquid

**Result: half passed.** Resting orders were cheaper than aggressive ones. Copying other traders' orders was no better than resting at random times.

**Idea.** Maciejewski, "Model-Free Passive Execution via Order-Level Shadowing" (arXiv 2609.18019), places a passive order whenever somebody else does and reports good results in S&P 500 futures. I tested whether that works on a crypto exchange with public data.

**Task.** Buy and sell $10,000 in every 10-minute window. Fees are 1.5 bp for resting orders and 4.5 bp for aggressive ones. Orders arrive 200 ms after the decision.

**Data.** Best bid, best ask and trades from Tardis free samples: 17 days (the first of each month, July 2025 to November 2026), BTC, ETH and SOL.

| Method | Before fees | Fees | Total cost |
|---|---|---|---|
| Shadow: rest when somebody else does | +1.59 bp | 1.52 | **3.11 bp** |
| Random: same orders at random times | +1.56 bp | 1.52 | 3.08 bp |
| Aggressive: follow 2% of trades | −0.04 bp | 4.50 | 4.46 bp |
| Immediate: cross at once | +0.18 bp | 4.50 | 4.68 bp |

| Registered question | Difference | t | Verdict |
|---|---|---|---|
| Is shadowing cheaper than aggressive orders? | −1.35 bp | −15.8 | **Passed** |
| Is it cheaper than random timing? | +0.03 bp | +0.63 | **Failed** |

## What it means

The saving came from the lower fee. Before fees, resting orders cost about 1.6 bp more, because they tend to fill when the price is moving through them. With 17 daily averages the t values are −11.6 and +0.63, and shadowing beat aggressive orders on all 17 days.

**Shared checks: not judged.** They need 30 days and this has 17.

## Limits

- Top-of-book data does not show single orders. The paper cancels when the copied order is cancelled, and I could not. So the second result does not reject the paper's full method.
- Queue position is estimated: a new order waits behind everything shown at its price.
- One order per side, and no market impact.

The registration is not included because it also mentions unrelated work. Its hash is in [HASHES.txt](../../HASHES.txt).
