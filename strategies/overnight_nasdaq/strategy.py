"""Buy QQQ at the close, sell at the next open, every night.

Downloads daily prices, writes one row per night, and runs the shared checks.
Prices are adjusted, so a dividend paid overnight is counted as income.
"""
import json
from pathlib import Path

import pandas as pd
import yfinance as yf

from backtest_checks import check, write

HERE = Path(__file__).parent
START, END = "1999-03-10", "2026-12-24"   # END is exclusive
COST = 0.0002      # 1 bp to buy, 1 bp to sell
TRIALS = 67        # versions of this idea already tried in earlier private research


def nights(px):
    """Each row is dated by the morning it ends. Nothing is decided, so nothing can leak."""
    night = px["Open"] / px["Close"].shift(1) - 1
    day = px["Close"] / px["Open"] - 1
    t = pd.DataFrame({"night": night, "day": day}).dropna()
    return tuple(t[c].rename("gross").round(8).rename_axis("date").reset_index().assign(cost=COST) for c in t)


def summary(x):
    """Yearly return, Sharpe ratio (no interest subtracted) and worst fall."""
    w = (1 + x).cumprod()
    return {"yearly_return": round(float(w.iloc[-1] ** (252 / len(x)) - 1), 4),
            "sharpe": round(float(x.mean() / x.std() * 252**.5), 2),
            "max_drawdown": round(float((w / w.cummax().clip(lower=1) - 1).min()), 3)}


if __name__ == "__main__":
    px = yf.download("QQQ", start=START, end=END, auto_adjust=True, progress=False, multi_level_index=False)
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    night, day = nights(px)
    night.to_csv(out / "returns.csv", index=False)
    day.to_csv(out / "daytime.csv", index=False)
    r = check(out / "returns.csv", TRIALS, placebo=out / "daytime.csv")
    write(r, out, "Overnight Nasdaq", out / "returns.csv")
    print((out / "report.md").read_text())
    s = {"overnight_after_costs": summary(night.gross - COST), "daytime_before_costs": summary(day.gross),
         "buy_and_hold": summary((1 + night.gross) * (1 + day.gross) - 1)}
    (out / "summary.json").write_text(json.dumps(s, indent=2) + "\n")
    print(json.dumps(s, indent=2))
