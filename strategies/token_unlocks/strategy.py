"""Short a token from 7 days before a large unlock until 1 day after it.

The rule is the same in both tests. Only the list of unlocks differs: edited later, or as it was visible then.

    python strategy.py BARS.pkl EVENTS.csv    hourly bars and funding per coin, and one row per unlock
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HOUR, DAY = 3_600_000, 86_400_000               # milliseconds
BEFORE, AFTER = 7 * DAY, 1 * DAY
USD, FEE = 10_000, 5.0                          # position size, exchange fee in bp per side


def one_side_cost(dollars_per_minute):
    """Fee plus slippage in bp. Slippage grows with our size compared with the trading going on."""
    return FEE + 5 + 10 * np.sqrt(USD / (dollars_per_minute or 1))


def short(bars, funding, unlock):
    """Return (gross, cost) of one trade as fractions, or None if the coin was not trading.

    bars: open, high, volume in dollars by hour. funding: rate by time, received by a short when positive.
    """
    start, end = unlock - BEFORE, unlock + AFTER
    if start not in bars.index:
        return None
    if end not in bars.index:                   # trading stopped: use the last price there is
        held = bars.index[(bars.index > start) & (bars.index < end)]
        if held.empty:
            return None
        end = held[-1]
    entry, exit_ = bars.open[start], bars.open[end]
    minute = bars.volume.shift(1, fill_value=0) / 60
    cost = (one_side_cost(minute[start]) + one_side_cost(minute[end])) / 1e4
    if bars.high.loc[start : end - 1].max() >= 1.99 * entry:
        return -1.0, cost                       # the price doubled: the whole stake is gone
    paid = funding[(funding.index > start) & (funding.index <= end)].sum()
    return 1 - exit_ / entry + paid, cost


def spaced(events, days=30):
    """Skip an unlock that comes within 30 days of the last one used for the same coin."""
    last, keep = {}, []
    for e in events.sort_values(["perp", "t_u"]).itertuples():
        if e.t_u - last.get(e.perp, -np.inf) >= days * DAY:
            last[e.perp] = e.t_u
            keep.append(e.Index)
    return events.loc[keep]


def run(events, bars, funding, min_size=10):
    rows = []
    for e in spaced(events[events.size_pct >= 1]).itertuples():
        if e.size_pct >= min_size and (r := short(bars[e.perp], funding[e.perp], e.t_u)):
            rows.append((pd.Timestamp(e.t_u, unit="ms").normalize(), *r))
    return pd.DataFrame(rows, columns=["date", "gross", "cost"]).sort_values("date")


if __name__ == "__main__":
    data = pd.read_pickle(sys.argv[1])
    r = run(pd.read_csv(sys.argv[2]), data["bars"], data["funding"])
    net = r.gross - r.cost
    print(f"{len(r)} trades, mean {net.mean():+.2%}, t {net.mean() / net.sem():.2f}, winners {(net > 0).mean():.0%}")
