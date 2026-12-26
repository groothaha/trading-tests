"""Rest an order at the best price whenever somebody else adds one, or do something simpler.

Task: in every 10-minute window buy and sell $10,000 of one coin. Cost is measured against the
mid price at the start of the window. Prices are negated for the sell side, so all code below buys.
This is a short rewrite of original/shadow.py, which produced the registered result.

    python strategy.py FOLDER    needs hl_{BTC,ETH,SOL}_{date}.npz (see README)
"""
import sys
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numba as nb
import numpy as np
import pandas as pd

HERE = Path(__file__).parent
S = 1_000_000                                   # one second in microseconds
WINDOW, DECIDE, LATENCY = 600 * S, 599 * S, 200_000
MAKER, TAKER = 1.5, 4.5                         # fees in bp
FOLLOW_ADDS, FOLLOW_TRADES = 0.05, 0.02         # share of other people's orders / trades we copy
USD = 10_000
ARMS = ("shadow", "random", "aggressive", "immediate")


@nb.njit(cache=True)
def rest(want, start, ev, obs, cand, book, seen):
    """One passive buy. Returns (quantity filled, money spent).

    ev:   time, is_quote, trade_hits_us, price, amount, bid, ask, bid size, ask size (exchange time)
    obs:  time, bid (what we see, later than the exchange)      cand: time, size (when we may place)
    book: bid, ask, bid size, ask size at the start              seen: best bid we have seen so far
    """
    NONE, SENT, RESTING, NEVER = 0, 1, 2, 2**62
    bid, ask, bid_size, ask_size = book
    state, price, left, queue, arrive, cancel, busy = NONE, 0.0, 0.0, 0.0, NEVER, NEVER, 0
    filled, spent, tiny, end = 0.0, 0.0, want * 1e-9, start + DECIDE + LATENCY
    i = j = k = 0
    while True:
        te = ev[0][i] if i < len(ev[0]) else NEVER
        to = obs[0][j] if j < len(obs[0]) else NEVER
        tc = cand[0][k] if k < len(cand[0]) else NEVER
        now = min(te, to, tc, end)
        if state == SENT and arrive <= now:                       # our order reaches the exchange
            if price >= ask:
                state, busy = NONE, arrive                        # would trade at once: rejected
            else:
                state = RESTING                                   # join behind everything already there
                queue = bid_size if price == bid else 0.0 if price > bid else np.inf
        if state != NONE and cancel <= now:
            state, busy = NONE, cancel
        if now == end:
            return filled, spent, ask
        fill = 0.0
        if te == now:
            if ev[1][i]:                                          # new best quotes
                bid, ask, bid_size, ask_size = ev[5][i], ev[6][i], ev[7][i], ev[8][i]
                if state == RESTING:
                    if price >= ask:
                        fill = min(left, ask_size)
                    elif price == bid:
                        queue = min(queue, bid_size)
                    elif price > bid:
                        queue = 0.0
                    if fill > 0:
                        left = 0.0                                # the rest of the order is dropped
            elif ev[2][i] and state == RESTING:                   # a seller trades
                if ev[3][i] < price:
                    fill = min(left, ev[4][i])
                elif ev[3][i] == price:
                    queue -= ev[4][i]
                    if queue < 0:
                        fill, queue = min(left, -queue), 0.0
                left -= fill
            if fill > 0:
                filled, spent = filled + fill, spent + fill * price
                if left <= tiny:
                    state, busy = NONE, now + LATENCY
            i += 1
        elif to == now:                                           # best price moved away: cancel
            seen = obs[1][j]
            if state != NONE and cancel == NEVER and seen != price:
                cancel = now + LATENCY
            j += 1
        else:
            if state == NONE and now >= busy and want - filled > tiny:
                state, price, arrive, cancel = SENT, seen, now + LATENCY, NEVER
                left = min(cand[1][k], want - filled)
            k += 1


