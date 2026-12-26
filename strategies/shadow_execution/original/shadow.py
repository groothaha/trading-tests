"""shadow_hl: Shadow-PPOV on Hyperliquid perps, L1 proxy (PREREG.md, 2026-12-13).

Queue / fill rules are the ones of ~/ladder/search/hl_3h.py (opt_search 3h), unchanged.
usage:
  python3.14 shadow.py                 run all coin-days (resumable) -> result.json
  python3.14 shadow.py --only DAY COIN run one coin-day (not saved)
  python3.14 shadow.py --summary       verdicts + report tables -> summary.json
"""
import json
import os
import sys
import time
import zlib

import numba as nb
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.expanduser("~/data/crypto/tardis_3h")
RES = f"{HERE}/result.json"
SUM = f"{HERE}/summary.json"
DAYS = [f"{y}-{m:02d}-01" for y, m in [(2025, 7), (2025, 8), (2025, 9), (2025, 10), (2025, 11), (2025, 12)] +
        [(2026, m) for m in range(1, 12)]]
COINS = ["BTC", "ETH", "SOL"]
Q_USD = 10_000.0
WIN = 600_000_000            # µs, window length
DEC = 599_000_000            # µs, decision period inside a window
GAP_MAX = 30_000_000         # µs, max book gap inside a valid window
PRE = 30_000_000             # µs, window validity starts this long before the window
FEE_M, FEE_T = 1.5, 4.5      # bp, HL base tier
RHO_ADD, RHO_PRINT = 0.05, 0.02
L_MAIN = 200_000
HORIZ = [1_000_000, 5_000_000, 30_000_000]

INF = 1e300


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


