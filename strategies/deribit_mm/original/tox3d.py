#!/opt/homebrew/bin/python3.14
"""3d-tox 사전등록 분석 — PREREG_3d_tox.md (sha256 0bff14b2…, 고친 적 없음) + 수정 PREREG_3d_tox_A1.md (sha256 f5439ea8…,
2026-12-09, 학습·시험 자료를 열기 전) 를 그대로 구현. A1 은 대조(누수) 판정만 바꾼다: ② 에만 적용, 씨앗 50개(7~56) 의
P(S_대조 > 0) 중앙값 ≥ 0.975 일 때만 누수.

질문 ① 수동 Deribit 옵션 장부(체결의 f = 5%를 체결가에, 무기한으로 델타 헤지)가 300초 마크아웃으로 플러스인가.
질문 ② 체결 직전 정보로 만든 로지스틱 독성 분류기로 호가를 빼면 무작위로 같은 양을 빼는 것보다 나은가, 장부가 플러스인가.

사용 (반드시 /opt/homebrew/bin/python3.14; python3 = 3.15 는 numpy 없음):
  python3.14 tox3d.py --dev      개발 전용: 학습 = 11-27, 시험 = 11-28. 개발일 폴더만 연다.
  python3.14 tox3d.py --final    판정: 학습 11-29~12-05, 시험 12-06~12-10. tox3d.sha256 과 이 파일의 해시가 같아야 하고
                                 PREREG·A1 해시가 맞아야 돈다.
                                 out_3d/final_report.md 가 있으면 멈춘다 (시험은 한 번만).
  옵션: --workers N (파싱 작업자, ≤ 4, 기본 4) · --obchunks N (옵션 호가 종목 묶음 수, 기본 자동; 결과는 N 과 무관)
출력: out_3d/{dev,final}_report.md, _summary.json, _trades.csv.gz, _hourly.csv, _daily.csv, _qtable.csv, _model.csv,
      _control_seeds.csv (A1 대조 50개)
캐시: cache_3d/YYYY-MM-DD.npz (녹화 폴더 하루 = 수신 UTC 날짜 하나; 파싱 결과만)
시험: test_tox3d.py (합성 자료, 녹화 자료를 열지 않음)

자료 (~/deribit_rec/recorder.py): 시간별 gzip JSONL, 수신 시각 t(ns).
  book   {"t","i","ts"(거래소 ms),"b":[[가격,수량]],"a"} — 최우선 1단계, 종목당 ≤ 1초 1번 + 가격 그대로면 30초마다
  trades {"t","c":"trades.option.BTC.100ms"|"trades.BTC-PERPETUAL.100ms"|…,"d":[체결…]}
  mark   {"t","c":"markprice.options.btc_usd","d":[{instrument_name,mark_price,iv(소수),timestamp}…]} (채널당 10초에 메시지 1개,
         메시지에는 일부 종목만 들어 있어 종목별 마크 간격은 개발일 중앙 30~40초, 95% 170~250초)
         {"t","c":"deribit_price_index.btc_usd","d":{price,timestamp}}

사전등록이 정하지 않은 세부 (가장 문자 그대로 읽은 선택; 개발일 자료를 본 뒤 정했고 11-29 이후 자료는 열지 않음)
 [자료 읽기]
  1. gzip 파일은 녹화기 재시작 때 끝이 잘린 멤버 뒤에 새 멤버가 붙는다 (11-27 03·18시 파일). 멤버 단위로 풀고,
     깨진 멤버는 풀 수 있는 마지막 바이트까지 풀고(1바이트 단위로 물러섬), 마지막 잘린 줄은 버린 뒤, 다음 gzip 머리
     (1f 8b 08)를 찾아 이어 읽는다 (개수 보고).
  2. 같은 trade_id 체결이 두 번 있으면 먼저 받은 것 하나만 쓴다. 무기한 체결은 WS 메시지(100ms 묶음) 단위로
     부호 있는 USD 합을 저장하고, 그 메시지의 시각 = 메시지 안 가장 늦은 체결 시각.
  3. 시각 단위 ms (T0 = 2026-11-27 00:00 UTC 기준). 거래소 시각은 원래 ms, 수신 시각은 ns 를 ms 로 내림. 컷오프가 정수 ms
     이므로 "수신 < c" 판정은 ns 로 한 것과 같다. 체결 시각 t = 체결 기록의 거래소 timestamp. 학습/시험 날짜 = t 의 UTC 날짜
     (녹화 폴더 = 수신 날짜와 다를 수 있음).
  4. 12-11 00~01시 녹화는 아예 읽지 않는다 ("버린다"). 그래서 12-10 23:55 이후 체결은 300초 뒤 자료가 없어 빠진다
     (개발 모드에서 11-28 23:55 이후 체결이 11-29 를 열지 않아 빠지는 것과 같은 규칙). final 모드는 11-28(개발일) 자료를
     11-29 초반 체결의 특징 되돌아보기·직전 마크용으로만 읽는다 (판정 표본 아님).
 [체결 고르기·장부]
  5. 대상 = trades.option.BTC / trades.option.ETH 채널 체결 (USDC 선형 채널 제외). 만기 = 종목 이름 날짜 08:00 UTC,
     0 < 만기 − t ≤ 21일. |K/지수 − 1| ≤ 10% 의 지수 = 체결 기록 index_price. 가격 ≥ 0.0025. 블록 키(block_trade_id) 또는
     콤보 키(combo_id, combo_trade_id) 가 있으면 제외.
  6. 지수(t) (진입 가치, 옵션 수수료 환산) = 체결 기록 index_price (= 처방의 F). T 는 365일 연 단위.
  7. 시각 기준: 진입("직전")과 평가("t+h 이전")는 거래소 시각으로, 엄격히 이전(<)인 마지막 기록. 마크는 그 종목의 마크
     기록(mark 파일)만 쓰고 체결 기록 안의 mark_price 는 쓰지 않는다 ("10초 기록"). 지수(t+h) = 같은 기초자산 지수 기록,
     무기한 중간 = 최우선 (매수+매도)/2.
  8. 헤지 체결가 = 거래소 시각 < t 인 마지막 무기한 호가의 반대편 (헤지 수량 −s·Δ·q > 0 이면 매도호가, < 0 이면 매수호가).
     헤지 수수료 = 0.00035 × |Δ·q| × 헤지 체결가 (USD). 옵션 수수료 = 0.0003 × q × 지수(t) (USD). 손익은 모두 USD.
  9. 손익 분해: 체결 이익 = s·q·(직전마크 − 체결가)·지수(t), 마크 변화 = s·q·(마크(t+h)·지수(t+h) − 직전마크·지수(t)),
     헤지 = −s·Δ·q·(무기한중간(t+h) − 헤지체결가), 수수료 = −(옵션 + 헤지). 직전마크 = σ 를 가져온 그 마크 기록.
 10. 유효 체결: (a) 직전 마크(σ > 0) 와 양쪽 무기한 호가가 있음, (b) [t, t+300초] 에 녹화 끊김이 없음. 끊김 = 두 지수
     (BTC·ETH 합친) 기록의 거래소 시각 사이가 15초 넘게 빈 구간 (개발일 정상 시 99.99% 간격 ≤ 7초, 실제 끊김은 200초 이상),
     자료 처음 전·끝 뒤도 끊김으로 본다. 유효하지 않은 체결은 ①·② 모든 계산에서 뺀다 (네 h 공통 표본). 개수는 보고.
     마크 나이에는 상한을 두지 않는다 (처방대로 "t+h 이전 마지막 마크").
 11. 마크가 대신 옵션 호가 중간 민감도: t+h 이전 마지막 옵션 호가에 양쪽이 다 있어야 하고, 없으면 그 체결은 민감도 합에서만 뺀다.
 [특징]
 12. 쓸 수 있는 기록 = 수신 시각 < c 이고 거래소 시각 < c (c = t − 100ms). 녹화 맥의 시계가 거래소보다 최대 4.3초 늦은
     구간이 개발일에 있어 (수신 − 거래소 < 0 인 지수 기록이 23%) 수신 시각만으로는 체결 뒤 기록이 들어올 수 있다.
     두 조건을 함께 걸면 수신 규칙을 그대로 지키면서 체결 뒤 정보를 막는다 (정보를 줄이는 쪽만).
     "마지막" 기록은 거래소 시각 순서에서 고르고, 그 순서로 본 수신 시각의 누적 최대가 < c 인 범위 안에서만 고른다
     (시계가 뒤로 뛴 직후 몇 초는 더 오래된 기록을 쓰게 됨 = 보수적).
 13. 창(1·5·10·30·60·120초) 은 거래소 시각 기준: L초 전 값 = 시각 c − L 에서 위 규칙으로 쓸 수 있던 마지막 기록,
     흐름 합 = 거래소 시각 ∈ [c − W, c) 이고 c 에서 쓸 수 있는 기록.
 14. 특징 2: 직전마크·마크시각 = c 에서 쓸 수 있는 그 종목 마지막 마크, 지금 무기한 = c 의 무기한 중간, 마크 시각 무기한 =
     거래소 시각 ≤ 마크 시각인 마지막 무기한 중간 (c 에서 쓸 수 있는 것), 지수 = c 의 지수, Δ = 특징용 Δ
     (F = c 의 지수, σ = 그 마크 IV; 체결 기록의 index_price 는 체결 뒤 정보라 쓰지 않음). "옵션 가격 대비" 분모 = 체결가.
 15. 특징 3: 옵션 호가 = c 에서 쓸 수 있는 그 종목 마지막 호가(1단계). 스프레드 = 매도 − 매수 (틱 0.0001 단위),
     ÷ 중간값, s·(매수수량 − 매도수량)/(합). 한쪽이 비면 셋 다 없음.
 16. 특징 4: log(K ÷ c 의 지수), |특징용 Δ|, log(만기까지 연), c 의 마크 IV, IV 60초 변화 = IV(c) − IV(c − 60초).
 17. 특징 5: "× s" 를 나열된 넷 모두에 건다 (체결 건수도 × s). 흐름은 그 기초자산 옵션 채널의 모든 체결
     (블록·콤보·필터 밖 종목 포함 = 그 채널의 테이커 흐름 전체). 순매수 = Σ(매수 +, 매도 −) 계약 수.
 18. 특징 6: 무기한 체결 amount(USD) 의 매수 − 매도, × s. 특징 7: t 의 UTC 시각으로 sin·cos(2π·시각/24h), ETH = 1, 풋 = 1.
 19. 결측(기록 없음): 학습 평균으로 채움 = 표준화 뒤 0. 표준편차 0 인 특징은 1 로 나눔. 결측 표시 특징은 넣지 않음.
     s 자체는 특징으로 넣지 않는다 (목록에 없음). 이상값 자르기 없음.
 [모델·τ·대조]
 20. 로지스틱: 최소화 Σ[log(1+e^z) − y·z] + 0.5·‖w‖² (절편 b 벌점 없음), scipy L-BFGS-B, 해석적 기울기, 시작 0,
     maxiter 10000, gtol 1e-8. 수렴 여부 보고.
 21. τ: 학습 표본 내 예측(같은 데이터로 학습한 모델) p 에 대해 τ_q = numpy.quantile(p, 1 − q) (기본 linear 보간,
     체결 개수 기준), 빼기 = p > τ (엄격). 학습 300초 손익 합(남긴 체결)이 가장 큰 q, 같으면 작은 q.
 22. 대조: 학습 체결을 시각 순으로 놓고, 1시간(UTC 시) 묶음 단위로 라벨 열을 잘라 묶음 순서를 섞은 뒤(default_rng(씨앗)
     permutation) 이어 붙여 원래 체결 순서에 다시 놓는다 (묶음 안 순서·자기상관 유지, 특징과의 짝만 깨짐). τ 선택에 쓰는
     300초 손익은 섞지 않는다 (라벨만 섞음). 표준화 통계는 진짜 모델과 같음. A1: 씨앗 7, 8, …, 56 (50개) 각각 따로 학습·τ 선택.
     보고서의 대조 가중치·τ 표·p_ctrl 열은 씨앗 7 모델 (원 사전등록의 단일 대조와 같은 것), 씨앗별 결과는 _control_seeds.csv.
 [판정]
 23. q_t 와 부트스트랩의 수량 = q = f × 체결 수량 (비율이므로 f 와 무관).
 24. 부트스트랩 묶음 = 유효 체결이 1건 이상 있는 UTC 시(시각). 2,000회 × (시 개수)개 복원 추출, 묶음 번호는
     numpy default_rng(7).integers 한 번에 생성. 진짜 모델과 대조 50개는 모두 같은 추출을 쓴다 (A1). ① 은 학습+시험 시들에
     대해 새 default_rng(7). P(X > 0) = 추출 중 X > 0 (엄격) 비율. 모델·τ 는 다시 맞추지 않는다.
 25. 데이터 부족: 시험 기간 안에서 지수 기록(BTC·ETH 합침, 거래소 시각)이 1개 이상 있는 분 수 ÷ 60 = 기록된 시간.
     < 72 이면 데이터 부족 → 최종 ①·② 모두 "데이터 부족" (숫자는 참고로 출력). 개발 모드는 72 × (시험일 수 ÷ 5) 로 비례.
 26. 판정 순서 (A1): 최종 ② = 데이터 부족 → 대조 누수 (50개 씨앗의 P(S_대조>0) 중앙값(numpy.median) ≥ 0.975 이면
     "검정 무효 (누수 의심)") → 통과 / 손실만 줄임 → 기각 / 분류기 효과 없음. 최종 ① = 데이터 부족 → 기본 장부 통과 / 기각 /
     불확실 (누수 판정과 무관). [A1 전에는 누수가 ① 도 무효로 한다고 읽었으나 A1 이 이를 대체.]
 [보고만]
 27. 확률 구간 = [0,0.1), …, [0.9,1.0] 고정 10칸. AUC = 순위(Mann–Whitney, 동점 평균 순위).
     날짜별·시간대별(UTC 0~23시)·최악 시(날짜+시) = 300초 손익. 마크 나이(t+h − 쓴 마크의 거래소 시각) 분포도 보고.
 [구현 (결과에 영향 없음)]
 28. 옵션 호가는 메모리 때문에 종목 묶음별로 나눠 읽고 조회한다 (조회가 모두 종목 안에서만 일어나므로 결과는 묶음 수와
     무관; 개발 실행에서 1·3 묶음 결과가 같음을 확인). 옵션 호가·마크는 대상 체결이 있는 종목만 남긴다. 옵션 호가 가격·수량은
     float32 로 저장 (0.0001 틱에 충분).
"""
import argparse, hashlib, json, math, os, re, resource, shutil, time, zlib
from array import array
from datetime import datetime, timedelta, timezone
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit, ndtr
from scipy.stats import rankdata

