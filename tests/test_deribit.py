import numpy as np
import pandas as pd
import pytest


def test_pnl_by_hand(load):
    t = pd.DataFrame(dict(s=[1.0], q=[2.0], price=[0.010], mark0=[0.011], F=[50_000.0], H=[-1.0], fill=[50_000.0],
                          markchg_300=[-30.0], hedge_300=[10.0]))
    money, fees = load("deribit_mm").pnl(t, 300)
    assert fees[0] == pytest.approx(0.0003 * 2 * 50_000 + 0.00035 * 50_000)       # 30 + 17.5
    assert money[0] == pytest.approx(100 - 30 + 10 - 47.5)                        # edge is 2 x 0.001 x 50,000


def test_threshold_skips_the_losers(load):
    p = np.arange(100) / 100
    money = np.where(p >= 0.8, -1.0, 1.0)
    cut = load("deribit_mm").threshold(p, money)
    assert money[p <= cut].sum() == 80


def test_model_and_auc(load):
    s = load("deribit_mm")
    x = np.random.default_rng(0).normal(size=(4000, 2))
    y = np.random.default_rng(1).random(4000) < 1 / (1 + np.exp(-(0.5 + 2 * x[:, 0])))
    p = s.fit(x, y.astype(float))(x)
    assert s.auc(p, y) > 0.8 and p.mean() == pytest.approx(y.mean(), abs=1e-3)
    assert s.auc(np.array([.1, .2, .3, .4]), np.array([False, True, False, True])) == 0.75