@nb.njit(cache=True)
def sim(ev_ts, ev_typ, ev_side, ev_px, ev_amt, ev_bid, ev_ask, ev_bsz, ev_asz,
        o_t, o_bid, o_ask, c_t, c_side, c_size, c_kind,
        wev_t, wev_kind, wev_w, n_win, Q, L, b0, a0, bs0, as0):
    tiny = Q * 1e-9
    NB = 1 << 16
    e_t = np.zeros(NB, np.int64); e_k = np.zeros(NB, np.int8); e_s = np.zeros(NB, np.int8)
    e_sz = np.zeros(NB); e_g = np.zeros(NB, np.int64)
    eh = 0; et = 0
    cb, ca, cbs, cas = b0, a0, bs0, as0
    ob, oa = b0, a0
    ch_state = np.zeros(2, np.int8); ch_px = np.zeros(2); ch_rem = np.zeros(2); ch_q = np.zeros(2)
    ch_gen = np.zeros(2, np.int64); ch_canreq = np.zeros(2, np.bool_); busy = np.zeros(2, np.int64)
    gen = 0
    rem = np.zeros(2); pend_ioc = np.zeros(2)
    win_cur = -1; win_open = False
    sq = np.zeros((n_win, 2)); spx = np.zeros((n_win, 2)); mkq = np.zeros((n_win, 2)); tkq = np.zeros((n_win, 2))
    clq = np.zeros((n_win, 2)); ovq = np.zeros((n_win, 2)); done_t = np.full((n_win, 2), -1, np.int64)
    m0 = np.zeros(n_win); w_t0 = np.zeros(n_win, np.int64)
    cnt = np.zeros(6, np.int64)   # place, skip, cancel, reject, ioc, effect-overflow
    MAXF = 2_000_000
    f_t = np.zeros(MAXF, np.int64); f_s = np.zeros(MAXF, np.int8); f_px = np.zeros(MAXF); f_q = np.zeros(MAXF)
    f_mid = np.zeros(MAXF); f_kind = np.zeros(MAXF, np.int8); f_w = np.zeros(MAXF, np.int64)
    nf = 0
    ie = 0; io = 0; ic = 0; iw = 0
    ne = len(ev_ts); no = len(o_t); nc = len(c_t); nw = len(wev_t)
    BIG = np.int64(9_000_000_000_000_000_000)
    while True:
        te = ev_ts[ie] if ie < ne else BIG
        to = o_t[io] if io < no else BIG
        tw = wev_t[iw] if iw < nw else BIG
        tc = c_t[ic] if ic < nc else BIG
        X = min(te, to, tw, tc)
        flush_all = X == BIG
        # ---- apply due effects (eff time <= X); book state is the one as of the effect time
        while eh < et and (flush_all or e_t[eh % NB] <= X):
            j = eh % NB; eh += 1
            k = e_k[j]; s = e_s[j]; T = e_t[j]
            if k == 1:     # place
                if ch_gen[s] == e_g[j] and ch_state[s] == 1:
                    p = ch_px[s]
                    rej = (p >= ca) if s == 0 else (p <= cb)
                    if rej:
                        ch_state[s] = 0; busy[s] = T; cnt[3] += 1
                    else:
                        ch_state[s] = 2
                        if s == 0:
                            ch_q[s] = cbs if p == cb else (0.0 if p > cb else INF)
                        else:
                            ch_q[s] = cas if p == ca else (0.0 if p < ca else INF)
            elif k == 2:   # cancel
                if ch_gen[s] == e_g[j] and ch_state[s] != 0:
                    ch_state[s] = 0; busy[s] = T; cnt[2] += 1
            elif k == 3:   # IOC
                pend_ioc[s] -= e_sz[j]
                if win_cur >= 0:
                    f = min(e_sz[j], rem[s])
                    if f > tiny:
                        w = win_cur
                        px = ca if s == 0 else cb
                        disp = cas if s == 0 else cbs
                        sq[w, s] += f; spx[w, s] += f * px; tkq[w, s] += f
                        if f > disp:
                            ovq[w, s] += f - disp
                        rem[s] -= f
                        if rem[s] <= tiny and done_t[w, s] < 0:
                            done_t[w, s] = T - w_t0[w]
            else:          # cleanup of window e_g[j]
                w = e_g[j]
                if win_cur == w:
                    for s2 in range(2):
                        ch_state[s2] = 0
                        if rem[s2] > tiny:
                            f = rem[s2]
                            px = ca if s2 == 0 else cb
                            disp = cas if s2 == 0 else cbs
                            sq[w, s2] += f; spx[w, s2] += f * px; tkq[w, s2] += f; clq[w, s2] += f
                            if f > disp:
                                ovq[w, s2] += f - disp
                            rem[s2] = 0.0
                        pend_ioc[s2] = 0.0
                    win_cur = -1
        if flush_all:
            break
        if te == X:
            # ---- exchange event
            T = te
            if ev_typ[ie] == 0:    # trade: sell taker hits our bid (s=0), buy taker hits our ask (s=1)
                sd = ev_side[ie]
                if sd != 0:
                    s = 0 if sd < 0 else 1
                    if ch_state[s] == 2 and win_cur >= 0:
                        px = ev_px[ie]; amt = ev_amt[ie]; p = ch_px[s]; f = 0.0; kind = 0
                        if (s == 0 and px < p) or (s == 1 and px > p):
                            f = min(ch_rem[s], amt); kind = 1
                        elif px == p:
                            ch_q[s] -= amt
                            if ch_q[s] < 0:
                                f = min(ch_rem[s], -ch_q[s]); ch_q[s] = 0.0; kind = 0
                        if f > 0:
                            w = win_cur
                            sq[w, s] += f; spx[w, s] += f * p; mkq[w, s] += f
                            rem[s] -= f; ch_rem[s] -= f
                            if rem[s] <= tiny and done_t[w, s] < 0:
                                done_t[w, s] = T - w_t0[w]
                            if nf < MAXF:
                                f_t[nf] = T; f_s[nf] = s; f_px[nf] = p; f_q[nf] = f; f_mid[nf] = (cb + ca) / 2
                                f_kind[nf] = kind; f_w[nf] = w; nf += 1
                            if ch_rem[s] <= tiny:
                                ch_state[s] = 0; busy[s] = T + L
            else:                  # best quotes after the block
                cb = ev_bid[ie]; ca = ev_ask[ie]; cbs = ev_bsz[ie]; cas = ev_asz[ie]
                for s in range(2):
                    if ch_state[s] != 2 or win_cur < 0:
                        continue
                    p = ch_px[s]; f = 0.0
                    if s == 0:
                        if p >= ca:
                            f = min(ch_rem[s], cas)
                        elif p == cb:
                            ch_q[s] = min(ch_q[s], cbs)
                        elif p > cb:
                            ch_q[s] = 0.0
                    else:
                        if p <= cb:
                            f = min(ch_rem[s], cbs)
                        elif p == ca:
                            ch_q[s] = min(ch_q[s], cas)
                        elif p < ca:
                            ch_q[s] = 0.0
                    if f > 0:
                        w = win_cur
                        sq[w, s] += f; spx[w, s] += f * p; mkq[w, s] += f
                        rem[s] -= f
                        if rem[s] <= tiny and done_t[w, s] < 0:
                            done_t[w, s] = T - w_t0[w]
                        if nf < MAXF:
                            f_t[nf] = T; f_s[nf] = s; f_px[nf] = p; f_q[nf] = f; f_mid[nf] = (cb + ca) / 2
                            f_kind[nf] = 2; f_w[nf] = w; nf += 1
                    if f > 0:   # crossed-book fill ends the order (rest dropped), as in 3h
                        ch_state[s] = 0; busy[s] = T + L
            ie += 1
        elif to == X:
            # ---- observation (what we have received by local time X)
            if o_bid[io] < o_ask[io]:
                ob = o_bid[io]; oa = o_ask[io]
            if win_open:
                for s in range(2):
                    if ch_state[s] != 0 and not ch_canreq[s]:
                        best = ob if s == 0 else oa
                        if best != ch_px[s]:
                            j = et % NB
                            if et - eh >= NB:
                                cnt[5] += 1
                            else:
                                e_t[j] = X + L; e_k[j] = 2; e_s[j] = s; e_g[j] = ch_gen[s]; et += 1
                                ch_canreq[s] = True
            io += 1
        elif tw == X:
            w = wev_w[iw]
            if wev_kind[iw] == 0:     # window start
                win_cur = w; win_open = True
                rem[0] = Q; rem[1] = Q; pend_ioc[0] = 0.0; pend_ioc[1] = 0.0
                m0[w] = (ob + oa) / 2; w_t0[w] = X
            else:                     # end of decision period -> cancel + clean up at X + L
                win_open = False
                if et - eh >= NB:
                    cnt[5] += 1
                else:
                    j = et % NB
                    e_t[j] = X + L; e_k[j] = 4; e_s[j] = 0; e_g[j] = w; et += 1
            iw += 1
        else:
            # ---- candidate decision
            if win_open:
                s = c_side[ic]
                if c_kind[ic] == 0:
                    if ch_state[s] == 0 and X >= busy[s] and rem[s] > tiny:
                        p = ob if s == 0 else oa
                        if p > 0 and et - eh < NB:
                            gen += 1
                            ch_gen[s] = gen; ch_state[s] = 1; ch_px[s] = p
                            ch_rem[s] = min(c_size[ic], rem[s]); ch_q[s] = INF; ch_canreq[s] = False
                            j = et % NB
                            e_t[j] = X + L; e_k[j] = 1; e_s[j] = s; e_g[j] = gen; et += 1
                            cnt[0] += 1
                        else:
                            cnt[1] += 1
                    else:
                        cnt[1] += 1
                else:
                    sz = min(c_size[ic], rem[s] - pend_ioc[s])
                    if sz > tiny and et - eh < NB:
                        j = et % NB
                        e_t[j] = X + L; e_k[j] = 3; e_s[j] = s; e_sz[j] = sz; et += 1
                        pend_ioc[s] += sz; cnt[4] += 1
            ic += 1
    return (sq, spx, mkq, tkq, clq, ovq, done_t, m0, cnt,
            f_t[:nf], f_s[:nf], f_px[:nf], f_q[:nf], f_mid[:nf], f_kind[:nf], f_w[:nf])


