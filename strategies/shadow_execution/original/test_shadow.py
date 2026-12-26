"""Synthetic checks for shadow.py (hand-computed expectations). Run: python3.14 test_shadow.py"""
import numpy as np

import shadow as S

L = 10


def ev(rows):
    """rows: (t, 'T', side, px, amt) trade or (t, 'B', bid, ask, bsz, asz) book. Sorted like CoinDay: trades first."""
    rows = sorted(rows, key=lambda r: (r[0], 0 if r[1] == "T" else 1))
    ts = np.array([r[0] for r in rows], np.int64)
    typ = np.array([0 if r[1] == "T" else 1 for r in rows], np.int8)
    side = np.array([r[2] if r[1] == "T" else 0 for r in rows], np.int8)
    px = np.array([r[3] if r[1] == "T" else 0.0 for r in rows], float)
    amt = np.array([r[4] if r[1] == "T" else 0.0 for r in rows], float)
    bid = np.array([r[2] if r[1] == "B" else 0.0 for r in rows], float)
    ask = np.array([r[3] if r[1] == "B" else 0.0 for r in rows], float)
    bsz = np.array([r[4] if r[1] == "B" else 0.0 for r in rows], float)
    asz = np.array([r[5] if r[1] == "B" else 0.0 for r in rows], float)
    return ts, typ, side, px, amt, bid, ask, bsz, asz


def run(ex_rows, obs_rows, cands, start=100, end=1000, Q=1.0, init=(99.0, 101.0, 5.0, 5.0)):
    e = ev(ex_rows)
    o_t = np.array([r[0] for r in obs_rows], np.int64)
    o_b = np.array([r[1] for r in obs_rows], float); o_a = np.array([r[2] for r in obs_rows], float)
    c_t = np.array([c[0] for c in cands], np.int64); c_s = np.array([c[1] for c in cands], np.int8)
    c_z = np.array([c[2] for c in cands], float); c_k = np.array([c[3] for c in cands], np.int8)
    wev_t = np.array([start, end], np.int64); wev_k = np.array([0, 1], np.int8); wev_w = np.array([0, 0], np.int64)
    return S.sim(*e, o_t, o_b, o_a, c_t, c_s, c_z, c_k, wev_t, wev_k, wev_w, 1, Q, np.int64(L), *init)


def close(a, b, tol=1e-9):
    assert abs(a - b) <= tol, (a, b)


BASE_OBS = [(0, 99.0, 101.0)]


def test_queue_fill_and_cleanup():
    ex = [(205, "B", 99.0, 101.0, 5.0, 5.0), (210, "B", 99.0, 101.0, 5.0, 5.0),
          (300, "T", -1, 99.0, 3.0), (400, "T", -1, 99.0, 2.4), (500, "T", -1, 99.0, 1.0)]
    r = run(ex, BASE_OBS, [(200, 0, 0.6, 0)])
    sq, spx, mkq, tkq, clq, ovq, done_t, m0, cnt, f_t, f_s, f_px, f_q, f_mid, f_kind, f_w = r
    close(mkq[0, 0], 0.6); close(tkq[0, 0], 0.4); close(tkq[0, 1], 1.0); close(clq[0, 0], 0.4); close(clq[0, 1], 1.0)
    close(spx[0, 0], 0.6 * 99 + 0.4 * 101); close(spx[0, 1], 99.0); close(m0[0], 100.0)
    assert list(f_q.round(9)) == [0.4, 0.2] and list(f_kind) == [0, 0], (f_q, f_kind)
    assert cnt[0] == 1 and ovq.sum() == 0
    # cost formula through CoinDay.score
    cd = S.CoinDay.__new__(S.CoinDay)
    cd.Q = 1.0; cd.bex = np.array([0, 2000], np.int64); cd.mid_ex = np.array([100.0, 100.0])
    out = cd.score(r, np.array([True]))
    buy = (99.8 - 100) / 100 * 1e4 + 0.6 * 1.5 + 0.4 * 4.5
    sell = -(99.0 - 100) / 100 * 1e4 + 4.5
    close(out["cost"], (buy + sell) / 2, 1e-6)
    close(out["maker_share"], 0.3); close(out["cleanup_share"], 0.7)


def test_cancel_on_observed_change():
    ex = [(210, "B", 99.0, 101.0, 5.0, 5.0), (245, "B", 100.0, 101.0, 1.0, 5.0),
          (280, "B", 99.0, 101.0, 5.0, 5.0), (300, "T", -1, 99.0, 10.0)]
    obs = BASE_OBS + [(250, 100.0, 101.0)]
    r = run(ex, obs, [(200, 0, 1.0, 0)])
    mkq, cnt = r[2], r[8]
    assert mkq.sum() == 0 and cnt[2] == 1, (mkq, cnt)


def test_trade_through():
    ex = [(210, "B", 99.0, 101.0, 5.0, 5.0), (300, "T", -1, 98.0, 0.3)]
    r = run(ex, BASE_OBS, [(200, 0, 1.0, 0)])
    close(r[2][0, 0], 0.3); assert list(r[14]) == [1]


def test_cross_fill_ends_order():
    ex = [(210, "B", 99.0, 101.0, 5.0, 5.0), (300, "B", 98.0, 99.0, 1.0, 0.2), (400, "T", -1, 97.0, 5.0)]
    r = run(ex, BASE_OBS, [(200, 0, 1.0, 0)])
    close(r[2][0, 0], 0.2); assert list(r[14]) == [2]   # later trade-through does not fill: order ended


def test_alo_reject():
    ex = [(205, "B", 98.0, 99.0, 1.0, 1.0)]
    r = run(ex, BASE_OBS, [(200, 0, 1.0, 0)])
    assert r[8][3] == 1 and r[2].sum() == 0


def test_ioc_uses_book_at_effect_time():
    ex = [(205, "B", 99.0, 102.0, 5.0, 0.1)]
    r = run(ex, BASE_OBS, [(200, 0, 0.3, 1)])
    sq, spx, mkq, tkq, clq, ovq = r[:6]
    close(spx[0, 0], 0.3 * 102 + 0.7 * 102); close(ovq[0, 0], 0.2 + 0.6); close(clq[0, 0], 0.7)


def test_immediate():
    ex = [(105, "B", 99.0, 101.0, 5.0, 5.0)]
    r = run(ex, BASE_OBS, [(100, 0, 10.0, 1), (100, 1, 10.0, 1)])
    sq, spx, mkq, tkq, clq, ovq, done_t = r[:7]
    close(spx[0, 0], 101.0); close(spx[0, 1], 99.0); assert clq.sum() == 0 and list(done_t[0]) == [L, L]


def test_detect_adds():
    ot = np.array([1, 2, 3, 4, 5], np.int64)
    bid = np.array([99, 99, 100, 100, 100.0]); ask = np.array([101, 101, 101, 100.5, 100.5])
    bsz = np.array([5, 7, 2, 1, 1.0]); asz = np.array([5, 4, 4, 3, 6.0])
    t, side, d = S.detect_adds(ot, bid, ask, bsz, asz)
    got = sorted(zip(t.tolist(), side.tolist(), d.round(9).tolist()))
    assert got == [(2, 0, 2.0), (3, 0, 2.0), (4, 1, 3.0), (5, 1, 3.0)], got


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f(); print("ok", name)
