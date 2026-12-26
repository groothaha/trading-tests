#!/opt/homebrew/bin/python3.14
"""tox3d.py 단위 시험 — 합성 자료만 쓴다 (녹화 자료를 열지 않음).

실행: /opt/homebrew/bin/python3.14 test_tox3d.py
  1. Black-76 델타 = 가격의 유한 차분
  2. 마크아웃 부호: 독성 체결(가격이 우리에게 불리) < 0, 무해 체결 > 0, 식 그대로의 값, 헤지 부호·체결가 쪽
  3. 특징 시각: 컷오프(t − 100ms) 이후(수신 또는 거래소 시각 ≥ c) 기록은 특징을 바꾸지 못함 (시계 어긋남 포함),
     Stream 기본 조회는 무작위 자료에서도 수신·거래소 시각 ≥ c 인 기록을 절대 쓰지 않음
  4. 부트스트랩 rng 7 재현성
  5. 시간 섞은 라벨 대조: 심은 신호를 진짜 모델은 찾고 대조는 못 찾음
  5A. 수정 A1: 대조 50개(씨앗 7~56) 중앙값 규칙 — 신호 있고 누수 없는 합성 자료 30개 중 29개 이상에서 울리지 않음,
      누수는 ② 에만
  + gzip 깨진 멤버 읽기, 녹화 끊김 판정, τ 고르기, S 식
"""
import gzip, sys, tempfile, zlib
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tox3d as X

MS = X.MS_S
RES = []


def check(name, cond, detail=""):
    RES.append((name, bool(cond)))
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {detail}")


# ───────────── 1. Black-76 델타 ─────────────
def test_delta():
    rng = np.random.default_rng(0)
    worst = 0.0
    for _ in range(500):
        F = rng.uniform(1000, 100000); K = F * rng.uniform(0.85, 1.15); T = rng.uniform(1 / 365 / 24, 30 / 365)
        sig = rng.uniform(0.2, 1.5); put = bool(rng.integers(2))
        eps = F * 1e-5
        fd = (X.b76_price(F + eps, K, T, sig, put) - X.b76_price(F - eps, K, T, sig, put)) / (2 * eps)
        worst = max(worst, abs(float(X.b76_delta(F, K, T, sig, put)) - float(fd)))
    check("1 Black-76 델타 = 유한 차분 (500개, 콜·풋)", worst < 1e-6, f"최대 오차 {worst:.2e}")
    d_c = float(X.b76_delta(100.0, 100.0, 0.1, 0.5, False)); d_p = float(X.b76_delta(100.0, 100.0, 0.1, 0.5, True))
    check("1 풋-콜 델타 관계 Δc − Δp = 1", abs(d_c - d_p - 1) < 1e-12)


# ───────────── 합성 장부 ─────────────
T_TR = 5 * X.MS_D + 12 * X.MS_H          # 체결 시각 (T0 기준 ms)
INST = 3


def synth_data(mark_after, perp_after=60000.0, idx_after=60000.0):
    """BTC 콜 하나. 체결 전 마크 0.02 / IV 0.5, 체결 뒤 +3초에 새 마크 mark_after. 무기한 호가 59999.5/60000.5."""
    t = T_TR
    pb = dict(cur=np.array([0, 0]), ts=np.array([t - 2000, t + 4000]), recv=np.array([t - 1900, t + 4100]),
              bid=np.array([59999.5, perp_after - 0.5]), ask=np.array([60000.5, perp_after + 0.5]),
              bq=np.ones(2), aq=np.ones(2))
    # 지수: 체결 전 60000, +2초부터 idx_after. ETH 지수는 5초 간격으로 −60초~+400초 (녹화 끊김 없음 = 유효 체결)
    eth_ts = np.arange(t - 60_000, t + 400_000, 5000)
    ix = dict(cur=np.concatenate([[0, 0], np.ones(len(eth_ts), int)]), ts=np.concatenate([[t - 1000, t + 2000], eth_ts]),
              recv=np.concatenate([[t - 900, t + 2100], eth_ts + 100]),
              price=np.concatenate([[60000.0, idx_after], np.full(len(eth_ts), 2000.0)]))
    mk = dict(inst=np.array([INST, INST]), ts=np.array([t - 5000, t + 3000]), recv=np.array([t - 4900, t + 3100]),
              mark=np.array([0.02, mark_after]), iv=np.array([0.5, 0.5], np.float32))
    ot = dict(cur=np.array([0]), inst=np.array([INST]), ts=np.array([t - 30000]), recv=np.array([t - 29800]),
              dir=np.array([1]), amount=np.array([1.0]))
    pt = dict(cur=np.array([0]), ts=np.array([t - 500]), recv=np.array([t - 400]), usd=np.array([1000.0]))
    return X.Data(pb, ix, mk, ot, pt)


