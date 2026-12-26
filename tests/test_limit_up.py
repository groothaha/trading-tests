import pandas as pd
import pytest


def stock(code, rows):
    d = pd.DataFrame(rows, columns=["Open", "High", "Low", "Close", "Volume"])
    return d.assign(code=code, Date=pd.bdate_range("2025-04-01", periods=len(d)))


FLAT = [(10_000, 10_000, 10_000, 10_000, 10_000)] * 6
LIMIT = (10_000, 13_000, 10_000, 13_000, 1_000_000)


def test_one_trade_by_hand(load):
    d = stock("000010", FLAT + [LIMIT, (14_000, 14_500, 12_000, 12_600, 500_000)])
    t = load("limit_up_short").trades(d)
    assert len(t) == 1 and t.date.iloc[0] == d.Date.iloc[-1]
    assert t.gross.iloc[0] == pytest.approx(0.10)
    # tax and commission, twice (one 10-won tick + 20 bp impact), one day of borrowing
    assert t.cost.iloc[0] == pytest.approx(0.0023 + 2 * (10 / 14_000 + 0.0020) + 0.20 / 365)


@pytest.mark.parametrize("code, limit, next_day", [
    ("000010", LIMIT, (13_000, 13_000, 12_000, 12_000, 1)),                         # uptick rule: open not above the close
    ("000010", (10_000, 13_000, 10_000, 12_800, 1_000_000), (14_000,) * 4 + (1,)),  # did not close at the limit
    ("000010", (10_000, 13_000, 10_000, 13_000, 1_000), (14_000,) * 4 + (1,)),      # too little traded
    ("000015", LIMIT, (14_000,) * 4 + (1,)),                                        # preferred share
])
def test_no_trade(load, code, limit, next_day):
    assert load("limit_up_short").trades(stock(code, FLAT + [limit, next_day])).empty


def test_stocks_do_not_mix(load):
    a, b = stock("000010", FLAT + [LIMIT]), stock("000020", [(20_000, 20_000, 19_000, 19_000, 1)] * 3)
    assert load("limit_up_short").trades(pd.concat([a, b], ignore_index=True)).empty