# ───────────────────────── 고정값 (사전등록) ─────────────────────────
F_SHARE = 0.05                      # 받는 몫 f
HS = (5, 30, 60, 300)               # 마크아웃 초
H_BIZ, H_LAB = 300, 30              # 사업 지표, 라벨
PERP_FEE = 0.00035                  # 무기한 테이커
OPT_FEE = 0.0003                    # 옵션 계약당 기초자산 비율
MAX_DAYS, BAND, MIN_PX = 21, 0.10, 0.0025
TICK = 1e-4
LAT = 100                           # 특징 컷오프 100ms
L2 = 0.5                            # 손실의 ‖w‖² 계수
QS = (0.05, 0.10, 0.20, 0.30, 0.50)
NBOOT, SEED = 2000, 7
P_CRIT = 0.975
GAP = 15_000                        # 녹화 끊김 판단 ms (세부 10)
PREREG_SHA = "0bff14b26a0f28e2b91e425e6a3965c4a3b8ab67333a1ace96a9b00996ec832f"
PREREG_A1_SHA = "f5439ea8a23d0084665ab14a2ec925758118bea31acff4e3ab29c666b716626f"
CTRL_SEEDS = tuple(range(7, 57))    # A1: 대조 라벨 섞기 씨앗 50개
CACHE_VER = 3

HOME = Path.home()
DATA = HOME / "deribit_rec" / "data"
ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out_3d"
CACHE = ROOT / "cache_3d"
PREREG = ROOT / "PREREG_3d_tox.md"
PREREG_A1 = ROOT / "PREREG_3d_tox_A1.md"
HASHFILE = ROOT / "tox3d.sha256"

T0 = datetime(2026, 11, 27, tzinfo=timezone.utc)
T0_MS = int(T0.timestamp() * 1000)
BIG = 1 << 32                        # 묶음 키 간격 (ms, 약 49일)
MS_S, MS_H, MS_D = 1000, 3_600_000, 86_400_000
YEAR_MS = 365 * MS_D


def _days(a, b):
    d0 = datetime.strptime(a, "%Y-%m-%d"); n = (datetime.strptime(b, "%Y-%m-%d") - d0).days
    return [(d0 + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(n + 1)]


MODES = {
    "dev": dict(train=["2026-11-27"], test=["2026-11-28"], extra=[]),
    "final": dict(train=_days("2026-11-29", "2026-12-05"), test=_days("2026-12-06", "2026-12-10"),
                  extra=["2026-11-28"]),   # 11-28 = 되돌아보기용 (개발일, 판정 표본 아님)
}
DEV_DAYS = {"2026-11-27", "2026-11-28"}


def day_ms(d):
    """'YYYY-MM-DD' → 그 날 00:00 UTC 의 T0 기준 ms."""
    return int((datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=timezone.utc) - T0).total_seconds() * 1000)


FEATS = ["perp_ret_1s", "perp_ret_5s", "perp_ret_30s", "perp_ret_120s",        # 1
         "adjmark_edge_ticks", "adjmark_edge_rel",                             # 2
         "opt_spread_ticks", "opt_spread_rel", "opt_imb",                      # 3
         "log_k_idx", "abs_delta", "log_T", "mark_iv", "mark_iv_chg60",        # 4
         "oflow_cur_10s", "oflow_cur_60s", "oflow_inst_60s", "ocount_cur_60s",  # 5
         "pflow_1s", "pflow_5s",                                               # 6
         "tod_sin", "tod_cos", "is_eth", "is_put"]                             # 7

OPT_RE = re.compile(r"^(BTC|ETH)-(\d{1,2})([A-Z]{3})(\d{2})-(\d+(?:\.\d+)?)-([CP])$")
MON = {m: i + 1 for i, m in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split())}
CURS = ("BTC", "ETH")


def parse_inst(name):
    """옵션 이름 → (통화 0/1, 만기 ms(T0 기준, 08:00 UTC), 행사가, 풋 여부). 아니면 None."""
    m = OPT_RE.match(name)
    if not m:
        return None
    cur, dd, mon, yy, k, cp = m.groups()
    exp = datetime(2000 + int(yy), MON[mon], int(dd), 8, tzinfo=timezone.utc)
    return CURS.index(cur), int(exp.timestamp() * 1000) - T0_MS, float(k), cp == "P"


# ───────────────────────── gzip 읽기 (깨진 멤버 견딤) ─────────────────────────
MAGIC = b"\x1f\x8b\x08"


def _salvage(d, c):
    """깨진 조각 c 에서 풀 수 있는 데까지 푼다 (d 는 c 직전 상태의 사본; 256바이트씩, 실패한 곳은 1바이트씩)."""
    out, i, step = [], 0, 256
    while i < len(c):
        piece = c[i:i + step]; d2 = d.copy()
        try:
            o = d2.decompress(piece)
        except zlib.error:
            if step == 1:
                break
            step = 1; continue
        out.append(o); d = d2; i += len(piece)
        if d.eof:
            break
    return b"".join(out)


