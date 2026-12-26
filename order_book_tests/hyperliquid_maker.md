# Making markets on Hyperliquid with a Binance signal

**Registered verdict: rejected** (27 November 2026)

**Question.** Binance futures tend to move before Hyperliquid. If a maker quotes at Hyperliquid's best price and pulls a quote when Binance moves against it, does it make money?

**Data.** Tardis free sample days: the first of each month from July 2025 to November 2026 (17 days). BTC, ETH and SOL, best bid and ask plus trades.

**Fill model.** $10,000 quotes, a $50,000 position limit and 200 ms order delay. A new order joins behind the full displayed size and moves up only when trades at that price use up the queue. The main case assumes a zero maker fee, which is better than a new account gets.

| Result | Value |
|---|---|
| Average simulated day, three coins | −$52,504 (t −6.88) |
| Days with a profit | 0 of 17 |
| Value per fill after 1 s / 10 s / 60 s | −0.91 / −1.29 / −1.37 bp |
| Maker rebate needed to break even | 1.38 bp (best available: 0.3 bp) |

**The signal was real.** With no signal the maker lost $77,119 a day. With a Binance feed delayed by 60 seconds, as a placebo, it lost $73,217. With the real signal it lost $52,504.

**Why it still lost.** The median spread was 0.13 bp (BTC), 0.41 bp (ETH) and 0.50 bp (SOL). A resting order was usually filled as the price moved through it, and that cost several times the half-spread. Changing the order delay to 100 or 400 ms changed the number of fills but not the loss per fill.

**Bug found before the verdict.** The check for stale Binance data measured time since the last *price change*, not the last message, so it dropped most of the day. I fixed it after looking at one test day. No rule changed.

**Limits.** The simulated maker saw Hyperliquid about 220 ms late, so this says nothing about a firm running its own node. Quoting deeper in the book and skewing quotes by inventory were not tested.