def synth_trade(direction=+1, price=0.021, amount=10.0):
    T = dict(t=np.array([T_TR]), inst=np.array([INST]), cur=np.array([0]), s=np.array([-direction]),
             amount=np.array([amount]), q=X.F_SHARE * np.array([amount]), price=np.array([price]),
             F=np.array([60000.0]), K=np.array([60000.0]), Tyr=np.array([7 / 365]), put=np.array([False]))
    T.update(X.new_obook_cols(1))
    return T


# ───────────── 2. 마크아웃 부호 ─────────────
def test_markout():
    # 테이커 매수 → 우리는 매도 (s = −1). 독성: 뒤 마크가 0.03 으로 오름 (우리 매도 옵션이 비싸짐)
    tox = X.book_trades(synth_data(0.03), synth_trade(+1))
    ben = X.book_trades(synth_data(0.015), synth_trade(+1))
    check("2 유효 체결 표시", bool(tox["valid"][0] and ben["valid"][0]))
    check("2 독성 체결 300초 손익 < 0", tox["pnl_300"][0] < 0, f"{tox['pnl_300'][0]:.2f}")
    check("2 무해 체결 300초 손익 > 0", ben["pnl_300"][0] > 0, f"{ben['pnl_300'][0]:.2f}")
    # 식 그대로 손으로 계산
    s, q, F = -1, 0.5, 60000.0
    d = float(X.b76_delta(F, 60000.0, 7 / 365, np.float32(0.5), False))
    H = -s * d * q; fill = 60000.5
    exp = s * q * (0.03 * 60000 - 0.021 * F) + H * (60000.0 - fill) - 0.0003 * q * F - 0.00035 * abs(H) * fill
    check("2 손익 = 처방 식 (손 계산)", abs(tox["pnl_300"][0] - exp) < 1e-9, f"{tox['pnl_300'][0]:.6f} vs {exp:.6f}")
    check("2 헤지: 콜 매도 → 무기한 매수, 매도호가에 체결", H > 0 and tox["fill"][0] == 60000.5)
    # h = 5 초: 새 마크(+3초)가 이미 보임, 무기한 새 호가(+4초)도 보임
    check("2 마크아웃 시각: +3초 마크는 h=5 부터 반영", tox["newmark_5"][0] and tox["markage_5"][0] == 2.0)
    # 테이커 매도 → 우리는 매수 (s = +1): 마크가 오르면 이익
    up = X.book_trades(synth_data(0.03), synth_trade(-1, price=0.019))
    check("2 테이커 매도 쪽(우리 매수) 가격 상승 → 이익", up["pnl_300"][0] > 0 and up["fill"][0] == 59999.5,
          f"{up['pnl_300'][0]:.2f}")
    # 헤지 부호: 우리 콜 매도(H>0, 무기한 매수) 후 무기한 상승 → 헤지 손익 > 0
    hed = X.book_trades(synth_data(0.02, perp_after=61000.0, idx_after=61000.0), synth_trade(+1))
    check("2 헤지 손익 부호 (무기한 매수 후 상승 → +)", hed["hedge_300"][0] > 0, f"{hed['hedge_300'][0]:.2f}")
    # 분해 합 = 손익
    parts = tox["edge"] + tox["markchg_300"] + tox["hedge_300"] + tox["fees"]
    check("2 분해 합 = 손익", abs(parts[0] - tox["pnl_300"][0]) < 1e-9)


