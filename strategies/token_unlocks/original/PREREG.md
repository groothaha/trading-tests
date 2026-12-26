# UNLOCK-PIT: token-unlock short, using only schedules visible at the time
Written 2026-12-24 before any return in this folder was computed. One run. If set A fails, the idea is closed.
Seen before: U1 (2026-09-28) used the edited dataset, +326 bp log on 1,095 events, +856 bp on 134 events >=10%. Set A overlaps it, so A tests
whether the edited dates made that result; it is not new evidence. Set B returns were never computed.

## Events
- A (events.py): each saved version of DefiLlama's schedule files (public copy, 2023-01 to 2026-03-21). An unlock counts if the version in force
  one day before entry listed it. Size = tokens unlocked that day / model supply the day before, from the same version, without
  non-circulating and burned parts. Sections that need the network use past values from the current dataset, or the event is dropped.
  Repeating unlocks fall at start + (i+1) x period, as in DefiLlama's supply chart (its event list, used in U1, is one period earlier).
- B (events_b.py): unlocks from 2026-10-11 12:00 to 2026-12-23 08:00 UTC listed in the snapshot saved 2026-10-04. Size = tokens / circulating
  supply then. Dates as DefiLlama lists them. Perp list as of 2026-09-28, so coins delisted since stay in.
- Both: Binance USDT perp trading 7 days before; per coin, unlocks >=1% within 30 days of the last counted one are skipped.

## Trade
Short $10K at the hourly open 7 days before the unlock, close 1 day after (last price if trading stopped). Simple return at 1x:
-(exit/entry - 1) + funding - costs (5 bp fee and 5 + 10 x sqrt(10,000 / dollar volume per minute) bp slippage, each side).
If the hourly high reaches +99% from entry, the result is -100% minus costs.
Basket: equal-weight short of all other coins in the sample over the same days (daily opens, no costs).

## Verdict
t = the smaller of the event t and the t of weekly averages.
**A passes** if all hold for unlocks >=10%: at least 40 events; mean net > 0; t >= 2.0; mean net minus basket > 0. Otherwise **FAIL**.
**B check**, unlocks >=1%, at least 20 events: if mean net <= 0, a pass on A becomes **UNDECIDED**.

## Reported only
A at >=5% and >=1%; B at >=5% and >=10%; without the best 3; per-coin mean; by year; worst trade; the old U1 set in simple returns; log returns.

## Before the freeze (no returns seen)
Counts: A 59 events >=10% (27 coins, 43 weeks), 480 >=1%; B 82 >=1% (42 coins), 7 >=10%. 38 of the 59 are in the edited dataset within a day.
Synthetic pass rate on A: no effect 0%, true +5% per trade 36%, +8% 76%. So a FAIL does not prove the effect is zero, but the idea is closed anyway.
