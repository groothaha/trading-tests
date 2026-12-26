import pandas as pd
import pytest


def test_nights_by_hand(load):
    s = load("overnight_nasdaq")
    px = pd.DataFrame({"Open": [100.0, 102.0, 99.0], "Close": [101.0, 100.0, 110.0]},
                      index=pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"]))
    night, day = s.nights(px)
    assert list(night.date.astype(str)) == ["2024-01-03", "2024-01-04"]
    assert night.gross.tolist() == pytest.approx([102 / 101 - 1, 99 / 100 - 1], abs=1e-8)
    assert day.gross.tolist() == pytest.approx([100 / 102 - 1, 110 / 99 - 1], abs=1e-8)
    assert (night.cost == s.COST).all()