def gz_lines(path, stats, chunk=1 << 16):
    raw = Path(path).read_bytes()
    n, pos, tail = len(raw), 0, b""
    while pos < n:
        if raw[pos:pos + 3] != MAGIC:
            j = raw.find(MAGIC, pos + 1)
            if j < 0:
                break
            pos = j
        d = zlib.decompressobj(31); i = pos; err = False
        while i < n:
            c = raw[i:i + chunk]
            dc = d.copy()
            try:
                out = d.decompress(c)
            except zlib.error:
                out = _salvage(dc, c)
                parts = (tail + out).split(b"\n"); tail = parts.pop()
                yield from parts
                err = True; break
            parts = (tail + out).split(b"\n"); tail = parts.pop()
            yield from parts
            if d.eof:
                i += len(c) - len(d.unused_data); break
            i += len(c)
        if err:
            stats["gz_err"] = stats.get("gz_err", 0) + 1
            if tail:
                stats["dropped_partial"] = stats.get("dropped_partial", 0) + 1
            tail = b""
            j = raw.find(MAGIC, max(i, pos + 1))
            if j < 0:
                break
            pos = j
        else:
            if not d.eof:
                break           # 끝까지 읽었는데 멤버가 닫히지 않음 (쓰는 중이거나 잘림)
            pos = i
    if tail:
        stats["dropped_partial"] = stats.get("dropped_partial", 0) + 1


# ───────────────────────── 하루 폴더 파싱 → 캐시 ─────────────────────────
def guard_day(day, mode):
    """사전등록 규율: 모드가 허락한 날짜 폴더만 연다."""
    m = MODES[mode]
    if day not in set(m["train"]) | set(m["test"]) | set(m["extra"]):
        raise RuntimeError(f"{mode} 모드에서 {day} 폴더는 열 수 없음")
    if mode == "dev" and day not in DEV_DAYS:
        raise RuntimeError(f"개발 모드는 {sorted(DEV_DAYS)} 만")


NPT = {"b": np.int8, "i": np.int32, "f": np.float32, "d": np.float64, "q": np.int64}


def parse_day(day):
    """녹화 폴더 하나(수신 UTC 날짜)를 배열로. 시각: 거래소 ts·수신 recv 모두 T0 기준 ms (int64)."""
    folder = DATA / day
    st = {"lines": 0, "bad_json": 0}
    names, code, info = [], {}, {}

    def oc(n):
        c = code.get(n)
        if c is None:
            c = code[n] = len(names); names.append(n)
        return c

    def is_opt(n):
        v = info.get(n)
        if v is None:
            v = info[n] = parse_inst(n) is not None
        return v

    def mk_(spec):
        return {k: array(tc) for k, tc in spec.items()}

    ob = mk_(dict(inst="i", ts="q", recv="q", bid="f", bq="f", ask="f", aq="f"))
    pb = mk_(dict(cur="b", ts="q", recv="q", bid="d", bq="d", ask="d", aq="d"))
    ot = mk_(dict(inst="i", ts="q", recv="q", dir="b", block="b", combo="b", price="d", amount="d", index="d"))
    pt = mk_(dict(cur="b", ts="q", recv="q", usd="d"))
    ix = mk_(dict(cur="b", ts="q", recv="q", price="d"))
    mk = mk_(dict(inst="i", ts="q", recv="q", mark="d", iv="f"))
    tids = []
    nan = float("nan")

    def side(x):
        if x:
            return float(x[0][0]), float(x[0][1])
        return nan, nan

    for kind in ("book", "trades", "mark"):
        for f in sorted(folder.glob(f"{kind}_*.jsonl.gz")):
            for line in gz_lines(f, st):
                if not line:
                    continue
                st["lines"] += 1
                try:
                    r = json.loads(line)
                except ValueError:
                    st["bad_json"] += 1; continue
                recv = r["t"] // 1_000_000 - T0_MS
                if kind == "book":
                    i = r.get("i") or ""
                    if i.endswith("-PERPETUAL"):
                        if i[:3] not in CURS:
                            continue
                        b, bq = side(r.get("b")); a, aq = side(r.get("a"))
                        pb["cur"].append(CURS.index(i[:3])); pb["ts"].append(r["ts"] - T0_MS); pb["recv"].append(recv)
                        pb["bid"].append(b); pb["bq"].append(bq); pb["ask"].append(a); pb["aq"].append(aq)
                    elif (i.endswith("-C") or i.endswith("-P")) and is_opt(i):
                        b, bq = side(r.get("b")); a, aq = side(r.get("a"))
                        ob["inst"].append(oc(i)); ob["ts"].append(r["ts"] - T0_MS); ob["recv"].append(recv)
                        ob["bid"].append(b); ob["bq"].append(bq); ob["ask"].append(a); ob["aq"].append(aq)
                elif kind == "trades":
                    c = r["c"]
                    if c in ("trades.option.BTC.100ms", "trades.option.ETH.100ms"):
                        for x in r["d"]:
                            n = x["instrument_name"]
                            if not is_opt(n):
                                continue
                            ot["inst"].append(oc(n)); ot["ts"].append(x["timestamp"] - T0_MS); ot["recv"].append(recv)
                            ot["dir"].append(1 if x["direction"] == "buy" else -1)
                            ot["block"].append(1 if "block_trade_id" in x else 0)
                            ot["combo"].append(1 if ("combo_id" in x or "combo_trade_id" in x) else 0)
                            ot["price"].append(float(x["price"])); ot["amount"].append(float(x["amount"]))
                            ot["index"].append(float(x["index_price"])); tids.append(str(x["trade_id"]))
                    elif c in ("trades.BTC-PERPETUAL.100ms", "trades.ETH-PERPETUAL.100ms"):
                        d = r["d"]
                        if not d:
                            continue
                        usd = sum(float(x["amount"]) * (1 if x["direction"] == "buy" else -1) for x in d)
                        pt["cur"].append(CURS.index(c[7:10])); pt["ts"].append(max(x["timestamp"] for x in d) - T0_MS)
                        pt["recv"].append(recv); pt["usd"].append(usd)
                else:
                    c = r["c"]
                    if c.startswith("deribit_price_index."):
                        cu = c.split(".")[1][:3].upper()
                        if cu in CURS:
                            ix["cur"].append(CURS.index(cu)); ix["ts"].append(r["d"]["timestamp"] - T0_MS)
                            ix["recv"].append(recv); ix["price"].append(float(r["d"]["price"]))
                    elif c.startswith("markprice.options."):
                        for x in r["d"]:
                            n = x["instrument_name"]
                            if not is_opt(n):
                                continue
                            mk["inst"].append(oc(n)); mk["ts"].append(x["timestamp"] - T0_MS); mk["recv"].append(recv)
                            mk["mark"].append(float(x["mark_price"])); mk["iv"].append(float(x["iv"]))
    out = {"names": np.array(names, dtype="U40"), "tid": np.array(tids, dtype="U32")}
    for pre, dct in (("ob", ob), ("pb", pb), ("ot", ot), ("pt", pt), ("ix", ix), ("mk", mk)):
        for k in list(dct):
            v = dct.pop(k); dt = NPT[v.typecode]
            out[f"{pre}_{k}"] = np.frombuffer(v, dtype=dt).copy() if len(v) else np.zeros(0, dt)
            del v
    st["rows"] = {k: int(len(v)) for k, v in out.items() if k.endswith("_ts")}
    out["stats"] = np.array(json.dumps(st))
    return out


def cache_day(args):
    """작업자: 하루 파싱 + 캐시 저장. (날짜, 초, 최대 RSS MB, 캐시 MB) 반환."""
    day, mode = args
    guard_day(day, mode)
    t = time.time()
    out = parse_day(day)
    out["ver"] = np.array(CACHE_VER)
    tmp = CACHE / f".{day}.tmp.npz"
    np.savez_compressed(tmp, **out)
    os.replace(tmp, CACHE / f"{day}.npz")
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20   # macOS: bytes
    return day, time.time() - t, rss, (CACHE / f"{day}.npz").stat().st_size / 2**20


def ensure_cache(days, mode, workers):
    CACHE.mkdir(exist_ok=True)
    need = []
    for d in days:
        guard_day(d, mode)
        p = CACHE / f"{d}.npz"
        ok = False
        if p.exists():
            with np.load(p) as z:
                ok = "ver" in z.files and int(z["ver"]) == CACHE_VER
        if not ok:
            need.append(d)
    free = shutil.disk_usage("/").free / 2**30
    if need and free < 4.0:
        raise RuntimeError(f"디스크 여유 {free:.1f}GB < 4GB — 캐시를 만들지 않음")
    log = []
    if need:
        with Pool(min(workers, len(need), 4), maxtasksperchild=1) as pool:
            for r in pool.imap_unordered(cache_day, [(d, mode) for d in need]):
                log.append(r); print(f"  파싱 {r[0]}: {r[1]:.0f}s, 최대 RSS {r[2]:.0f}MB, 캐시 {r[3]:.1f}MB", flush=True)
    return sorted(log)


