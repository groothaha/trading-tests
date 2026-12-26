import pandas as pd
import pytest


def test_one_straddle_by_hand(load):
    s = load("option_straddles")
    row = lambda days, k, cp, bid, ask, delta: dict(date="2024-01-01", act_symbol="AB.C", expiration=pd.Timestamp("2024-01-01") + pd.Timedelta(days=days),
                                                    strike=k, call_put=cp, bid=bid, ask=ask, delta=delta)
    chain = pd.DataFrame([row(30, 100, "Call", 3, 5, .52), row(30, 100, "Put", 3, 5, -.48), row(30, 105, "Call", 1, 2, .35),
                          row(30, 105, "Put", 6, 8, -.65), row(45, 100, "Call", 4, 6, .5), row(45, 100, "Put", 4, 6, -.5)])
    w = s.pick(chain)
    assert (w.sym.item(), w.dte.item(), w.strike.item()) == ("AB-C", 30, 100)
    prices = pd.DataFrame({"AB-C": [50.0, 56.0, 56.0]}, index=pd.to_datetime(["2024-01-01", "2024-01-31", "2024-02-05"]))
    r = s.returns(w, prices).iloc[0]                                # +12%, so a strike of 100 pays 12
    assert (r.mid, r.long, r.short) == pytest.approx((12 / 8 - 1, 12 / 10 - 1, 1 - 12 / 6))


def test_cost_is_the_spread(load):
    s = load("option_straddles")
    w = pd.DataFrame(dict(date=["m"] * 2, dec=[9, 0], mid=[0.10, -0.20], long=[0.05, 0], short=[0, 0.12]))
    m = s.monthly(w).iloc[0]
    assert (m.gross, m.gross - m.cost) == pytest.approx((0.15, 0.085))