# ───────────── 3. 특징 시각 ─────────────
def feat_inputs(c, poison):
    """컷오프 c 이전 기본 기록 + poison 이면 c 이후(수신 또는 거래소 ≥ c) 기록을 극단값으로 섞는다."""
    rng = np.random.default_rng(1)
    def base_times(n, span):
        ts = np.sort(c - rng.integers(200, span, n)); return ts, ts + rng.integers(10, 150, n)
    # 독 기록: (ts, recv) 쌍 — 거래소 시각이 c 이상 / 수신 시각이 c 이상 / 시계가 늦은 경우(수신 < c ≤ 거래소)
    P = [(c, c - 50), (c + 30, c - 3000), (c - 10, c), (c - 5, c + 400), (c + 100, c + 200), (c, c)]
    def add(d, extra):
        if not poison:
            return d
        out = {}
        for k, v in d.items():
            out[k] = np.concatenate([v, extra[k]])
        return out
    pts = np.array([p[0] for p in P]); prc = np.array([p[1] for p in P]); n = len(P)
    ts, rc = base_times(300, 200_000)
    pb = dict(cur=np.zeros(300, int), ts=ts, recv=rc, bid=60000 + np.cumsum(rng.normal(0, 5, 300)), bq=np.ones(300), aq=np.ones(300))
    pb["ask"] = pb["bid"] + 0.5
    pb = add(pb, dict(cur=np.zeros(n, int), ts=pts, recv=prc, bid=np.full(n, 1e6), ask=np.full(n, 1e6 + 1), bq=np.ones(n), aq=np.ones(n)))
    ts, rc = base_times(200, 200_000)
    ix = add(dict(cur=np.zeros(200, int), ts=ts, recv=rc, price=60000 + np.cumsum(rng.normal(0, 5, 200))),
             dict(cur=np.zeros(n, int), ts=pts, recv=prc, price=np.full(n, 1.0)))
    ts, rc = base_times(30, 200_000)
    mk = add(dict(inst=np.full(30, INST), ts=ts, recv=rc, mark=0.02 + rng.normal(0, 1e-3, 30), iv=np.full(30, 0.5, np.float32)),
             dict(inst=np.full(n, INST), ts=pts, recv=prc, mark=np.full(n, 9.0), iv=np.full(n, 9.0, np.float32)))
    ts, rc = base_times(80, 70_000)
    ot = add(dict(cur=np.zeros(80, int), inst=np.where(rng.random(80) < .5, INST, INST + 1), ts=ts, recv=rc,
                  dir=rng.choice([-1, 1], 80), amount=rng.uniform(1, 10, 80)),
             dict(cur=np.zeros(n, int), inst=np.full(n, INST), ts=pts, recv=prc, dir=np.ones(n, int), amount=np.full(n, 1e6)))
    ts, rc = base_times(100, 7_000)
    pt = add(dict(cur=np.zeros(100, int), ts=ts, recv=rc, usd=rng.normal(0, 1e4, 100)),
             dict(cur=np.zeros(n, int), ts=pts, recv=prc, usd=np.full(n, 1e9)))
    ts, rc = base_times(40, 200_000)
    ob = add(dict(inst=np.full(40, INST), ts=ts, recv=rc, bid=np.full(40, 0.0200), ask=np.full(40, 0.0215),
                  bq=rng.uniform(1, 50, 40), aq=rng.uniform(1, 50, 40)),
             dict(inst=np.full(n, INST), ts=pts, recv=prc, bid=np.full(n, 5.0), ask=np.full(n, 6.0), bq=np.full(n, 1e6), aq=np.ones(n)))
    return pb, ix, mk, ot, pt, ob


def features_for(c, poison, extra_legit=False):
    pb, ix, mk, ot, pt, ob = feat_inputs(c, poison)
    if extra_legit:   # c 직전(1ms 전) 정상 기록 하나 → 특징이 바뀌어야 함
        pb = {k: np.concatenate([v, [{"cur": 0, "ts": c - 1, "recv": c - 1, "bid": 70000.0, "ask": 70000.5, "bq": 1, "aq": 1}[k]]]) for k, v in pb.items()}
    D = X.Data(pb, ix, mk, ot, pt)
    T = dict(t=np.array([c + X.LAT]), inst=np.array([INST]), cur=np.array([0]), s=np.array([-1]), price=np.array([0.021]),
             K=np.array([60000.0]), Tyr=np.array([7 / 365]), put=np.array([False]))
    T.update(X.new_obook_cols(1))
    X.attach_obook(X.obook_stream(ob), T, np.ones(1, bool))
    return X.make_features(D, T)[0]


