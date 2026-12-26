"""Make markets in Deribit options and try to avoid the bad fills.

The book takes 5% of every incoming option trade at the traded price and hedges delta at once.
A logistic regression, using only what was known 100 ms before the trade, decides which fills to skip.
This is a short rewrite of the decision part of original/tox3d.py, which produced the registered result.

    python strategy.py TRADES.csv.gz    the per-trade table written by original/tox3d.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit
from scipy.stats import rankdata

HERE = Path(__file__).parent
SKIP = (0.05, 0.10, 0.20, 0.30, 0.50)           # shares of fills the model may skip, chosen on training days
OPTION_FEE, PERP_FEE = 0.0003, 0.00035


def pnl(t, seconds):
    """Dollars per fill after `seconds`. s is +1 if we bought the option, q the size, H the perpetual hedge."""
    edge = t.s * t.q * (t.mark0 - t.price) * t.F                       # bought below or sold above the mark
    fees = OPTION_FEE * t.q * t.F + PERP_FEE * t.H.abs() * t.fill
    return edge + t[f"markchg_{seconds}"] + t[f"hedge_{seconds}"] - fees, fees


def fit(Z, y):
    """Logistic regression with a ridge penalty of 0.5 on everything but the intercept."""
    def loss(w):
        z = w[0] + Z @ w[1:]
        r = expit(z) - y
        return np.logaddexp(0, z).sum() - y @ z + 0.5 * w[1:] @ w[1:], np.r_[r.sum(), Z.T @ r + w[1:]]
    w = minimize(loss, np.zeros(Z.shape[1] + 1), jac=True, method="L-BFGS-B",
                 options=dict(maxiter=10_000, gtol=1e-8, ftol=1e-15)).x
    return lambda Z: expit(w[0] + Z @ w[1:])


def threshold(p, money):
    """Cut-off with the best training profit. On a tie the smaller share is skipped."""
    cuts = [np.quantile(p, 1 - s) for s in SKIP]
    return max(cuts, key=lambda c: money[p <= c].sum())


def bootstrap(hour, *columns, draws=2000, seed=7):
    """Resample whole hours, because fills of the same hour are not independent."""
    h = pd.factorize(hour, sort=True)[0]
    n = h.max() + 1
    pick = np.random.default_rng(seed).integers(0, n, (draws, n))
    return [np.bincount(h, c, n)[pick].sum(1) for c in columns]


def auc(p, y):
    n1, n0 = y.sum(), (~y).sum()
    return (rankdata(p)[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def run(t):
    X = t.filter(regex="^x_").to_numpy()
    money, fees = pnl(t, 300)
    bad = pnl(t, 30)[0].to_numpy() < 0
    train, test = (t.period == 1).to_numpy(), (t.period == 2).to_numpy()
    mean, sd = np.nanmean(X[train], 0), np.nanstd(X[train], 0)
    Z = np.nan_to_num((X - mean) / np.where(sd > 0, sd, 1))             # a missing value becomes the training mean
    p = (model := fit(Z[train], bad[train].astype(float)))(Z)
    keep = p <= threshold(p[train], money[train].to_numpy())

    m, k, q = money[test], keep[test], t.q[test]
    skipped = q[~k].sum() / q.sum()
    A, K, Q, R = bootstrap(t.hour[test], m, m * k, q, q * ~k)
    ci = lambda x: np.percentile(x, [2.5, 97.5]).round().tolist()
    out = {"all_days_pnl": money.sum(), "test_pnl": m.sum(), "test_kept_pnl": m[k].sum(), "test_kept_ci": ci(K),
           "gain_over_random_skipping": m[k].sum() - (1 - skipped) * m.sum(), "gain_ci": ci(K - (1 - R / Q) * A),
           "share_skipped": skipped, "test_auc": auc(p[test], bad[test]), "test_fees": fees[test].sum(),
           "test_edge": t.edge[test].sum()}
    table = pd.DataFrame({"date": t.day, "gross": money + fees, "cost": fees})
    return out, table, keep


if __name__ == "__main__":
    trades = pd.read_csv(sys.argv[1])
    out, table, keep = run(trades)
    out = {k: round(float(v), 3) if not isinstance(v, list) else v for k, v in out.items()}
    (HERE / "results/summary.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))
    for name, rows in (("all_fills", table), ("kept_fills", table[keep])):
        rows.groupby("date", as_index=False).sum().round(4).to_csv(HERE / f"results/{name}.csv", index=False)
