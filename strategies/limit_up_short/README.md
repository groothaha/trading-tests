# Shorting Korean stocks after a limit-up day

**Result: passed on paper, mostly not tradable.** The shares were hard to borrow.

**Idea.** Korean stocks can rise at most 30% in a day. A stock that closes at that limit often opens higher the next morning and then falls back.

**Rule.** After a close at the upper limit with at least 1 billion won traded, short at the next open and buy back at that day's close. The open has to be above the previous close, because Korea's uptick rule blocks the short otherwise. Costs are the 0.20% sale tax, 0.03% commission, one tick plus impact on each side, and borrowing at 20% a year.

| Sample | Trades | Days | Average | t by day | Winners |
|---|---|---|---|---|---|
| Backtest, March 2025 to September 2026 | 2,034 | 357 | +3.85% | 9.2 | 62% |
| Paper forward test, first look | 97 | 40 | +5.20% | 3.0 | 66% |
| Paper forward test to 24 December 2026 | 150 | 56 | +4.12% | 3.3 | 63% |

The first look was fixed in advance at 40 days and passed. The final one is set at 120 days, so the last row is an interim number. No orders were sent. This was one of 14 rules in the same registered study.

## Why I would not call it tradable

Both samples keep only stocks with some sign of borrowing: a short sale in the last 20 days or an open short position. That shows that somebody could borrow, not that I could. So I compared the trades with one broker's public list of shares that individuals can borrow, saved on 1 October 2026.

| Sample | On the list | Average on the list | Share of total profit from stocks not on it |
|---|---|---|---|
| Backtest | 176 of 2,034 (9%) | +2.35% (t 3.9) | 95% |
| Forward, first look | 1 of 97 | one trade | 99% |
| Forward to date | 4 of 150 | four trades | 97% |

This check came after the results. It uses one day's list for the whole period, so it is a rough guide.

## Other limits

- The gain is largest in small stocks: +5.1% where less than 1 billion won normally trades per day.
- The worst trade lost 31%.
- The backtest assumes a fill at the opening price.

**Shared checks: pass.** They cannot see whether the shares could be borrowed.