# ---------------------------------------------------------------- data prep

def seed(day, coin, tag):
    return zlib.crc32(f"{day}|{coin}|{tag}".encode())


def max_gap(ts_sorted, a, b):
    i0, i1 = np.searchsorted(ts_sorted, [a, b])
    pts = np.r_[a, ts_sorted[i0:i1], b]
    return int(np.max(np.diff(pts)))


def detect_adds(ot, obid, oask, obsz, oasz):
    """Adds seen between consecutive observed best quotes. Returns (t, side, delta) sorted by t, buy before sell."""
    ok = obid < oask
    i = np.nonzero(ok[1:] & ok[:-1])[0] + 1
    b_same = (obid[i] == obid[i - 1]) & (obsz[i] > obsz[i - 1])
    b_up = obid[i] > obid[i - 1]
    a_same = (oask[i] == oask[i - 1]) & (oasz[i] > oasz[i - 1])
    a_dn = oask[i] < oask[i - 1]
    db = np.where(b_same, obsz[i] - obsz[i - 1], np.where(b_up, obsz[i], 0.0))
    da = np.where(a_same, oasz[i] - oasz[i - 1], np.where(a_dn, oasz[i], 0.0))
    t = np.r_[ot[i], ot[i]]
    side = np.r_[np.zeros(len(i), np.int8), np.ones(len(i), np.int8)]
    d = np.r_[db, da]
    keep = d > 0
    t, side, d = t[keep], side[keep], d[keep]
    o = np.lexsort((side, t))
    return t[o], side[o], d[o]


