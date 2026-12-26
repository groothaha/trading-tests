import numpy as np
import pytest

START = 1_000_000_000_000


def rest(load, events, cand=(0, 1.0), obs=()):
    """Bid 99 (size 5), ask 101 (size 5). Times are seconds after the window starts."""
    s, at = load("shadow_execution"), lambda sec: START + int(sec * 1_000_000)
    rows = [(at(t), kind == "quote", kind == "sell", px, amt, *book) for t, kind, px, amt, *book in events]
    cols = [np.array(c) for c in zip(*rows)]
    ev = (cols[0].astype(np.int64), cols[1].astype(bool), cols[2].astype(bool), *(c.astype(float) for c in cols[3:]))
    seen = (np.array([at(t) for t, _ in obs], np.int64), np.array([b for _, b in obs], float))
    return s.rest.py_func(1.0, START, ev, seen, (np.array([at(cand[0])]), np.array([cand[1]])), (99.0, 101.0, 5.0, 5.0), 99.0)


SAME = (99.0, 101.0, 5.0, 5.0)


def test_waits_for_the_queue(load):
    done, spent, _ = rest(load, [(1, "sell", 99.0, 3.0, *SAME), (2, "sell", 99.0, 2.4, *SAME)])
    assert (done, spent) == pytest.approx((0.4, 0.4 * 99))         # 5 were ahead of us and 5.4 traded


def test_not_yet_at_the_exchange(load):
    assert rest(load, [(0.1, "sell", 98.0, 9.0, *SAME)])[0] == 0   # orders need 200 ms to arrive


def test_trade_through_our_price(load):
    assert rest(load, [(1, "sell", 98.0, 0.3, *SAME)])[0] == pytest.approx(0.3)


def test_cancel_when_the_best_price_moves(load):
    up = (100.0, 101.0, 1.0, 5.0)
    events = [(1, "quote", 0, 0, *up), (3, "sell", 98.0, 9.0, *up)]
    assert rest(load, events, obs=[(1.5, 100.0)])[0] == 0
    assert rest(load, events)[0] == pytest.approx(1.0)             # without seeing the move we would have been filled


def test_rejected_if_it_would_cross(load):
    crossed = (98.0, 99.0, 1.0, 1.0)
    assert rest(load, [(0.1, "quote", 0, 0, *crossed), (1, "sell", 90.0, 9.0, *crossed)])[0] == 0
