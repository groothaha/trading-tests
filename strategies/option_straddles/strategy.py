"""Each month buy straddles on stocks whose options look cheap and sell them where they look dear.

Cheap means that past volatility is high compared with implied volatility (Goyal and Saretto, 2009).
Every straddle is held to expiry, about 30 days, so each one is paid for only once.

    python strategy.py CHAINS_FOLDER RANKS.parquet PRICES.parquet
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
CHEAP, DEAR = 9, 0                              # deciles of log(past volatility / implied volatility)


def pick(chain):
    """One straddle per stock: closest to 30 days, then closest to a call delta of 0.5."""
    c = chain.assign(sym=chain.act_symbol.str.replace(".", "-"), **{k: pd.to_numeric(chain[k]) for k in ("strike", "bid", "ask", "delta")},
                     **{k: pd.to_datetime(chain[k]) for k in ("date", "expiration")})
    c = c.assign(dte=(c.expiration - c.date).dt.days)
    w = c.pivot_table(index=["date", "sym", "expiration", "dte", "strike"], columns="call_put", values=["bid", "ask", "delta"]).dropna()
    w.columns = [f"{a}_{b[0]}" for a, b in w.columns]
    w = w[(w.bid_C > 0) & (w.bid_P > 0)].reset_index()
    return (w.assign(a=(w.dte - 30).abs(), b=(w.delta_C - 0.5).abs()).sort_values(["sym", "a", "b"])
             .groupby("sym").head(1).drop(columns=["a", "b"]))


def returns(w, prices):
    """Return on the premium: at the middle price, bought at the ask, and sold at the bid."""
    def close(sym, date):
        i = prices.index.searchsorted(date, "right") - 1
        return prices[sym].iloc[i] if sym in prices else np.nan
    move = np.array([close(s, x) / close(s, d) if x <= prices.index[-1] else np.nan for s, d, x in zip(w.sym, w.date, w.expiration)])
    bid, ask = w.bid_C + w.bid_P, w.ask_C + w.ask_P
    mid = (bid + ask) / 2
    spot = w.strike + (w.bid_C + w.ask_C - w.bid_P - w.ask_P) / 2      # put-call parity, so splits do not matter
    paid = (spot * move - w.strike).abs()
    w = w.assign(mid=paid / mid - 1, long=paid / ask - 1, short=1 - paid / bid)
    return w[w.mid.notna() & ((ask - bid) / 2 / mid < 0.5)]


def monthly(w):
    """Half the money buys the cheap decile, half sells the dear one. Cost is what crossing the spread takes."""
    m = w.groupby(["date", "dec"])[["mid", "long", "short"]].mean().unstack()
    gross = (m["mid"][CHEAP] - m["mid"][DEAR]) / 2
    net = (m["long"][CHEAP] + m["short"][DEAR]) / 2
    return pd.DataFrame({"gross": gross, "cost": gross - net}).dropna()


def sharpe(x):
    return x.mean() / x.std() * 12**0.5


if __name__ == "__main__":
    folder, ranks, prices = Path(sys.argv[1]), pd.read_parquet(sys.argv[2]), pd.read_parquet(sys.argv[3]).sort_index()
    prices.index = pd.to_datetime(prices.index).tz_localize(None)
    w = pd.concat(pick(pd.read_parquet(f)) for f in sorted(folder.glob("*.parquet")))
    w = w.merge(ranks.rename(columns={"act_symbol": "sym"})[["date", "sym", "dec"]], on=["date", "sym"])
    r = monthly(returns(w, prices))
    r.round(8).to_csv(HERE / "results/returns.csv")
    print(f"{len(r)} months. Sharpe at the middle price {sharpe(r.gross):+.2f}, at bid and ask {sharpe(r.gross - r.cost):+.2f}")