class CoinDay:
    def __init__(self, day, coin, h=None):
        self.day, self.coin = day, coin
        h = h if h is not None else dict(np.load(f"{CACHE}/hl_{coin}_{day}.npz"))
        self.h = h
        d0 = int(pd.Timestamp(day, tz="UTC").value // 1000)
        self.t0, self.t1 = d0 + 5 * 60_000_000, d0 + (24 * 60 - 5) * 60_000_000
        o_ex = np.argsort(h["b_ex"], kind="stable")
        self.bex = h["b_ex"][o_ex]
        self.mid_ex = ((h["bid"] + h["ask"]) / 2)[o_ex]
        self.mid0 = float(self.mid_ex[0])
        self.Q = Q_USD / self.mid0
        # exchange events: trades first, then the block's quotes
        n_b, n_t = len(h["b_ex"]), len(h["t_ex"])
        ts = np.r_[h["t_ex"], h["b_ex"]]; typ = np.r_[np.zeros(n_t, np.int8), np.ones(n_b, np.int8)]
        o = np.lexsort((typ, ts))
        self.ev = (ts[o], typ[o], np.r_[h["t_side"], np.zeros(n_b, np.int8)][o],
                   np.r_[h["t_px"], np.zeros(n_b)][o], np.r_[h["t_amt"], np.zeros(n_b)][o],
                   np.r_[np.zeros(n_t), h["bid"]][o], np.r_[np.zeros(n_t), h["ask"]][o],
                   np.r_[np.zeros(n_t), h["bsz"]][o], np.r_[np.zeros(n_t), h["asz"]][o])
        self.b0, self.a0 = float(h["bid"][o_ex][0]), float(h["ask"][o_ex][0])
        self.bs0, self.as0 = float(h["bsz"][o_ex][0]), float(h["asz"][o_ex][0])
        # validity (3h rules)
        inwin = self.bex[(self.bex >= self.t0) & (self.bex <= self.t1)]
        gap = float(np.max(np.diff(np.r_[self.t0, inwin, self.t1])) / 1e6) if len(inwin) else 1e9
        self.meta = dict(hl_rows=int(n_b), hl_trades=int(n_t), hl_gap_s=gap, Q=self.Q, mid0=self.mid0,
                         lag_ms_med=float(np.median(h["b_loc"] - h["b_ex"]) / 1000))
        self.meta["valid"] = bool(n_b >= 10_000 and n_t >= 1_000 and gap <= 600)

    def obs(self, clock):
        h = self.h
        tt = h["b_loc"] if clock == "loc" else h["b_ex"]
        o = np.argsort(tt, kind="stable")
        return tt[o], h["bid"][o], h["ask"][o], h["bsz"][o], h["asz"][o]

    def windows(self, clock):
        ot = self.obs(clock)[0]
        starts = self.t0 + WIN * np.arange(141, dtype=np.int64)
        valid = np.array([max_gap(self.bex, s - PRE, s + WIN) <= GAP_MAX and max_gap(ot, s - PRE, s + WIN) <= GAP_MAX
                          for s in starts])
        return starts, valid

    def candidates(self, arm, clock, rho_add=RHO_ADD, rho_print=RHO_PRINT):
        day, coin, h = self.day, self.coin, self.h
        starts, valid = self.windows(clock)
        if arm in ("shadow", "random"):
            ot, obid, oask, obsz, oasz = self.obs(clock)
            t, side, d = detect_adds(ot, obid, oask, obsz, oasz)
            u = np.random.default_rng(seed(day, coin, "add")).random(len(t))
            sel = u < rho_add
            t, side, d = t[sel], side[sel], d[sel]
            if arm == "shadow":
                return t, side, d, np.zeros(len(t), np.int8)
            rng = np.random.default_rng(seed(day, coin, "rand"))
            rt, rs, rd = [], [], []
            for k, s0 in enumerate(starts):
                if not valid[k]:
                    continue
                m = (t >= s0) & (t < s0 + DEC)
                for s in (0, 1):
                    dd = d[m & (side == s)]
                    if len(dd) == 0:
                        continue
                    rt.append(s0 + rng.integers(0, DEC, len(dd)))
                    rs.append(np.full(len(dd), s, np.int8))
                    rd.append(rng.permutation(dd))
            if not rt:
                return (np.zeros(0, np.int64), np.zeros(0, np.int8), np.zeros(0), np.zeros(0, np.int8))
            t, side, d = np.concatenate(rt).astype(np.int64), np.concatenate(rs), np.concatenate(rd)
            o = np.lexsort((side, t))
            return t[o], side[o], d[o], np.zeros(len(t), np.int8)
        if arm == "aggr":
            tt = h["t_loc"] if clock == "loc" else h["t_ex"]
            u = np.random.default_rng(seed(day, coin, "print")).random(len(tt))
            sel = (u < rho_print) & (h["t_side"] != 0)
            t = tt[sel]; side = np.where(h["t_side"][sel] > 0, 0, 1).astype(np.int8); d = h["t_amt"][sel].astype(float)
            o = np.lexsort((side, t))
            return t[o], side[o], d[o], np.ones(len(t), np.int8)
        if arm == "immediate":
            s0 = starts[valid]
            t = np.repeat(s0, 2); side = np.tile(np.array([0, 1], np.int8), len(s0))
            return t, side, np.full(len(t), 10.0 * self.Q), np.ones(len(t), np.int8)
        raise ValueError(arm)

    def run(self, arm, clock="loc", L=L_MAIN, rho_add=RHO_ADD):
        starts, valid = self.windows(clock)
        ot, obid, oask, _, _ = self.obs(clock)
        c_t, c_side, c_size, c_kind = self.candidates(arm, clock, rho_add=rho_add)
        wi = np.nonzero(valid)[0]
        wev_t = np.r_[starts[wi], starts[wi] + DEC]; wev_kind = np.r_[np.zeros(len(wi), np.int8), np.ones(len(wi), np.int8)]
        wev_w = np.r_[wi, wi].astype(np.int64)
        o = np.lexsort((wev_kind, wev_t)); wev_t, wev_kind, wev_w = wev_t[o], wev_kind[o], wev_w[o]
        r = sim(*self.ev, ot.astype(np.int64), obid.astype(float), oask.astype(float),
                c_t.astype(np.int64), c_side.astype(np.int8), c_size.astype(float), c_kind.astype(np.int8),
                wev_t.astype(np.int64), wev_kind, wev_w, len(starts), self.Q, np.int64(L),
                self.b0, self.a0, self.bs0, self.as0)
        return self.score(r, valid)

    def mid_at(self, ts):
        i = np.searchsorted(self.bex, ts, "right") - 1
        return self.mid_ex[np.clip(i, 0, len(self.mid_ex) - 1)]

    def score(self, r, valid):
        sq, spx, mkq, tkq, clq, ovq, done_t, m0, cnt, f_t, f_s, f_px, f_q, f_mid, f_kind, f_w = r
        Q = self.Q
        w = np.nonzero(valid)[0]
        assert np.allclose(sq[w], Q, rtol=1e-6), "window not completed"
        sg = np.array([1.0, -1.0])
        P = spx[w] / sq[w]
        slip = sg * (P - m0[w, None]) / m0[w, None] * 1e4               # bp per side, pre-fee
        fee = (mkq[w] * FEE_M + tkq[w] * FEE_T) / Q
        fee0 = (tkq[w] * FEE_T) / Q                                     # maker fee 0
        out = dict(n_win=int(len(w)),
                   cost=float(((slip + fee).mean(axis=1)).mean()),
                   cost_nofee=float(slip.mean()),
                   cost_maker0=float(((slip + fee0).mean(axis=1)).mean()),
                   maker_share=float(mkq[w].sum() / (2 * Q * len(w))),
                   cleanup_share=float(clq[w].sum() / (2 * Q * len(w))),
                   overflow_share=float(ovq[w].sum() / (2 * Q * len(w))),
                   complete_share=float(((clq[w] <= Q * 1e-9).all(axis=1)).mean()),
                   counts=dict(zip(["place", "skip", "cancel", "reject", "ioc", "eff_overflow"], [int(x) for x in cnt])),
                   n_maker_fills=int(len(f_t)))
        dt = done_t[w][(done_t[w] >= 0) & (clq[w] <= Q * 1e-9)]
        out["done_s_med"] = float(np.median(dt) / 1e6) if len(dt) else None
        if len(f_t):
            sgf = np.where(f_s == 0, 1.0, -1.0)
            wt = f_q / f_q.sum()
            out["edge_bp"] = float((sgf * (f_mid - f_px) / f_px * 1e4 * wt).sum())
            for H in HORIZ:
                mh = self.mid_at(f_t + H)
                out[f"mo{H // 1_000_000}s"] = float((sgf * (mh - f_px) / f_px * 1e4 * wt).sum())
            out["kind_share"] = [float(f_q[f_kind == k].sum() / f_q.sum()) for k in range(3)]
        return out


RUNS = [  # name, arm, clock, L, rho_add
    ("shadow", "shadow", "loc", L_MAIN, RHO_ADD),
    ("random", "random", "loc", L_MAIN, RHO_ADD),
    ("aggr", "aggr", "loc", L_MAIN, RHO_ADD),
    ("immediate", "immediate", "loc", L_MAIN, RHO_ADD),
    ("shadow_r02", "shadow", "loc", L_MAIN, 0.02), ("random_r02", "random", "loc", L_MAIN, 0.02),
    ("shadow_r20", "shadow", "loc", L_MAIN, 0.20), ("random_r20", "random", "loc", L_MAIN, 0.20),
] + [(f"{a}_L{L // 1000}", a, "loc", L, RHO_ADD) for L in (100_000, 400_000)
     for a in ("shadow", "random", "aggr", "immediate")] + \
    [(f"{a}_node", a, "ex", L_MAIN, RHO_ADD) for a in ("shadow", "random", "aggr", "immediate")]


def run_coin_day(day, coin):
    cd = CoinDay(day, coin)
    out = dict(meta=cd.meta, arms={})
    if not cd.meta["valid"]:
        return out
    for name, arm, clock, L, rho in RUNS:
        out["arms"][name] = cd.run(arm, clock, L, rho)
    return out


# ---------------------------------------------------------------- summary

def tstat(x):
    x = np.asarray(x, float)
    return float(x.mean() / x.std(ddof=1) * np.sqrt(len(x))) if len(x) > 1 and x.std(ddof=1) > 0 else float("nan")


def summary():
    res = json.load(open(RES))
    keys = [f"{d}|{c}" for d in DAYS for c in COINS]
    ok = [k for k in keys if k in res and res[k]["meta"].get("valid") and "shadow" in res[k]["arms"]]
    out = dict(n_valid=len(ok), n_total=len(keys))

    def col(arm, f="cost"):
        return np.array([res[k]["arms"][arm][f] for k in ok], float)

    if len(ok) < 40:
        out["verdict"] = "판정 불가 (유효 종목·일 < 40)"
        json.dump(out, open(SUM, "w"), indent=1, ensure_ascii=False)
        return out
    D = col("shadow") - col("aggr"); E = col("shadow") - col("random")
    h1 = bool(D.mean() <= -1.0 and tstat(D) <= -2.5)
    h2 = bool(E.mean() < 0 and tstat(E) <= -2.0)
    out["H1"] = dict(mean_D=float(D.mean()), t=tstat(D), verdict="통과" if h1 else "미통과")
    out["H2"] = dict(mean_E=float(E.mean()), t=tstat(E), verdict="통과" if h2 else "미통과")
    # report-only
    days = sorted({k.split("|")[0] for k in ok})
    full = [d for d in days if all(f"{d}|{c}" in ok for c in COINS)]

    def by_date(vals):
        m = dict(zip(ok, vals))
        return np.array([np.mean([m[f"{d}|{c}"] for c in COINS]) for d in full])

    out["date_level"] = dict(n=len(full), D_t=tstat(by_date(D)), E_t=tstat(by_date(E)),
                             D_halves=[float(x.mean()) for x in np.array_split(by_date(D), 2)],
                             E_halves=[float(x.mean()) for x in np.array_split(by_date(E), 2)])
    out["per_coin"] = {c: dict(D=float(np.mean([D[i] for i, k in enumerate(ok) if k.endswith(c)])),
                               E=float(np.mean([E[i] for i, k in enumerate(ok) if k.endswith(c)])))
                       for c in COINS}
    fields = ["cost", "cost_nofee", "cost_maker0", "maker_share", "cleanup_share", "complete_share", "overflow_share",
              "edge_bp", "mo1s", "mo5s", "mo30s"]
    arms = sorted({a for k in ok for a in res[k]["arms"]})
    tab = {}
    for a in arms:
        row = {}
        for f in fields:
            v = [res[k]["arms"][a].get(f) for k in ok]
            v = [x for x in v if x is not None]
            row[f] = float(np.mean(v)) if v else None
        ds = [res[k]["arms"][a].get("done_s_med") for k in ok]
        ds = [x for x in ds if x is not None]
        row["done_s_med"] = float(np.median(ds)) if ds else None
        row["counts"] = {c: int(sum(res[k]["arms"][a]["counts"][c] for k in ok)) for c in res[ok[0]]["arms"][a]["counts"]}
        tab[a] = row
    out["arms"] = tab
    for a, b in [("shadow_r02", "aggr"), ("shadow_r20", "aggr"), ("shadow_L100", "aggr_L100"),
                 ("shadow_L400", "aggr_L400"), ("shadow_node", "aggr_node"), ("shadow", "immediate"),
                 ("random", "aggr")]:
        x = col(a) - col(b); out.setdefault("sens_D", {})[f"{a}-{b}"] = dict(mean=float(x.mean()), t=tstat(x))
    for a, b in [("shadow_r02", "random_r02"), ("shadow_r20", "random_r20"), ("shadow_L100", "random_L100"),
                 ("shadow_L400", "random_L400"), ("shadow_node", "random_node")]:
        x = col(a) - col(b); out.setdefault("sens_E", {})[f"{a}-{b}"] = dict(mean=float(x.mean()), t=tstat(x))
    json.dump(out, open(SUM, "w"), indent=1, ensure_ascii=False)
    return out


def main():
    if "--summary" in sys.argv:
        print(json.dumps(summary(), indent=1, ensure_ascii=False))
        return
    if "--only" in sys.argv:
        i = sys.argv.index("--only")
        print(json.dumps(run_coin_day(sys.argv[i + 1], sys.argv[i + 2]), indent=1))
        return
    res = json.load(open(RES)) if os.path.exists(RES) else {}
    for day in DAYS:
        for coin in COINS:
            key = f"{day}|{coin}"
            if key in res:
                continue
            t = time.time()
            try:
                res[key] = run_coin_day(day, coin)
            except Exception as ex:
                log("실패", key, repr(ex)[:300]); res[key] = {"meta": {"valid": False}, "error": repr(ex)[:300], "arms": {}}
            json.dump(res, open(RES + ".tmp", "w")); os.replace(RES + ".tmp", RES)
            a = res[key].get("arms", {})
            if "shadow" in a:
                log(key, f"{time.time() - t:.0f}s  shadow {a['shadow']['cost']:+.2f}  random {a['random']['cost']:+.2f}  "
                         f"aggr {a['aggr']['cost']:+.2f}  imm {a['immediate']['cost']:+.2f} bp")
            else:
                log(key, "invalid", res[key].get("error", ""))


if __name__ == "__main__":
    main()
