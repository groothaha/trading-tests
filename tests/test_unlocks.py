import pandas as pd
import pytest

H, D = 3_600_000, 86_400_000
UNLOCK = 100 * D


def bars(last, high=None, hours=10 * 24):
    t = [UNLOCK - 8 * D + i * H for i in range(hours)]
    b = pd.DataFrame({"open": 100.0, "high": 101.0, "volume": 600_000.0}, index=t)
    b.loc[b.index >= UNLOCK, "open"] = last
    if high:
        b.loc[UNLOCK - D, "high"] = high
    return b


def test_profit_funding_and_cost(load):
    funding = pd.Series({UNLOCK - 9 * D: 0.5, UNLOCK - D: 0.002, UNLOCK: -0.001})  # the first is before entry
    gross, cost = load("token_unlocks").short(bars(90.0), funding, UNLOCK)
    assert gross == pytest.approx(0.10 + 0.001)
    assert cost == pytest.approx(2 * (5 + 5 + 10) / 1e4)                           # $10,000 trades per minute


def test_doubling_loses_everything(load):
    assert load("token_unlocks").short(bars(90.0, high=200.0), pd.Series(dtype=float), UNLOCK)[0] == -1


def test_trading_stops_before_the_exit(load):
    gross, _ = load("token_unlocks").short(bars(80.0, hours=8 * 24 + 5), pd.Series(dtype=float), UNLOCK)
    assert gross == pytest.approx(0.20)


def test_close_unlocks_are_skipped(load):
    e = pd.DataFrame({"perp": ["A", "A", "A", "B"], "t_u": [0, 29 * D, 30 * D, 5 * D]})
    assert load("token_unlocks").spaced(e).t_u.tolist() == [0, 30 * D, 5 * D]


def test_slippage_uses_the_hour_before(load):
    b = bars(90.0)
    b.loc[b.index >= UNLOCK - 7 * D, "volume"] = 6e12              # huge volume, but only from entry on
    _, cost = load("token_unlocks").short(b, pd.Series(dtype=float), UNLOCK)
    assert cost == pytest.approx((5 + 5 + 10 + 5 + 5) / 1e4, abs=1e-5)