# ───────────────────────── 시계열 묶음 (조회) ─────────────────────────
class Stream:
    """(묶음 g, 거래소 ts) 순 정렬. keyT = g·BIG + ts, keyR = g·BIG + (그 순서로 본) 수신 시각 누적 최대 (묶음별).
    메모리: g(int32)·keyT·keyR 와 값 열만 둔다 (ts = keyT − g·BIG)."""

    def __init__(self, g, ts, recv, keep_recv=False, **cols):
        g = np.asarray(g, np.int64); ts = np.asarray(ts, np.int64); recv = np.asarray(recv, np.int64)
        assert (ts >= 0).all() and (ts < BIG).all() and (recv >= 0).all() and (recv < BIG).all()
        o = np.lexsort((recv, ts, g))
        gs = g[o]
        self.keyT = gs * BIG + ts[o]
        self.keyR = np.maximum.accumulate(gs * BIG + recv[o]) if len(o) else gs * BIG
        self.g = gs.astype(np.int32)
        self.c = {k: np.asarray(v)[o] for k, v in cols.items()}
        self.n = len(o)
        if keep_recv:
            self.recv = recv[o]

    @property
    def ts(self):
        return self.keyT - self.g.astype(np.int64) * BIG

    def _ok(self, j, g):
        if self.n == 0:
            return np.zeros(np.shape(j), bool)
        return (j >= 0) & (self.g[np.clip(j, 0, self.n - 1)] == g)

    def last_lt(self, g, x):
        """거래소 ts < x 인 g 의 마지막 기록 위치 (없으면 −1)."""
        x = np.clip(np.asarray(x, np.int64), 0, BIG - 1)
        j = np.searchsorted(self.keyT, g * BIG + x, "left") - 1
        return np.where(self._ok(j, g), j, -1)

    def last_usable(self, g, c):
        """c 에서 쓸 수 있는 (수신 < c 이고 거래소 < c) 마지막 기록 위치 (세부 12)."""
        c = np.clip(np.asarray(c, np.int64), 0, BIG - 1)
        k = g * BIG + c
        j = np.minimum(np.searchsorted(self.keyT, k, "left"), np.searchsorted(self.keyR, k, "left")) - 1
        return np.where(self._ok(j, g), j, -1)

    def last_usable_at_or_before(self, g, c, x):
        """c 에서 쓸 수 있고 거래소 ts ≤ x 인 마지막 기록 위치."""
        j1 = self.last_usable(g, c); j2 = self.last_lt(g, np.asarray(x, np.int64) + 1)
        return np.where((j1 >= 0) & (j2 >= 0), np.minimum(j1, j2), -1)

    def window_sum(self, g, c, w, col):
        """거래소 ts ∈ [c − w, c) 이고 c 에서 쓸 수 있는 기록의 col 합 (세부 13). col = '_one' 이면 개수."""
        vals = np.ones(self.n) if col == "_one" else self.c[col]
        cs = np.concatenate([[0.0], np.cumsum(vals)])
        c = np.asarray(c, np.int64)
        lo = np.searchsorted(self.keyT, g * BIG + np.clip(c - w, 0, BIG - 1), "left")
        k = g * BIG + np.clip(c, 0, BIG - 1)
        hi = np.minimum(np.searchsorted(self.keyT, k, "left"), np.searchsorted(self.keyR, k, "left"))
        hi = np.maximum(hi, lo)
        return cs[hi] - cs[lo]

    def get(self, col, j):
        if self.n == 0:
            return np.full(np.shape(j), np.nan)
        return np.where(j >= 0, self.c[col][np.clip(j, 0, self.n - 1)], np.nan)

    def get_ts(self, j):
        if self.n == 0:
            return np.full(np.shape(j), -1, np.int64)
        jj = np.clip(j, 0, self.n - 1)
        return np.where(j >= 0, self.keyT[jj] - self.g[jj].astype(np.int64) * BIG, -1)


class Data:
    """옵션 호가를 뺀 조회용 묶음 모음 (옵션 호가는 attach_obook 으로 따로). 단위 시험도 같은 생성자를 쓴다."""

    def __init__(self, pb, ix, mk, ot, pt):
        self.perp = Stream(pb["cur"], pb["ts"], pb["recv"], bid=pb["bid"], ask=pb["ask"], mid=(pb["bid"] + pb["ask"]) / 2)
        self.index = Stream(ix["cur"], ix["ts"], ix["recv"], keep_recv=True, price=ix["price"])
        self.mark = Stream(mk["inst"], mk["ts"], mk["recv"], mark=np.asarray(mk["mark"], np.float64), iv=mk["iv"])
        sgn = np.asarray(ot["dir"], float) * ot["amount"]
        self.oflow_cur = Stream(ot["cur"], ot["ts"], ot["recv"], net=sgn)
        self.oflow_inst = Stream(ot["inst"], ot["ts"], ot["recv"], net=sgn)
        self.pflow = Stream(pt["cur"], pt["ts"], pt["recv"], usd=pt["usd"])
        # 녹화 끊김 (세부 10): BTC·ETH 지수 기록 거래소 시각 합집합
        u = np.sort(np.asarray(ix["ts"], np.int64))
        if len(u):
            gap = np.where(np.diff(u) > GAP)[0]
            self.gap_a = np.concatenate([[-(1 << 62)], u[gap], [u[-1]]])
            self.gap_b = np.concatenate([[u[0]], u[gap + 1], [1 << 62]])
        else:
            self.gap_a = np.array([-(1 << 62)]); self.gap_b = np.array([1 << 62])

    def covered(self, t0, t1):
        """[t0, t1] 이 끊김 구간과 겹치지 않으면 True."""
        k = np.searchsorted(self.gap_b, t0, "right")            # b > t0 인 첫 끊김
        kk = np.clip(k, 0, len(self.gap_a) - 1)
        return ~((k < len(self.gap_a)) & (self.gap_a[kk] < t1))


def obook_stream(ob):
    f32 = lambda a: np.asarray(a, np.float32)
    return Stream(ob["inst"], ob["ts"], ob["recv"], bid=f32(ob["bid"]), ask=f32(ob["ask"]), bq=f32(ob["bq"]), aq=f32(ob["aq"]))


def attach_obook(S, T, m):
    """옵션 호가 조회 (체결 m 에만): 특징 3 용 c 시점 호가, 민감도용 t+h 이전 중간값."""
    t, inst = T["t"][m], T["inst"][m]
    jb = S.last_usable(inst, t - LAT)
    for k in ("bid", "ask", "bq", "aq"):
        T[f"ob_{k}"][m] = S.get(k, jb)
    for h in HS:
        j = S.last_lt(inst, t + h * MS_S)
        T[f"omid_{h}"][m] = (S.get("bid", j).astype(float) + S.get("ask", j).astype(float)) / 2


# ───────────────────────── Black-76 ─────────────────────────
def b76_delta(F, K, T, sig, put):
    v = sig * np.sqrt(T)
    d1 = (np.log(F / K) + 0.5 * v * v) / v
    d = ndtr(d1)
    return np.where(put, d - 1.0, d)


def b76_price(F, K, T, sig, put):
    v = sig * np.sqrt(T)
    d1 = (np.log(F / K) + 0.5 * v * v) / v; d2 = d1 - v
    return np.where(put, K * ndtr(-d2) - F * ndtr(-d1), F * ndtr(d1) - K * ndtr(d2))


# ───────────────────────── 장부: 진입·마크아웃 ─────────────────────────
def new_obook_cols(n):
    T = {f"ob_{k}": np.full(n, np.nan) for k in ("bid", "ask", "bq", "aq")}
    T.update({f"omid_{h}": np.full(n, np.nan) for h in HS})
    return T


def book_trades(D, T):
    """T: dict 배열 (t, inst, cur, s, q, price, F, K, Tyr, put, omid_h). 진입·네 h 마크아웃·분해·민감도를 더한다."""
    t, inst, cur, s, q = T["t"], T["inst"], T["cur"], T["s"], T["q"]
    jm = D.mark.last_lt(inst, t)                                   # 직전 마크 (거래소 < t)
    sig = D.mark.get("iv", jm); mark0 = D.mark.get("mark", jm)
    jp = D.perp.last_lt(cur, t)
    bid, ask = D.perp.get("bid", jp), D.perp.get("ask", jp)
    with np.errstate(all="ignore"):
        delta = b76_delta(T["F"], T["K"], T["Tyr"], sig, T["put"])
    H = -s * delta * q                                             # 무기한 수량 (기초자산 단위)
    fill = np.where(H > 0, ask, bid)
    hfee = PERP_FEE * np.abs(H) * fill
    ofee = OPT_FEE * q * T["F"]
    ok = (jm >= 0) & np.isfinite(sig) & (sig > 0) & np.isfinite(mark0) & np.isfinite(bid) & np.isfinite(ask) \
        & np.isfinite(delta) & D.covered(t, t + max(HS) * MS_S)
    T.update(sigma=sig, mark0=mark0, mark0_ts=D.mark.get_ts(jm), delta=delta, H=H, fill=fill, hfee=hfee, ofee=ofee,
             valid=ok, edge=s * q * (mark0 - T["price"]) * T["F"], fees=-(ofee + hfee))
    for h in HS:
        x = t + h * MS_S
        j = D.mark.last_lt(inst, x); mh = D.mark.get("mark", j)
        ih = D.index.get("price", D.index.last_lt(cur, x))
        pm = D.perp.get("mid", D.perp.last_lt(cur, x))
        hed = H * (pm - fill)
        T[f"pnl_{h}"] = s * q * (mh * ih - T["price"] * T["F"]) + hed - ofee - hfee
        T[f"markchg_{h}"] = s * q * (mh * ih - mark0 * T["F"])
        T[f"hedge_{h}"] = hed
        T[f"pnlmid_{h}"] = s * q * (T[f"omid_{h}"] * ih - T["price"] * T["F"]) + hed - ofee - hfee
        T[f"markage_{h}"] = (x - D.mark.get_ts(j)) / MS_S
        T[f"newmark_{h}"] = j != jm
    return T