def test_feature_time():
    c = 10 * X.MS_D
    a, b = features_for(c, False), features_for(c, True)
    same = np.array_equal(a, b, equal_nan=True)
    check("3 컷오프 이후 기록(수신 또는 거래소 ≥ c, 시계 늦음 포함)은 특징 24개를 바꾸지 못함", same,
          "" if same else str([X.FEATS[i] for i in np.where(~((a == b) | (np.isnan(a) & np.isnan(b))))[0]]))
    check("3 기본 특징 대부분 값 있음 (시험이 비어 있지 않음)", np.isfinite(a).sum() >= 20, f"{np.isfinite(a).sum()}/24")
    lg = features_for(c, False, extra_legit=True)
    check("3 c − 1ms 의 정상 기록은 반영됨 (대조)", lg[0] != a[0] and lg[4] != a[4], f"perp_ret_1s {a[0]:.2e} → {lg[0]:.2e}")
    lgp = features_for(c, True, extra_legit=True)
    check("3 (보수적 규칙) 수신이 늦은 앞선 기록이 있으면 그 뒤 기록도 아직 못 씀", np.array_equal(lgp, b, equal_nan=True))
    # 무작위 자료: Stream 조회가 고른 기록은 항상 거래소 < c 이고 (그 순서의) 수신 누적 최대 < c
    rng = np.random.default_rng(3); bad = 0
    for _ in range(200):
        n = 400; g = rng.integers(0, 3, n); ts = rng.integers(0, 100_000, n)
        skew = np.where(rng.random(n) < 0.3, -rng.integers(0, 5000, n), rng.integers(0, 3000, n))
        recv = np.clip(ts + skew, 0, None)
        S = X.Stream(g, ts, recv, v=rng.normal(size=n))
        qg = rng.integers(0, 3, 50); qc = rng.integers(0, 110_000, 50)
        j = S.last_usable(qg, qc); ok = j >= 0
        ts_s = S.ts; rc_s = recv[np.lexsort((recv, ts, g))]          # 묶음 순서로 놓은 수신 시각
        for jj, gg, cc in zip(j[ok], qg[ok], qc[ok]):
            grp = np.where(S.g == gg)[0]
            upto = grp[grp <= jj]
            if not (ts_s[jj] < cc and rc_s[upto].max() < cc and S.g[jj] == gg):
                bad += 1
    check("3 무작위 시계 어긋남 자료: 고른 기록은 항상 거래소 < c, 수신 누적 최대 < c", bad == 0, f"위반 {bad}")
    # 창 합: 값이 c 이후 기록에만 있으면 합은 0
    n = 1000; g = np.zeros(n, int); ts = rng.integers(0, 100_000, n); recv = np.clip(ts + rng.integers(-4000, 3000, n), 0, None)
    cs = rng.integers(10_000, 100_000, 100); viol = 0
    for cc in cs:
        v = np.where((ts >= cc) | (recv >= cc), 1.0, 0.0)
        S = X.Stream(g, ts, recv, v=v)
        if S.window_sum(np.array([0]), np.array([cc]), 60_000, "v")[0] != 0:
            viol += 1
    check("3 흐름 창 합에 c 이후(수신 또는 거래소) 기록이 들어가지 않음", viol == 0, f"위반 {viol}/100")


