"""Short a Korean stock at the open after it closed limit-up, and buy it back at that day's close.

    python strategy.py DAILY.parquet    Date, code, mkt, Open, High, Low, Close, Volume
"""
import sys

import numpy as np
import pandas as pd

TAX, COMMISSION, BORROW = 0.0020, 0.0003, 0.20 / 365          # sale tax, round-trip fee, one day of borrowing at 20%
LIMIT, MIN_VALUE = 1.29, 1e9                                  # +30% limit with rounding, 1bn won traded


def tick(price):
    """Smallest price step on the Korea Exchange since January 2023."""
    return np.select([price < p for p in (2e3, 5e3, 2e4, 5e4, 2e5, 5e5)], [1, 5, 10, 50, 100, 500], 1000)


def slippage(price, value):
    """One tick plus an impact that depends on the median value traded over the 20 days before."""
    return tick(price) / price + np.select([value >= 5e9, value >= 1e9], [0.0005, 0.0010], 0.0020)


def trades(daily):
    d = daily[(daily.Volume > 0) & (daily.Open > 0) & (daily.code.str[-1] == "0")].sort_values(["code", "Date"])   # common shares
    d = d.assign(value=d.Close * d.Volume)
    g = d.groupby("code")
    before = g[["Date", "Close"]].shift(1)
    limit_up = ((d.Close / before.Close >= LIMIT) & (d.Close == d.High) & (d.value >= MIN_VALUE)
                & ((d.Date - before.Date).dt.days <= 5))
    usual = g.value.transform(lambda v: v.rolling(20, min_periods=1).median().shift(1)).where(g.cumcount() >= 5)
    e = d[limit_up.groupby(d.code).shift(1, fill_value=False)
          & (d.Open > before.Close)]                          # a short may not be sold at or below the last price
    return pd.DataFrame({"date": e.Date, "code": e.code, "gross": 1 - e.Close / e.Open,
                         "cost": TAX + COMMISSION + 2 * slippage(e.Open, usual[e.index]) + BORROW})


if __name__ == "__main__":
    r = trades(pd.read_parquet(sys.argv[1]))
    day = (r.gross - r.cost).groupby(r.date).mean()
    print(f"{len(r)} trades on {len(day)} days, mean {(r.gross - r.cost).mean():+.2%}, "
          f"t by day {day.mean() / day.sem():.2f}")