# ───────────────────────── 특징 ─────────────────────────
def make_features(D, T):
    """특징 1–7 (세부 12–18). 옵션 호가 값은 T['ob_*'] (attach_obook) 에서."""
    t, inst, cur, s = T["t"], T["inst"], T["cur"], T["s"].astype(float)
    c = t - LAT
    X = {}
    pm = lambda cc: D.perp.get("mid", D.perp.last_usable(cur, cc))
    m_now = pm(c)
    with np.errstate(all="ignore"):
        for L in (1, 5, 30, 120):
            X[f"perp_ret_{L}s"] = s * np.log(m_now / pm(c - L * MS_S))
        jm = D.mark.last_usable(inst, c)
        mk, iv, mts = D.mark.get("mark", jm), D.mark.get("iv", jm), D.mark.get_ts(jm)
        idx = D.index.get("price", D.index.last_usable(cur, c))
        pm_at_mark = np.where(jm >= 0, D.perp.get("mid", D.perp.last_usable_at_or_before(cur, c, mts)), np.nan)
        dlt = b76_delta(idx, T["K"], T["Tyr"], iv, T["put"])
        v = s * (mk + dlt * (m_now - pm_at_mark) / idx - T["price"])
        X["adjmark_edge_ticks"] = v / TICK
        X["adjmark_edge_rel"] = v / T["price"]
        b, a, bq, aq = T["ob_bid"], T["ob_ask"], T["ob_bq"], T["ob_aq"]
        both = np.isfinite(b) & np.isfinite(a)
        X["opt_spread_ticks"] = np.where(both, (a - b) / TICK, np.nan)
        X["opt_spread_rel"] = np.where(both, (a - b) / ((a + b) / 2), np.nan)
        X["opt_imb"] = np.where(both, s * (bq - aq) / (bq + aq), np.nan)
        X["log_k_idx"] = np.log(T["K"] / idx)
        X["abs_delta"] = np.abs(dlt)
        X["log_T"] = np.log(T["Tyr"])
        X["mark_iv"] = iv
        X["mark_iv_chg60"] = iv - D.mark.get("iv", D.mark.last_usable(inst, c - 60 * MS_S))
    X["oflow_cur_10s"] = s * D.oflow_cur.window_sum(cur, c, 10 * MS_S, "net")
    X["oflow_cur_60s"] = s * D.oflow_cur.window_sum(cur, c, 60 * MS_S, "net")
    X["oflow_inst_60s"] = s * D.oflow_inst.window_sum(inst, c, 60 * MS_S, "net")
    X["ocount_cur_60s"] = s * D.oflow_cur.window_sum(cur, c, 60 * MS_S, "_one")
    X["pflow_1s"] = s * D.pflow.window_sum(cur, c, 1 * MS_S, "usd")
    X["pflow_5s"] = s * D.pflow.window_sum(cur, c, 5 * MS_S, "usd")
    tod = ((t + T0_MS) % MS_D) / MS_D
    X["tod_sin"], X["tod_cos"] = np.sin(2 * np.pi * tod), np.cos(2 * np.pi * tod)
    X["is_eth"] = (cur == 1).astype(float); X["is_put"] = np.asarray(T["put"], float)
    M = np.column_stack([np.asarray(X[k], float) for k in FEATS])
    M[~np.isfinite(M)] = np.nan
    return M


# ───────────────────────── 모델 ─────────────────────────
def standardizer(Xtr):
    with np.errstate(all="ignore"):
        mu = np.nanmean(Xtr, 0); sd = np.nanstd(Xtr, 0)
    mu = np.where(np.isfinite(mu), mu, 0.0); sd = np.where(np.isfinite(sd) & (sd > 0), sd, 1.0)
    return mu, sd


def standardize(X, mu, sd):
    Z = (X - mu) / sd
    Z[~np.isfinite(Z)] = 0.0
    return Z


def fit_logit(Z, y, lam=L2):
    """처방 그대로: Σ 로그 손실 + lam·‖w‖² (lam = 0.5, 절편 제외)."""
    y = np.asarray(y, float)

    def f(th):
        b, w = th[0], th[1:]
        z = b + Z @ w
        r = expit(z) - y
        loss = np.sum(np.logaddexp(0.0, z) - y * z) + lam * (w @ w)
        return loss, np.concatenate([[r.sum()], Z.T @ r + 2 * lam * w])

    res = minimize(f, np.zeros(Z.shape[1] + 1), jac=True, method="L-BFGS-B",
                   options={"maxiter": 10000, "gtol": 1e-8, "ftol": 1e-15})
    return res.x, bool(res.success), str(res.message)


def predict(th, Z):
    return expit(th[0] + Z @ th[1:])


def choose_tau(p, pnl):
    """세부 21. (고른 q, τ, 표) 반환."""
    rows = []
    for q in QS:
        tau = float(np.quantile(p, 1 - q))
        keep = p <= tau
        rows.append(dict(q=q, tau=tau, kept_pnl=float(pnl[keep].sum()), removed_share_n=float((~keep).mean())))
    best = max(range(len(rows)), key=lambda i: (rows[i]["kept_pnl"], -i))
    return rows[best]["q"], rows[best]["tau"], rows


def shuffle_hour_labels(hour, y, seed=SEED):
    """세부 22. hour 는 체결 시각 순으로 정렬돼 있어야 한다."""
    hour = np.asarray(hour); y = np.asarray(y)
    assert np.all(np.diff(hour) >= 0)
    _, start = np.unique(hour, return_index=True)
    blocks = np.split(y, start[1:])
    perm = np.random.default_rng(seed).permutation(len(blocks))
    out = np.concatenate([blocks[i] for i in perm])
    assert len(out) == len(y)
    return out