# ───────────── 4. 부트스트랩 재현성 ─────────────
def test_bootstrap():
    rng = np.random.default_rng(11)
    hour = np.sort(rng.integers(0, 120, 3000)); pnl = rng.normal(-0.2, 3, 3000); keep = rng.random(3000) > 0.3
    qty = rng.uniform(0.1, 2, 3000)
    H = len(np.unique(hour))
    a = X.boot_eval(hour, pnl, keep, qty, X.boot_draws(H)); b = X.boot_eval(hour, pnl, keep, qty, X.boot_draws(H))
    c = X.boot_eval(hour, pnl, keep, qty, X.boot_draws(H, seed=8))
    same = a == b
    check("4 같은 입력·rng 7 → 같은 부트스트랩 결과", same, f"P(S>0) {a['PS']:.4f}")
    check("4 추출 = default_rng(7).integers(0, H, (2000, H))",
          np.array_equal(X.boot_draws(H), np.random.default_rng(7).integers(0, H, size=(2000, H))))
    check("4 다른 씨앗이면 다름 (rng 가 실제로 쓰임)", a["A_ci"] != c["A_ci"])
    # S 식 검증: 손 계산
    A, K, qt, S = X.skill(np.array([1.0, -2.0, 3.0]), np.array([True, False, True]), np.array([1.0, 3.0, 1.0]))
    check("4 skill: A, K, q_t(수량 가중), S = K − (1 − q_t)·A", (A, K, qt, S) == (2.0, 4.0, 0.6, 4.0 - 0.4 * 2.0))


# ───────────── 5. 시간 섞은 라벨 대조 ─────────────
def planted(seed, n_feat=24):
    """학습 168시간 + 시험 120시간, 시간당 ~40 체결. 독성(30초 손익 < 0)은 x0 에만 심음."""
    rng = np.random.default_rng(seed)
    hours = np.repeat(np.arange(288), rng.poisson(40, 288))
    n = len(hours)
    Z = rng.normal(size=(n, n_feat))
    pnl30 = -1.0 * Z[:, 0] + rng.normal(0, 1.0, n) - 0.3
    pnl300 = pnl30 + rng.normal(0, 1.0, n)
    q = rng.lognormal(0, 0.5, n)
    return hours, Z, pnl30, pnl300 * q, q


def pipeline(hours, Z, pnl30, pnl300, q, shuffle):
    tr, te = hours < 168, hours >= 168
    y = (pnl30 < 0).astype(int)
    mu, sd = X.standardizer(Z[tr]); Ztr, Zte = X.standardize(Z[tr], mu, sd), X.standardize(Z[te], mu, sd)
    ylab = X.shuffle_hour_labels(hours[tr], y[tr]) if shuffle else y[tr]
    th, conv, _ = X.fit_logit(Ztr, ylab)
    p_tr, p_te = X.predict(th, Ztr), X.predict(th, Zte)
    _, tau, _ = X.choose_tau(p_tr, pnl300[tr])
    keep = p_te <= tau
    A, K, qt, S = X.skill(pnl300[te], keep, q[te])
    B = X.boot_eval(hours[te], pnl300[te], keep, q[te], X.boot_draws(len(np.unique(hours[te]))))
    return dict(S=S, PS=B["PS"], auc=X.auc(p_te, y[te]), conv=conv)