class Day:
    def __init__(self, folder, date, coin):
        self.key, h = f"{date}|{coin}", dict(np.load(Path(folder) / f"hl_{coin}_{date}.npz"))
        n_t, n_b, by_loc, by_ex = len(h["t_ex"]), len(h["b_ex"]), *(np.argsort(h[c], kind="stable") for c in ("b_loc", "b_ex"))
        order = np.lexsort((np.r_[np.zeros(n_t), np.ones(n_b)], np.r_[h["t_ex"], h["b_ex"]]))   # trades first
        pad = lambda x, first: (np.r_[x, np.zeros(n_b)] if first else np.r_[np.zeros(n_t), x])[order]
        self.t = np.r_[h["t_ex"], h["b_ex"]][order]
        self.side, self.px, self.amt = pad(h["t_side"], 1), pad(h["t_px"], 1), pad(h["t_amt"], 1)
        self.quote = pad(np.ones(n_b), 0) == 1
        self.bid, self.ask, self.bsz, self.asz = (pad(h[c], 0) for c in ("bid", "ask", "bsz", "asz"))
        self.bt, self.best = h["b_ex"][by_ex], np.c_[h["bid"], h["ask"], h["bsz"], h["asz"]][by_ex].astype(float)
        o = np.c_[h["bid"], h["ask"], h["bsz"], h["asz"]][by_loc].astype(float)
        self.obs_t, self.obs = h["b_loc"][by_loc].astype(np.int64), o
        self.trades = h["t_loc"], h["t_side"], h["t_amt"].astype(float)
        self.want = USD / self.best[0, :2].mean()
        midnight = pd.Timestamp(date, tz="UTC").value // 1000
        self.starts = midnight + 300 * S + WINDOW * np.arange(141)
        gap = lambda t, a, b: np.diff(np.r_[a, t[(t >= a) & (t <= b)], b]).max()
        self.starts = [s for s in self.starts if max(gap(t, s - 30 * S, s + WINDOW) for t in (self.bt, self.obs_t)) <= 30 * S]

    def rng(self, tag):
        return np.random.default_rng(zlib.crc32(f"{self.key}|{tag}".encode()))

    def adds(self):
        """Orders other people added at the best price, as far as top-of-book data shows them."""
        ok = np.flatnonzero((self.obs[1:, 0] < self.obs[1:, 1]) & (self.obs[:-1, 0] < self.obs[:-1, 1])) + 1
        t, size = [], []
        for col, up in ((0, 1), (1, -1)):
            move = up * (self.obs[ok, col] - self.obs[ok - 1, col])
            now, before = self.obs[ok, col + 2], self.obs[ok - 1, col + 2]
            t.append(self.obs_t[ok]); size.append(np.where(move > 0, now, np.where(move == 0, now - before, 0)))
        t, size, side = np.concatenate(t), np.concatenate(size), np.repeat([0, 1], len(ok))
        t, size, side = (x[size > 0] for x in (t, size, side))
        t, size, side = (x[np.lexsort((side, t))] for x in (t, size, side))
        copy = self.rng("add").random(len(t)) < FOLLOW_ADDS
        return t[copy], side[copy], size[copy]

    def signals(self, arm):
        if arm == "immediate":
            return np.repeat(self.starts, 2), np.tile([0, 1], len(self.starts)), np.full(2 * len(self.starts), 10 * self.want)
        if arm == "aggressive":
            t, taker, amount = self.trades
            copy = (self.rng("print").random(len(t)) < FOLLOW_TRADES) & (taker != 0)
            t, side, size = t[copy], np.where(taker[copy] > 0, 0, 1), amount[copy]
        else:
            t, side, size = self.adds()
            if arm == "random":                                   # same sizes and number, random times
                g, parts = self.rng("rand"), []
                for s in self.starts:
                    for b in (0, 1):
                        x = size[(t >= s) & (t < s + DECIDE) & (side == b)]
                        if len(x):
                            parts.append((s + g.integers(0, DECIDE, len(x)), np.full(len(x), b), g.permutation(x)))
                t, side, size = map(np.concatenate, zip(*parts))
        o = np.lexsort((side, t))
        return t[o], side[o], size[o]

    def cross(self, start, t, size, book):
        """Buy at the ask, one delay after every signal. Whatever is missing is bought at the end."""
        size = np.diff(np.minimum(np.r_[0, np.cumsum(size)], self.want))
        when = np.r_[t + LATENCY, start + DECIDE + LATENCY]
        ask = book[np.maximum(np.searchsorted(self.bt, when, "left") - 1, 0), 1]
        return self.want, float(np.r_[size, self.want - size.sum()] @ ask), 0.0

    def cost(self, arm):
        """Average cost in bp per side, before and after fees."""
        t, side, size = self.signals(arm)
        before, after = [], []
        for s in self.starts:
            seen = self.obs[: np.searchsorted(self.obs_t, s, "right")]
            seen = seen[seen[:, 0] < seen[:, 1]][-1] if len(seen) else self.best[0]
            mid = (seen[0] + seen[1]) / 2
            a, b = np.searchsorted(self.t, [s, s + DECIDE + LATENCY])
            oa, ob = np.searchsorted(self.obs_t, [s, s + DECIDE], "right")
            o = self.obs[oa:ob]; good = o[:, 0] < o[:, 1]
            for k, sign in ((0, 1.0), (1, -1.0)):
                flip = lambda x: sign * x[..., [k, 1 - k]]          # best price on our side, then the other
                m = (t >= s) & (t < s + DECIDE) & (side == k)
                if arm in ("aggressive", "immediate"):
                    done, spent, _ = self.cross(s, t[m], size[m], flip(self.best))
                    maker = 0.0
                else:
                    first = self.best[max(np.searchsorted(self.bt, s, "left") - 1, 0)]
                    q = (self.bid, self.ask, self.bsz, self.asz)
                    ev = (self.t[a:b], self.quote[a:b], self.side[a:b] == -sign, sign * self.px[a:b], self.amt[a:b],
                          sign * q[k][a:b], sign * q[1 - k][a:b], q[2 + k][a:b], q[3 - k][a:b])
                    maker, spent, last = rest(self.want, s, ev, (self.obs_t[oa:ob][good], sign * o[good, k]), (t[m], size[m].astype(float)),
                                              (sign * first[k], sign * first[1 - k], first[2 + k], first[3 - k]), sign * seen[k])
                    spent += (self.want - maker) * last
                slip = (spent / self.want - sign * mid) / mid * 1e4
                share = maker / self.want
                before.append(slip); after.append(slip + share * MAKER + (1 - share) * TAKER)
        return np.mean(before), np.mean(after)


def one(job):
    d = Day(*job)
    return dict(date=job[1], coin=job[2], **{f"{a}_{c}": v for a in ARMS for c, v in zip(("before_fees", "total"), d.cost(a))})


def t_stat(x):
    return float(x.mean() / x.std() * len(x) ** 0.5)


if __name__ == "__main__":
    files = sorted(Path(sys.argv[1]).glob("hl_*.npz"))
    with ProcessPoolExecutor(4) as pool:
        r = pd.DataFrame(pool.map(one, [(sys.argv[1], f.stem.split("_")[2], f.stem.split("_")[1]) for f in files]))
    r.sort_values(["date", "coin"]).round(6).to_csv(HERE / "results/costs.csv", index=False)
    print(r[[f"{a}_total" for a in ARMS]].mean().round(2).to_string())
    for name, other in (("H1: shadow - aggressive", "aggressive"), ("H2: shadow - random", "random")):
        d = r.shadow_total - r[f"{other}_total"]
        print(f"{name}: {d.mean():+.2f} bp, t {t_stat(d):+.2f}")