def auc(score, y):
    y = np.asarray(y).astype(bool); n1, n0 = y.sum(), (~y).sum()
    if n1 == 0 or n0 == 0:
        return float("nan")
    r = rankdata(score)
    return float((r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


# ───────────────────────── 판정 계산 ─────────────────────────
def skill(pnl, keep, qty):
    A = float(pnl.sum()); K = float(pnl[keep].sum())
    qt = float(qty[~keep].sum() / qty.sum()) if qty.sum() > 0 else 0.0
    return A, K, qt, K - (1 - qt) * A


def boot_draws(n_hours, seed=SEED, n=NBOOT):
    return np.random.default_rng(seed).integers(0, n_hours, size=(n, n_hours))


def boot_eval(hour, pnl, keep, qty, idx):
    """시 묶음 부트스트랩: idx (NBOOT × 시 개수) 로 A·K·q_t·S 분포. P(·>0) 반환."""
    u, inv = np.unique(hour, return_inverse=True)
    assert idx.shape[1] == len(u)
    A_h = np.bincount(inv, pnl, len(u)); K_h = np.bincount(inv, pnl * keep, len(u))
    Q_h = np.bincount(inv, qty, len(u)); R_h = np.bincount(inv, qty * (~keep), len(u))
    A, K, Q, R = A_h[idx].sum(1), K_h[idx].sum(1), Q_h[idx].sum(1), R_h[idx].sum(1)
    with np.errstate(all="ignore"):
        qt = np.where(Q > 0, R / Q, 0.0)
    S = K - (1 - qt) * A
    return dict(PA=float((A > 0).mean()), PK=float((K > 0).mean()), PS=float((S > 0).mean()),
                A_ci=np.percentile(A, [2.5, 97.5]).tolist(), K_ci=np.percentile(K, [2.5, 97.5]).tolist(),
                S_ci=np.percentile(S, [2.5, 97.5]).tolist())


def verdicts(insufficient, leak, S, PS, K, PK, A12, PA12):
    """세부 26 (A1): 데이터 부족은 ①·② 모두, 누수는 ② 에만."""
    if insufficient:
        return "데이터 부족", "데이터 부족"
    v1 = "기본 장부 통과" if (A12 > 0 and PA12 >= P_CRIT) else ("기본 장부 기각" if A12 <= 0 else "불확실")
    if leak:
        return "검정 무효 (누수 의심)", v1
    effect = S > 0 and PS >= P_CRIT
    biz = K > 0 and PK >= P_CRIT
    v2 = "통과" if (effect and biz) else ("손실만 줄임 → 기각" if effect else "분류기 효과 없음")
    return v2, v1


def control_ensemble(Ztr, ytr, hour_tr, pnl_tr, Zte, pnl_te, q_te, h_te, idx, y_te=None, seeds=CTRL_SEEDS):
    """A1: 씨앗마다 시간 묶음 라벨 섞기 → 같은 학습·τ 선택 → 진짜 모델과 같은 부트스트랩 추출 idx 로 P(S_대조>0).
    (씨앗별 결과 표, 요약, 첫 씨앗 모델) 반환. 누수 = P(S_대조>0) 중앙값 ≥ 0.975."""
    rows, first = [], None
    for sd_ in seeds:
        th, conv, msg = fit_logit(Ztr, shuffle_hour_labels(hour_tr, ytr, seed=sd_))
        p_tr, p_te = predict(th, Ztr), predict(th, Zte)
        q, tau, qtab = choose_tau(p_tr, pnl_tr)
        keep = p_te <= tau
        A, K, qt, S = skill(pnl_te, keep, q_te)
        B = boot_eval(h_te, pnl_te, keep, q_te, idx)
        rows.append(dict(seed=sd_, q=q, tau=tau, S=S, K=K, q_t=qt, PS=B["PS"], PK=B["PK"], conv=conv,
                         auc=auc(p_te, y_te) if y_te is not None else float("nan")))
        if first is None:
            first = dict(th=th, conv=conv, msg=msg, p_tr=p_tr, p_te=p_te, q=q, tau=tau, qtab=qtab)
    P = np.array([r["PS"] for r in rows]); Sv = np.array([r["S"] for r in rows])
    summ = dict(n=len(rows), seeds=f"{seeds[0]}..{seeds[-1]}", PS_min=float(P.min()), PS_med=float(np.median(P)),
                PS_max=float(P.max()), share_ge=float((P >= P_CRIT).mean()), leak=bool(np.median(P) >= P_CRIT),
                S_min=float(Sv.min()), S_med=float(np.median(Sv)), S_max=float(Sv.max()),
                auc_mean=float(np.mean([r["auc"] for r in rows])) if y_te is not None else float("nan"),
                all_conv=bool(all(r["conv"] for r in rows)))
    return rows, summ, first


# ───────────────────────── 적재 ─────────────────────────
class Cache:
    """날짜별 npz 와 전체 종목 번호."""

    def __init__(self, days, mode):
        for d in days:
            guard_day(d, mode)
        self.days = days
        self.zs = [np.load(CACHE / f"{d}.npz") for d in days]
        self.names = sorted(set().union(*[set(z["names"].tolist()) for z in self.zs]))
        gcode = {n: i for i, n in enumerate(self.names)}
        self.remap = [np.array([gcode[n] for n in z["names"].tolist()], dtype=np.int32) for z in self.zs]
        info = [parse_inst(n) for n in self.names]
        self.i_cur = np.array([x[0] for x in info], np.int64); self.i_exp = np.array([x[1] for x in info], np.int64)
        self.i_k = np.array([x[2] for x in info]); self.i_put = np.array([x[3] for x in info], bool)
        self.stats = {d: json.loads(str(z["stats"])) for d, z in zip(days, self.zs)}

    def cat(self, pre, keys, need=None):
        """날짜별로 읽어 붙인다 (종목 번호는 전체 번호로). need 가 있으면 그 종목 행만 (하루씩 걸러 메모리 절약)."""
        parts = {k: [] for k in keys}
        for z, r in zip(self.zs, self.remap):
            sel = None
            if need is not None:
                a = z[f"{pre}_inst"]
                sel = need[r[a]] if len(a) else np.zeros(0, bool)
            for k in keys:
                a = z[f"{pre}_{k}"]
                if k == "inst" and len(a):
                    a = r[a]
                parts[k].append(a if sel is None else a[sel])
        return {k: np.concatenate(v) for k, v in parts.items()}

    def close(self):
        for z in self.zs:
            z.close()


def option_trades(C):
    ot = C.cat("ot", ["inst", "ts", "recv", "dir", "block", "combo", "price", "amount", "index"])
    ot["tid"] = np.concatenate([z["tid"] for z in C.zs])
    o = np.lexsort((ot["recv"], ot["tid"]))                       # 같은 trade_id 는 먼저 받은 것 (세부 2)
    first = np.ones(len(o), bool); first[1:] = ot["tid"][o][1:] != ot["tid"][o][:-1]
    keepi = np.sort(o[first]); ndup = len(o) - len(keepi)
    ot = {k: v[keepi] for k, v in ot.items()}
    ot["cur"] = C.i_cur[ot["inst"]]
    return ot, ndup


def select_trades(ot, C, train_days, test_days):
    """대상 체결 필터와 기간. (T dict, 단계별 수) 반환."""
    funnel = {}
    dnum = ot["ts"] // MS_D
    per = np.zeros(len(dnum), np.int64)
    per[np.isin(dnum, [day_ms(d) // MS_D for d in train_days])] = 1
    per[np.isin(dnum, [day_ms(d) // MS_D for d in test_days])] = 2
    m = per > 0; funnel["채널 체결 (기간 안, 중복 제거 뒤)"] = int(m.sum())
    m &= ot["block"] == 0; funnel["블록 제외"] = int(m.sum())
    m &= ot["combo"] == 0; funnel["콤보 제외"] = int(m.sum())
    tte = C.i_exp[ot["inst"]] - ot["ts"]
    m &= (tte > 0) & (tte <= MAX_DAYS * MS_D); funnel["만기 ≤ 21일"] = int(m.sum())
    K = C.i_k[ot["inst"]]
    with np.errstate(all="ignore"):
        m &= np.abs(K / ot["index"] - 1) <= BAND
    funnel["|K/지수−1| ≤ 10%"] = int(m.sum())
    m &= ot["price"] >= MIN_PX; funnel["가격 ≥ 0.0025"] = int(m.sum())
    idx = np.where(m)[0]
    idx = idx[np.argsort(ot["ts"][idx], kind="stable")]
    T = dict(t=ot["ts"][idx], inst=ot["inst"][idx].astype(np.int64), cur=ot["cur"][idx],
             s=-ot["dir"][idx].astype(np.int64), amount=ot["amount"][idx], q=F_SHARE * ot["amount"][idx],
             price=ot["price"][idx], F=ot["index"][idx], K=K[idx], Tyr=tte[idx] / YEAR_MS,
             put=C.i_put[ot["inst"][idx]], period=per[idx], tid=ot["tid"][idx])
    T["day"] = np.array([(T0 + timedelta(days=int(d))).strftime("%Y-%m-%d") for d in T["t"] // MS_D], dtype="U10")
    return T, funnel


def coverage_hours(ix_ts, t0, t1):
    """세부 25: [t0, t1) 안에서 지수 기록이 있는 분 수 ÷ 60."""
    x = ix_ts[(ix_ts >= t0) & (ix_ts < t1)]
    return len(np.unique(x // 60_000)) / 60.0


# ───────────────────────── 실행 ─────────────────────────
def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def run(mode, workers, obchunks=None):
    t_start = time.time()
    if sha256(PREREG) != PREREG_SHA:
        raise RuntimeError("PREREG 해시가 다름")
    if not PREREG_A1.exists() or sha256(PREREG_A1) != PREREG_A1_SHA:
        raise RuntimeError("PREREG_3d_tox_A1.md 해시가 다름 (또는 없음)")
    code_sha = sha256(__file__)
    if mode == "final":
        want = HASHFILE.read_text().split()[0] if HASHFILE.exists() else None
        if want != code_sha:
            raise RuntimeError(f"tox3d.py 해시 {code_sha[:12]} ≠ tox3d.sha256 {str(want)[:12]} — 고정된 코드만 판정에 쓴다")
        if (OUT / "final_report.md").exists():
            raise RuntimeError("out_3d/final_report.md 가 이미 있음 — 시험은 한 번만")
    cfg = MODES[mode]
    days = sorted(set(cfg["extra"]) | set(cfg["train"]) | set(cfg["test"]))
    print(f"[{mode}] 날짜 폴더: {days}", flush=True)
    plog = ensure_cache(days, mode, workers)
    t_load = time.time()
    C = Cache(days, mode)
    ot, ndup = option_trades(C)
    T, funnel = select_trades(ot, C, cfg["train"], cfg["test"])
    funnel["중복 trade_id 제거"] = ndup
    need = np.zeros(len(C.names), bool); need[T["inst"]] = True      # 대상 체결이 있는 종목만 (세부 28)
    D = Data(C.cat("pb", ["cur", "ts", "recv", "bid", "bq", "ask", "aq"]),
             C.cat("ix", ["cur", "ts", "recv", "price"]),
             C.cat("mk", ["inst", "ts", "recv", "mark", "iv"], need=need),
             ot, C.cat("pt", ["cur", "ts", "recv", "usd"]))
    del ot
    T.update(new_obook_cols(len(T["t"])))
    n_ob_rows = sum(C.stats[d]["rows"]["ob_ts"] for d in days)
    K_ch = obchunks or max(1, math.ceil(n_ob_rows / 4e6))
    for k in range(K_ch):
        nk = need & (np.arange(len(C.names)) % K_ch == k)
        S_ob = obook_stream(C.cat("ob", ["inst", "ts", "recv", "bid", "bq", "ask", "aq"], need=nk))
        attach_obook(S_ob, T, nk[T["inst"]])
        del S_ob
    C.close()
    T = book_trades(D, T)
    funnel["유효 (직전 마크·무기한 호가·[t, t+300s] 녹화)"] = int(T["valid"].sum())
    X = make_features(D, T)
    v = T["valid"]
    T = {k: (a[v] if isinstance(a, np.ndarray) and a.shape[:1] == v.shape else a) for k, a in T.items()}
    X = X[v]
    T["hour"] = T["t"] // MS_H
    T["y"] = (T[f"pnl_{H_LAB}"] < 0).astype(int)
    tr, te = T["period"] == 1, T["period"] == 2

    # ── 분류기 ──
    mu, sd = standardizer(X[tr])
    Ztr, Zte = standardize(X[tr], mu, sd), standardize(X[te], mu, sd)
    th, conv, msg = fit_logit(Ztr, T["y"][tr])
    p_tr, p_te = predict(th, Ztr), predict(th, Zte)
    q_star, tau, qtab = choose_tau(p_tr, T[f"pnl_{H_BIZ}"][tr])
    pnl_te, qty_te, hr_te = T[f"pnl_{H_BIZ}"][te], T["q"][te], T["hour"][te]
    keep_te = p_te <= tau
    A, K, qt, S = skill(pnl_te, keep_te, qty_te)
    n_hours_te = len(np.unique(hr_te))
    idx = boot_draws(n_hours_te)
    B = boot_eval(hr_te, pnl_te, keep_te, qty_te, idx)
    # 대조 (A1): 씨앗 50개, 같은 추출 idx
    t_ctrl = time.time()
    ctrl_rows, ctrl_sum, c7 = control_ensemble(Ztr, T["y"][tr], T["hour"][tr], T[f"pnl_{H_BIZ}"][tr], Zte,
                                               pnl_te, qty_te, hr_te, idx, y_te=T["y"][te])
    t_ctrl = time.time() - t_ctrl
    th_c, conv_c, msg_c = c7["th"], c7["conv"], c7["msg"]
    pc_tr, pc_te, qc_star, tau_c, qtab_c = c7["p_tr"], c7["p_te"], c7["q"], c7["tau"], c7["qtab"]
    c7row = ctrl_rows[0]
    allm = tr | te
    pnl12 = T[f"pnl_{H_BIZ}"][allm]; hr12 = T["hour"][allm]
    A12 = float(pnl12.sum())
    B12 = boot_eval(hr12, pnl12, np.ones(allm.sum(), bool), T["q"][allm], boot_draws(len(np.unique(hr12))))

    # ── 데이터 부족 (세부 25) ──
    t0 = day_ms(cfg["test"][0]); t1 = t0 + len(cfg["test"]) * MS_D
    ixts = D.index.ts
    cov_te = coverage_hours(ixts, t0, t1)
    tr0 = day_ms(cfg["train"][0])
    cov_tr = coverage_hours(ixts, tr0, tr0 + len(cfg["train"]) * MS_D)
    need_h = 72.0 * len(cfg["test"]) / 5
    insufficient = cov_te < need_h
    v2, v1 = verdicts(insufficient, ctrl_sum["leak"], S, B["PS"], K, B["PK"], A12, B12["PA"])
    v2_raw, v1_raw = verdicts(False, False, S, B["PS"], K, B["PK"], A12, B12["PA"])   # 참고: 부족·누수 덮어쓰기 없이

    res = dict(mode=mode, code_sha=code_sha, A=A, K=K, q_t=qt, S=S, boot=B, ctrl=ctrl_sum, ctrl7=c7row, t_ctrl=t_ctrl,
               A12=A12, boot12=B12, cov_te=cov_te, cov_tr=cov_tr, need_h=need_h, insufficient=insufficient,
               v2=v2, v1=v1, v2_raw=v2_raw, v1_raw=v1_raw, q_star=q_star, tau=tau, qc_star=qc_star, tau_c=tau_c, conv=(conv, msg), conv_c=(conv_c, msg_c),
               auc_te=auc(p_te, T["y"][te]), auc_tr=auc(p_tr, T["y"][tr]), aucc_te=auc(pc_te, T["y"][te]),
               n_hours_te=n_hours_te, n_hours12=len(np.unique(hr12)), n_train=int(tr.sum()), n_test=int(te.sum()),
               obchunks=K_ch)
    T["p_main"] = np.full(len(T["t"]), np.nan); T["p_ctrl"] = np.full(len(T["t"]), np.nan)
    T["p_main"][tr], T["p_main"][te] = p_tr, p_te
    T["p_ctrl"][tr], T["p_ctrl"][te] = pc_tr, pc_te
    T["removed_main"] = T["p_main"] > tau; T["removed_ctrl"] = T["p_ctrl"] > tau_c
    t_an = time.time() - t_load
    rss_main = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20
    write_outputs(mode, res, T, X, mu, sd, th, th_c, qtab, qtab_c, funnel, C.stats, plog, C.names, D,
                  dict(total=time.time() - t_start, analysis=t_an, rss_main=rss_main))
    pd.DataFrame(ctrl_rows).to_csv(OUT / f"{mode}_control_seeds.csv", index=False)
    return res


# ───────────────────────── 출력 ─────────────────────────
def fmt(x, d=0):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "–"
    return f"{x:,.{d}f}"


def hm(ms):
    return f"{(T0 + timedelta(milliseconds=int(ms))):%m-%d %H:%M:%S}"


def write_outputs(mode, res, T, X, mu, sd, th, th_c, qtab, qtab_c, funnel, stats, plog, names, D, timing):
    OUT.mkdir(exist_ok=True)
    pre = OUT / mode
    tr, te = T["period"] == 1, T["period"] == 2
    L = []
    w = L.append
    title = "개발 실행 (11-27 학습 / 11-28 시험) — 판정 아님" if mode == "dev" else "판정 실행"
    w(f"# 3d-tox {title}\n")
    w(f"- PREREG_3d_tox.md sha256 {PREREG_SHA[:16]}… · PREREG_3d_tox_A1.md sha256 {PREREG_A1_SHA[:16]}… (둘 다 확인됨) · "
      f"tox3d.py sha256 {res['code_sha']}")
    w(f"- 실행 {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · 총 {timing['total']:.0f}s (적재+분석 {timing['analysis']:.0f}s), "
      f"주 프로세스 최대 RSS {timing['rss_main']:.0f}MB, 옵션 호가 묶음 {res['obchunks']}, 대조 50개 {res['t_ctrl']:.0f}s")
    w(f"- 시험 기간 기록된 시간 {res['cov_te']:.1f}h (기준 ≥ {res['need_h']:.1f}h) · 학습 기간 {res['cov_tr']:.1f}h")
    w(f"- 유효 체결: 학습 {res['n_train']:,} · 시험 {res['n_test']:,}\n")

    w("## 판정\n")
    B, Cs, C7, B12 = res["boot"], res["ctrl"], res["ctrl7"], res["boot12"]
    w("| 항목 | 값 | 부트스트랩 (시 묶음 2,000회, rng 7) |\n|---|---|---|")
    w(f"| A (시험 모든 체결 300초 손익 합, USD) | {fmt(res['A'])} | P(A>0) {B['PA']:.3f}, 95% [{fmt(B['A_ci'][0])}, {fmt(B['A_ci'][1])}] |")
    w(f"| K (남긴 체결) | {fmt(res['K'])} | P(K>0) {B['PK']:.3f}, 95% [{fmt(B['K_ci'][0])}, {fmt(B['K_ci'][1])}] |")
    w(f"| q_t (뺀 수량 비율) | {res['q_t']:.3f} | |")
    w(f"| S = K − (1 − q_t)·A | {fmt(res['S'])} | P(S>0) {B['PS']:.3f}, 95% [{fmt(B['S_ci'][0])}, {fmt(B['S_ci'][1])}] |")
    w(f"| 대조 50개 (A1, 씨앗 {Cs['seeds']}) P(S_대조>0) | 최소 {Cs['PS_min']:.3f} / 중앙 **{Cs['PS_med']:.3f}** / 최대 {Cs['PS_max']:.3f} | "
      f"≥ 0.975 인 씨앗 {Cs['share_ge']:.2f}; S_대조 최소 {fmt(Cs['S_min'])} / 중앙 {fmt(Cs['S_med'])} / 최대 {fmt(Cs['S_max'])} |")
    w(f"| 대조 씨앗 7 (원 사전등록의 단일 대조, 참고) | S {fmt(C7['S'])} (K {fmt(C7['K'])}, q_t {C7['q_t']:.3f}) | P(S>0) {C7['PS']:.3f} |")
    w(f"| ① A (학습+시험, {res['n_hours12']}시) | {fmt(res['A12'])} | P(A>0) {B12['PA']:.3f}, 95% [{fmt(B12['A_ci'][0])}, {fmt(B12['A_ci'][1])}] |")
    w(f"\n- 시험 시 묶음 {res['n_hours_te']}개. 데이터 부족: {'예' if res['insufficient'] else '아니오'}. "
      f"대조 누수 (A1: 50개 중앙값 ≥ 0.975, ② 에만): {'예' if Cs['leak'] else '아니오'}.")
    eff = res["S"] > 0 and B["PS"] >= P_CRIT; biz = res["K"] > 0 and B["PK"] >= P_CRIT
    w(f"- 분류기 효과 있음: {'예' if eff else '아니오'} · 사업 통과: {'예' if biz else '아니오'}")
    tag = " (개발 — 판정 아님)" if mode == "dev" else ""
    w(f"- **최종 ②{tag}: {res['v2']}**")
    w(f"- **최종 ①{tag}: {res['v1']}**")
    if (res["v2"], res["v1"]) != (res["v2_raw"], res["v1_raw"]):
        w(f"- 참고 (판정 아님 — 데이터 부족·누수 덮어쓰기를 빼고 같은 규칙만 적용): ② {res['v2_raw']}, ① {res['v1_raw']}")
    w("")

    w("## 분류기\n")
    w(f"- 고른 q = {res['q_star']:.2f}, τ = {res['tau']:.4f} · 대조 씨앗 7: q = {res['qc_star']:.2f}, τ = {res['tau_c']:.4f}")
    w(f"- L-BFGS 수렴: 진짜 {res['conv'][0]} ({res['conv'][1]}), 대조 씨앗 7 {res['conv_c'][0]}, 대조 50개 모두 {Cs['all_conv']}")
    w(f"- AUC: 시험 {res['auc_te']:.3f} (학습 표본 내 {res['auc_tr']:.3f}) · 대조 시험: 씨앗 7 {res['aucc_te']:.3f}, 50개 평균 {Cs['auc_mean']:.3f}")
    w(f"- 라벨(30초 손익 < 0) 비율: 학습 {T['y'][tr].mean():.3f}, 시험 {T['y'][te].mean():.3f}\n")
    w("τ 고르기 표 (학습, 남긴 체결 300초 손익 합 USD)\n\n| q | τ 진짜 | 남긴 손익 진짜 | τ 대조(씨앗 7) | 남긴 손익 대조(씨앗 7) |\n|---|---|---|---|---|")
    for a, b in zip(qtab, qtab_c):
        w(f"| {a['q']:.2f} | {a['tau']:.4f} | {fmt(a['kept_pnl'])} | {b['tau']:.4f} | {fmt(b['kept_pnl'])} |")
    p_te, y_te = T["p_main"][te], T["y"][te]
    w("\n확률 구간별 실제 독성 비율 (시험)\n\n| 구간 | 체결 수 | 평균 p | 실제 독성 |\n|---|---|---|---|")
    bins = np.minimum((p_te * 10).astype(int), 9)
    for b in range(10):
        m = bins == b
        if m.any():
            w(f"| [{b/10:.1f}, {(b+1)/10:.1f}) | {m.sum()} | {p_te[m].mean():.3f} | {y_te[m].mean():.3f} |")
    w("\n가중치 (표준화 특징, 진짜 / 대조 씨앗 7)\n\n| 특징 | 학습 평균 | 학습 표준편차 | 결측 비율 (학습) | w | w 대조 |\n|---|---|---|---|---|---|")
    nanr = np.isnan(X[tr]).mean(0)
    w(f"| (절편) | | | | {th[0]:+.4f} | {th_c[0]:+.4f} |")
    for i, k in enumerate(FEATS):
        w(f"| {k} | {mu[i]:.4g} | {sd[i]:.4g} | {nanr[i]:.3f} | {th[i+1]:+.4f} | {th_c[i+1]:+.4f} |")

    def block(m, label):
        w(f"\n### {label}\n")
        w("| 기초 | h | 체결 수 | 계약 수 | 우리 수량 | 손익 합 | 체결당 | 체결 이익 | 마크 변화 | 헤지 | 수수료 | 새 마크 비율 | 마크 나이 중앙(s) |")
        w("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for cname, cm in (("BTC", T["cur"] == 0), ("ETH", T["cur"] == 1), ("합", np.ones(len(T["t"]), bool))):
            mm = m & cm
            n = int(mm.sum())
            if n == 0:
                continue
            for h in HS:
                w(f"| {cname} | {h} | {n:,} | {fmt(T['amount'][mm].sum(),1)} | {fmt(T['q'][mm].sum(),2)} | {fmt(T[f'pnl_{h}'][mm].sum())} | "
                  f"{fmt(T[f'pnl_{h}'][mm].mean(),2)} | {fmt(T['edge'][mm].sum())} | {fmt(T[f'markchg_{h}'][mm].sum())} | "
                  f"{fmt(T[f'hedge_{h}'][mm].sum())} | {fmt(T['fees'][mm].sum())} | {T[f'newmark_{h}'][mm].mean():.3f} | "
                  f"{np.median(T[f'markage_{h}'][mm]):.0f} |")

    w("\n## 장부 (함께 출력, 판정 아님)\n")
    block(te, "시험")
    block(tr, "학습")
    block(tr | te, "학습 + 시험")

    w("\n## 민감도: 평가를 마크가 대신 옵션 호가 중간값으로\n")
    w("| 기간 | h | 중간값 있는 체결 / 전체 | 손익 합 (중간값) | 같은 체결, 마크 기준 | 시험 A / K / S (중간값, 같은 분류기·τ) |")
    w("|---|---|---|---|---|---|")
    for lab, m in (("시험", te), ("학습", tr), ("학습+시험", tr | te)):
        for h in HS:
            ok = m & np.isfinite(T[f"pnlmid_{h}"])
            pm, pk = T[f"pnlmid_{h}"][ok], T[f"pnl_{h}"][ok]
            extra = ""
            if lab == "시험" and ok.any():
                a, k, _, s_ = skill(pm, ~T["removed_main"][ok], T["q"][ok])
                extra = f"{fmt(a)} / {fmt(k)} / {fmt(s_)}"
            w(f"| {lab} | {h} | {ok.sum():,} / {m.sum():,} | {fmt(pm.sum())} | {fmt(pk.sum())} | {extra} |")

    df = pd.DataFrame(dict(day=T["day"], hour=T["hour"], hod=(T["hour"] % 24), period=T["period"],
                           pnl=T[f"pnl_{H_BIZ}"], kept=np.where(T["removed_main"], 0.0, T[f"pnl_{H_BIZ}"]),
                           n=1, q=T["q"]))
    daily = df.groupby(["day", "period"]).agg(n=("n", "sum"), q=("q", "sum"), pnl=("pnl", "sum"), kept_pnl=("kept", "sum")).reset_index()
    hourly = df.groupby(["hour"]).agg(day=("day", "first"), hod=("hod", "first"), period=("period", "first"),
                                      n=("n", "sum"), q=("q", "sum"), pnl=("pnl", "sum"), kept_pnl=("kept", "sum")).reset_index()
    hod = df.groupby("hod").agg(n=("n", "sum"), pnl=("pnl", "sum")).reset_index()
    w("\n## 날짜별 (300초 손익, USD)\n\n| 날짜 | 기간 | 체결 | 손익 | 남긴 체결 손익 |\n|---|---|---|---|---|")
    for r in daily.itertuples():
        w(f"| {r.day} | {'학습' if r.period == 1 else '시험'} | {r.n:,} | {fmt(r.pnl)} | {fmt(r.kept_pnl)} |")
    w("\n## 시간대별 (UTC 시, 학습+시험)\n\n| 시 | 체결 | 손익 |\n|---|---|---|")
    for r in hod.itertuples():
        w(f"| {r.hod:02d} | {r.n:,} | {fmt(r.pnl)} |")
    w("\n최악 시 (날짜+시, 300초 손익)\n")
    for r in hourly.sort_values("pnl").head(5).itertuples():
        w(f"- {r.day} {r.hod:02d}시 ({'학습' if r.period == 1 else '시험'}): {fmt(r.pnl)} USD, {r.n} 체결")

    w("\n## 자료 메모\n")
    w("체결 고르기 단계\n")
    for k, v in funnel.items():
        w(f"- {k}: {v:,}")
    w("\n녹화 파일 (gzip 깨진 멤버·잘린 줄·JSON 오류)\n")
    for d, s in stats.items():
        w(f"- {d}: 줄 {s.get('lines', 0):,}, 깨진 멤버 {s.get('gz_err', 0)}, 버린 잘린 줄 {s.get('dropped_partial', 0)}, "
          f"JSON 오류 {s.get('bad_json', 0)}, 옵션 호가 {s['rows']['ob_ts']:,}행, 마크 {s['rows']['mk_ts']:,}행")
    if plog:
        w("\n파싱 (작업자 하루 하나, 최대 4개 동시)\n")
        for r in plog:
            w(f"- {r[0]}: {r[1]:.0f}s, 최대 RSS {r[2]:.0f}MB, 캐시 {r[3]:.1f}MB")
    w(f"\n녹화 끊김 (지수 거래소 시각 > {GAP/1000:.0f}s 빔)\n")
    for a, b in zip(D.gap_a[1:-1], D.gap_b[1:-1]):
        w(f"- {hm(a)} → {hm(b)} ({(b-a)/1000:.0f}s)")
    off = (D.index.recv - D.index.ts).astype(float)
    w(f"\n수신 − 거래소 시각 (지수, ms): 1% {np.percentile(off,1):.0f}, 50% {np.percentile(off,50):.0f}, 99% {np.percentile(off,99):.0f}, "
      f"음수 비율 {(off < 0).mean():.3f} → 맥 시계 어긋남 (세부 12)\n")
    for h in HS:
        a = T[f"markage_{h}"]
        w(f"- h={h}s 평가 마크 나이 (s): 50% {np.percentile(a,50):.0f}, 90% {np.percentile(a,90):.0f}, 99% {np.percentile(a,99):.0f}; "
          f"체결 뒤 새 마크 비율 {T[f'newmark_{h}'].mean():.3f}")
    a0 = (T["t"] - T["mark0_ts"]) / MS_S
    w(f"- 진입 직전 마크(σ) 나이 (s): 50% {np.percentile(a0,50):.0f}, 90% {np.percentile(a0,90):.0f}, 99% {np.percentile(a0,99):.0f}")
    Path(f"{pre}_report.md").write_text("\n".join(L) + "\n")

    cols = ["tid", "day", "period", "hour", "cur", "s", "amount", "q", "price", "F", "K", "Tyr", "put", "sigma", "mark0",
            "delta", "H", "fill", "ofee", "hfee", "edge", "y", "p_main", "p_ctrl", "removed_main", "removed_ctrl"]
    for h in HS:
        cols += [f"pnl_{h}", f"markchg_{h}", f"hedge_{h}", f"pnlmid_{h}", f"markage_{h}", f"newmark_{h}"]
    tdf = pd.DataFrame({k: T[k] for k in cols})
    tdf.insert(1, "t_utc", [(T0 + timedelta(milliseconds=int(x))).isoformat(timespec="milliseconds") for x in T["t"]])
    tdf.insert(2, "inst", np.array(names, dtype=object)[T["inst"]])
    for i, k in enumerate(FEATS):
        tdf[f"x_{k}"] = X[:, i]
    tdf.to_csv(f"{pre}_trades.csv.gz", index=False, compression="gzip")
    hourly.to_csv(f"{pre}_hourly.csv", index=False)
    daily.to_csv(f"{pre}_daily.csv", index=False)
    pd.DataFrame([dict(model="main", **r) for r in qtab] + [dict(model="ctrl", **r) for r in qtab_c]).to_csv(f"{pre}_qtable.csv", index=False)
    pd.DataFrame(dict(feature=["(intercept)"] + FEATS, mean=[np.nan] + list(mu), sd=[np.nan] + list(sd),
                      w_main=th, w_ctrl=th_c)).to_csv(f"{pre}_model.csv", index=False)
    Path(f"{pre}_summary.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float))
    print(f"→ {pre}_report.md", flush=True)


def main():
    ap = argparse.ArgumentParser(description="3d-tox 사전등록 분석")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--dev", action="store_true"); g.add_argument("--final", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--obchunks", type=int, default=None)
    a = ap.parse_args()
    r = run("dev" if a.dev else "final", max(1, min(a.workers, 4)), a.obchunks)
    print(f"A {r['A']:,.0f}  K {r['K']:,.0f}  q_t {r['q_t']:.3f}  S {r['S']:,.0f}  P(S>0) {r['boot']['PS']:.3f}  "
          f"대조 50개 P(S>0) 최소/중앙/최대 {r['ctrl']['PS_min']:.3f}/{r['ctrl']['PS_med']:.3f}/{r['ctrl']['PS_max']:.3f} "
          f"(≥0.975 {r['ctrl']['share_ge']:.2f})  ① A {r['A12']:,.0f} P {r['boot12']['PA']:.3f}")
    print(f"② {r['v2']}  ① {r['v1']}")


if __name__ == "__main__":
    main()