def test_control():
    d = planted(0)
    real, ctrl = pipeline(*d, shuffle=False), pipeline(*d, shuffle=True)
    check("5 진짜 모델이 심은 신호를 찾음 (S > 0, P(S>0) ≥ 0.975)", real["S"] > 0 and real["PS"] >= 0.975 and real["conv"],
          f"AUC {real['auc']:.3f}, S {real['S']:.0f}, P {real['PS']:.3f}")
    check("5 대조 모델은 누수 표시를 내지 않음 (P(S>0) < 0.975)", ctrl["PS"] < 0.975,
          f"AUC {ctrl['auc']:.3f}, S {ctrl['S']:.0f}, P {ctrl['PS']:.3f}")
    # 대조 하나의 AUC 는 특징 공간에서 우연히 정한 방향이라 0.5 에서 벗어날 수 있다 (위: 반대 방향).
    # "못 찾음" = 체계적 신호 없음: 여러 합성 자료에서 대조 AUC 평균 ≈ 0.5. 진짜는 항상 통과. 대조 '누수' 오경보율은 보고만.
    R = [(pipeline(*planted(s), shuffle=False), pipeline(*planted(s), shuffle=True)) for s in range(1, 31)]
    ra = np.array([r["PS"] >= 0.975 and r["S"] > 0 for r, _ in R]); ca = np.array([c["auc"] for _, c in R])
    cf = np.mean([c["PS"] >= 0.975 for _, c in R])
    check("5 합성 30개: 진짜 모델 30/30 통과, 대조 AUC 평균 0.5 ± 0.02", ra.all() and abs(ca.mean() - 0.5) < 0.02,
          f"진짜 {ra.sum()}/30, 대조 AUC 평균 {ca.mean():.3f} (sd {ca.std():.3f}), 대조 P(S>0)≥0.975 비율 {cf:.2f} (보고만)")
    # 섞기 자체: 묶음 내용 보존, 순서만 바뀜
    hours = np.array([0, 0, 0, 1, 1, 2, 2, 2, 2]); y = np.array([1, 1, 0, 0, 0, 1, 0, 1, 0])
    sh = X.shuffle_hour_labels(hours, y)
    blocks = [tuple(y[hours == h]) for h in range(3)]
    ok = sh.sum() == y.sum() and any(tuple(sh[i:i + len(b)]) == b for b in blocks for i in range(len(sh) - len(b) + 1))
    check("5 시간 묶음 섞기: 라벨 개수 보존·묶음 통째로 이동", ok, f"{y.tolist()} → {sh.tolist()}")


# ───────────── 5-A1. 대조 50개 중앙값 규칙 ─────────────
def test_control_a1():
    # (가) 씨앗 7 하나만 넣으면 원래 단일 대조와 같은 결과
    hours, Z, pnl30, pnl300, q = planted(0)
    tr, te = hours < 168, hours >= 168; y = (pnl30 < 0).astype(int)
    mu, sd = X.standardizer(Z[tr]); Ztr, Zte = X.standardize(Z[tr], mu, sd), X.standardize(Z[te], mu, sd)
    idx = X.boot_draws(len(np.unique(hours[te])))
    rows, summ, _ = X.control_ensemble(Ztr, y[tr], hours[tr], pnl300[tr], Zte, pnl300[te], q[te], hours[te], idx,
                                       y_te=y[te], seeds=(7,))
    single = pipeline(hours, Z, pnl30, pnl300, q, shuffle=True)
    check("5A 앙상블의 씨앗 7 = 원래 단일 대조", abs(rows[0]["S"] - single["S"]) < 1e-9 and rows[0]["PS"] == single["PS"])
    check("5A 씨앗 목록 = 7..56 (50개)", X.CTRL_SEEDS == tuple(range(7, 57)))
    # (나) 누수는 ② 에만 (A1 (a)), 데이터 부족은 둘 다
    v = X.verdicts(False, True, 10.0, 0.99, 5.0, 0.99, -3.0, 0.0)
    v_ok = X.verdicts(False, False, 10.0, 0.99, 5.0, 0.99, -3.0, 0.0)
    v_ins = X.verdicts(True, True, 10.0, 0.99, 5.0, 0.99, 3.0, 0.99)
    check("5A 누수 → ② 만 무효, ① 은 그대로 판정", v == ("검정 무효 (누수 의심)", "기본 장부 기각") and v_ok[1] == v[1]
          and v_ins == ("데이터 부족", "데이터 부족"), f"{v} / {v_ok} / {v_ins}")
    # (다) 진짜 신호는 있고 누수는 없는 합성 자료 30개: 50개 중앙값 규칙이 29개 이상에서 울리지 않음
    fired, med, share, auc_m = [], [], [], []
    for d in range(1, 31):
        hours, Z, pnl30, pnl300, q = planted(d)
        tr, te = hours < 168, hours >= 168; y = (pnl30 < 0).astype(int)
        mu, sd = X.standardizer(Z[tr]); Ztr, Zte = X.standardize(Z[tr], mu, sd), X.standardize(Z[te], mu, sd)
        idx = X.boot_draws(len(np.unique(hours[te])))
        _, sm, _ = X.control_ensemble(Ztr, y[tr], hours[tr], pnl300[tr], Zte, pnl300[te], q[te], hours[te], idx, y_te=y[te])
        fired.append(sm["leak"]); med.append(sm["PS_med"]); share.append(sm["share_ge"]); auc_m.append(sm["auc_mean"])
    n_f = int(np.sum(fired))
    check("5A 합성 30개 (신호 있음·누수 없음): 50개 중앙값 규칙이 울리지 않음 ≥ 29/30", 30 - n_f >= 29,
          f"울림 {n_f}/30 (비율 {n_f/30:.3f}); 씨앗별 P≥0.975 비율 평균 {np.mean(share):.3f}; "
          f"중앙값 P 의 최대 {np.max(med):.3f}; 대조 AUC 평균 {np.mean(auc_m):.3f}")


# ───────────── 기타 ─────────────
def test_misc():
    # gzip: 잘린 첫 멤버(동기 flush 뒤 쓰레기) + 정상 두 번째 멤버
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "x.jsonl.gz"
        co = zlib.compressobj(6, zlib.DEFLATED, 31)
        part = co.compress(b'{"a":1}\n{"a":2}\n') + co.flush(zlib.Z_SYNC_FLUSH) + co.compress(b'{"a":3}\n{"a"')[:3]
        good = gzip.compress(b'{"a":4}\n{"a":5}\n')
        p.write_bytes(part + b"\x00\xff\x13garbage" + good)
        st = {}
        lines = [l for l in X.gz_lines(p, st) if l]
        check("+ gzip 깨진 멤버 뒤 다음 멤버를 이어 읽음", lines == [b'{"a":1}', b'{"a":2}', b'{"a":4}', b'{"a":5}'] and st.get("gz_err") == 1,
              f"{lines} {st}")
    # 끊김
    ix = dict(cur=np.zeros(6, int), ts=np.array([0, 1000, 2000, 40_000, 41_000, 42_000]) + 10_000,
              recv=np.array([0, 1000, 2000, 40_000, 41_000, 42_000]) + 10_100, price=np.ones(6))
    e = dict(cur=np.zeros(1, int), inst=np.zeros(1, int), ts=np.array([10_000]), recv=np.array([10_000]), dir=np.ones(1, int),
             amount=np.ones(1), mark=np.ones(1), iv=np.ones(1, np.float32), usd=np.ones(1), bid=np.ones(1), ask=np.ones(1),
             bq=np.ones(1), aq=np.ones(1))
    D = X.Data(e, ix, e, e, e)
    cov = D.covered(np.array([10_500, 10_500, 50_000, 5_000, 51_000]), np.array([11_500, 30_000, 51_500, 10_500, 53_000]))
    check("+ 녹화 끊김: [t, t+h] 가 15초 넘는 빈 구간·자료 밖과 겹치면 제외", cov.tolist() == [True, False, True, False, False],
          str(cov.tolist()))
    # 날짜 규율: 개발 모드는 11-29 이후를 열 수 없고, 판정 모드도 12-11 은 열지 않음
    blocked = []
    for day, mode in (("2026-11-29", "dev"), ("2026-12-06", "dev"), ("2026-12-11", "final"), ("2026-11-27", "final")):
        try:
            X.guard_day(day, mode); blocked.append(False)
        except RuntimeError:
            blocked.append(True)
    allowed = [X.guard_day(d, "dev") is None for d in ("2026-11-27", "2026-11-28")]
    check("+ 날짜 규율: dev 는 11-27·28 만, final 은 12-11 을 열지 않음", all(blocked) and all(allowed), str(blocked))
    # τ 고르기
    p = np.linspace(0, 1, 101); pnl = np.where(p > 0.85, -10.0, 0.1)
    q, tau, rows = X.choose_tau(p, pnl)
    check("+ τ 고르기: 학습 남긴 손익 최대 q, τ = (1−q) 분위수", q == 0.20 and abs(tau - np.quantile(p, 0.8)) < 1e-12,
          f"q {q}, τ {tau:.3f}")


if __name__ == "__main__":
    test_delta(); test_markout(); test_feature_time(); test_bootstrap(); test_control(); test_control_a1(); test_misc()
    n_fail = sum(not ok for _, ok in RES)
    print(f"\n{len(RES) - n_fail}/{len(RES)} 통과")
    sys.exit(1 if n_fail else 0)
