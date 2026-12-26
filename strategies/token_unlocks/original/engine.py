"""공통 엔진: 바이낸스 USDT-M 무기한 가격·펀딩(캐시, 요청 간격 1.05초) + 비용 모델 + 판정.
PREREG.md 공통 절을 그대로 구현."""
import requests, json, os, time, math, random, hashlib
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
C = os.path.join(HERE, 'cache')
os.makedirs(C, exist_ok=True)
M = 60000; H = 3600000; D = 86400000
F = "https://fapi.binance.com/fapi/v1/"
S = requests.Session(); S.headers['User-Agent'] = 'research'
_last = [0.0]
GAP = 1.05
import fcntl
_LK = os.path.join(C, '.rate')


def _throttle():
    """프로세스 간 공유 간격: 바이낸스 요청 전체가 1.05초 이상 떨어지도록."""
    with open(_LK, 'a+') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0); s = f.read().strip()
        last = float(s) if s else 0.0
        d = time.time() - last
        if d < GAP: time.sleep(GAP - d)
        f.seek(0); f.truncate(); f.write(str(time.time())); f.flush()
        fcntl.flock(f, fcntl.LOCK_UN)


def get(url, p):
    key = os.path.join(C, hashlib.md5((url + json.dumps(p, sort_keys=True)).encode()).hexdigest() + '.json')
    if os.path.exists(key):
        return json.load(open(key))
    for i in range(6):
        _throttle()
        try:
            x = S.get(url, params=p, timeout=30)
            if x.status_code in (429, 418):
                time.sleep(60); continue
            if x.status_code == 200:
                j = x.json(); json.dump(j, open(key, 'w')); return j
            if x.status_code == 400:
                json.dump(None, open(key, 'w')); return None
            time.sleep(5)
        except Exception:
            time.sleep(5)
    return None


def kl(sym, iv, a, b):
    """[a,b) 구간 klines. 반환 list of [t,o,h,l,c,quote_vol]"""
    step = {'1m': M, '1h': H, '1d': D}[iv]
    out = []; s = a
    while s < b:
        d = get(F + 'klines', {'symbol': sym, 'interval': iv, 'startTime': s, 'endTime': b - 1, 'limit': 1000})
        if not d: break
        out += [[k[0], float(k[1]), float(k[2]), float(k[3]), float(k[4]), float(k[7])] for k in d]
        if len(d) < 1000: break
        s = d[-1][0] + step
    return out


def first_kline(sym):
    d = get(F + 'klines', {'symbol': sym, 'interval': '1m', 'startTime': 0, 'limit': 1})
    return d[0][0] if d else None


def last_kline(sym):
    d = get(F + 'klines', {'symbol': sym, 'interval': '1d', 'limit': 1, 'endTime': 1790467200000})
    return d[-1][0] + D if d else None


FW = 90 * D
_fw = {}
def funding(sym, a, b):
    """정렬된 90일 창 단위로 받아 재사용. (fundingTime, rate) for a < t <= b"""
    res = []
    w = a // FW * FW
    while w <= b:
        k = (sym, w)
        if k not in _fw:
            _fw[k] = _funding_raw(sym, w, w + FW)
        res += [z for z in _fw[k] if a < z[0] <= b]
        w += FW
    return sorted(set(res))


def _funding_raw(sym, a, b):
    out = []; s = a
    while s < b:
        d = get(F + 'fundingRate', {'symbol': sym, 'startTime': s, 'endTime': b, 'limit': 1000})
        if not d: break
        out += d
        if len(d) < 1000: break
        s = d[-1]['fundingTime'] + 1
    return [(z['fundingTime'], float(z['fundingRate'])) for z in out if a <= z['fundingTime'] < b]


def bar_open(sym, t):
    """t(ms, 분 경계) 분봉 시가와 직전 5분 평균 거래대금. 없으면 None."""
    d = kl(sym, '1m', t - 5 * M, t + M)
    m = {k[0]: k for k in d}
    if t not in m: return None, None
    pre = [m[t - i * M][5] for i in range(1, 6) if (t - i * M) in m]
    v5 = float(np.mean(pre)) if pre else 0.0
    return m[t][1], v5


def slip(Q, v5):
    if not v5 or v5 <= 0: return 5 + 10 * math.sqrt(Q / 1.0)  # 거래 없음 → 매우 큰 비용
    return 5 + 10 * math.sqrt(Q / v5)


def trade(sym, te, tx, side=-1, Qs=(1e4, 1e5, 1e6), fee=5.0):
    """side=-1 숏. 반환 dict: gross, fund, cost_Q, net_Q, v5_in, v5_out. 청산 분봉 없으면 마지막 가용 분봉(정산)으로 대체."""
    pe, v5e = bar_open(sym, te)
    if pe is None: return None
    px, v5x = bar_open(sym, tx)
    tx_used = tx
    if px is None:
        # 정산·데이터 끝: 창 안 마지막 1분봉 시가
        d = kl(sym, '1h', te, tx + H)
        if not d: return None
        lh = d[-1][0]
        d2 = kl(sym, '1m', lh, min(lh + H, tx + M))
        if not d2: return None
        px = d2[-1][1]; tx_used = d2[-1][0]
        pre = [k[5] for k in d2[-6:-1]]; v5x = float(np.mean(pre)) if pre else 0.0
    gross = side * 1e4 * math.log(px / pe)
    f = funding(sym, te, tx_used)
    fund = -side * 1e4 * sum(r for _, r in f)  # 숏(side=-1) → +rate 수취
    r = dict(sym=sym, te=te, tx=tx_used, pe=pe, px=px, gross=gross, fund=fund, n_fund=len(f), v5_in=v5e, v5_out=v5x,
             settled=int(tx_used != tx))
    for Q in Qs:
        c = 2 * fee + slip(Q, v5e) + slip(Q, v5x)
        r[f'cost_{int(Q)}'] = c
        r[f'net_{int(Q)}'] = gross + fund - c
    r['net'] = r['net_10000']
    return r


def hourly(sym, a, b):
    d = kl(sym, '1h', a, b)
    return {k[0]: k for k in d}


def control(hmap, lo, hi, hold, side=-1, n=20, seed=0, exclude=None):
    """1h 봉 맵에서 [lo,hi) 무작위 시각 n개의 같은 방향·같은 창 비용 전 수익 평균."""
    ks = [k for k in hmap if lo <= k < hi and (k + hold) in hmap]
    if exclude:
        ks = [k for k in ks if not any(a <= k <= b for a, b in exclude)]
    if len(ks) < 5: return None, 0
    rnd = random.Random(seed)
    pick = rnd.sample(ks, min(n, len(ks)))
    v = [side * 1e4 * math.log(hmap[k + hold][1] / hmap[k][1]) for k in pick]
    return float(np.mean(v)), len(v)


def mae(hmap, te, tx, pe, side=-1):
    hs = [hmap[k][2] if side == -1 else hmap[k][3] for k in hmap if te <= k < tx]
    if not hs: return None
    return 1e4 * math.log(max(hs) / pe) if side == -1 else -1e4 * math.log(min(hs) / pe)


_btc = {}
def btc_ret(a, b, side=-1):
    """BTCUSDT 무기한 같은 창(시간 단위 내림) 수익, side 방향."""
    ha = a // H * H; hb = b // H * H
    for t in (ha, hb):
        blk = t // (1000 * H) * (1000 * H)
        if blk not in _btc:
            _btc[blk] = hourly('BTCUSDT', blk, blk + 1000 * H)
    try:
        pa = _btc[ha // (1000 * H) * (1000 * H)][ha][1]; pb = _btc[hb // (1000 * H) * (1000 * H)][hb][1]
    except KeyError:
        return None
    return side * 1e4 * math.log(pb / pa)


def tstat(v):
    v = np.asarray(v, float); v = v[~np.isnan(v)]
    if len(v) < 2 or v.std(ddof=1) == 0: return float('nan')
    return v.mean() / (v.std(ddof=1) / math.sqrt(len(v)))


def judge(df, col='net', unit='ev', ctrl='ctrl', tcol='te'):
    """df: 코인 단위 행. unit 열로 공지 단위 평균 후 판정. 반환 dict."""
    g = df.groupby(unit).agg(net=(col, 'mean'), gross=('gross', 'mean'), ctrl=(ctrl, 'mean'), t=(tcol, 'min')).reset_index()
    v = g.net.values
    N = len(g)
    res = dict(N=N, n_coin=len(df), mean=np.mean(v) if N else np.nan, median=np.median(v) if N else np.nan, t=tstat(v),
               win=(v > 0).mean() if N else np.nan)
    ex = (g.gross - g.ctrl).dropna()
    res['vs_ctrl'] = ex.mean() if len(ex) else np.nan
    dtt = pd.to_datetime(g.t, unit='ms')
    hy = dtt.dt.year.astype(str) + 'H' + ((dtt.dt.month > 6) + 1).astype(str)
    hh = g.groupby(hy.values).net.agg(['count', 'mean'])
    hh = hh[hh['count'] >= 5]
    res['halves'] = f"{(hh['mean'] > 0).sum()}/{len(hh)}"
    res['halves_ok'] = len(hh) > 0 and (hh['mean'] > 0).sum() >= math.ceil(2 * len(hh) / 3)
    srt = np.sort(v)[::-1]
    res['drop3'] = srt[3:].mean() if N > 3 else np.nan
    ok = [N >= 20, res['mean'] > 0 and res['median'] > 0, res['t'] >= 2, res['vs_ctrl'] > 0, res['halves_ok'], res['drop3'] > 0]
    res['conds'] = ''.join('O' if c else 'X' for c in ok)
    res['pass'] = all(ok)
    return res, g


BLK = 1000 * H
_hb = {}
def hblocks(sym, a, b):
    """정렬된 1000시간 블록 단위로 1h 봉을 받아(캐시 공유) [a,b) 맵 반환."""
    out = {}
    s = a // BLK * BLK
    while s < b:
        k = (sym, s)
        if k not in _hb:
            _hb[k] = {x[0]: x for x in kl(sym, '1h', s, s + BLK)}
        out.update({t: v for t, v in _hb[k].items() if a <= t < b})
        s += BLK
    return out


def trade_h(sym, hmap, te, tx, side=-1, Qs=(1e4, 1e5, 1e6), fee=5.0):
    """1h 봉 시가 진입·청산(언락용). V5는 진입·청산 직전 5개 1분봉."""
    if te not in hmap or tx not in hmap: return None
    pe = hmap[te][1]; px = hmap[tx][1]
    def v5(t):  # 추가 고정: 직전 1시간봉 거래대금/60 (요청 수 절감, 결과 보기 전 변경)
        k = hmap.get(t - H)
        return k[5] / 60 if k else 0.0
    v5e, v5x = v5(te), v5(tx)
    gross = side * 1e4 * math.log(px / pe)
    f = funding(sym, te, tx)
    fund = -side * 1e4 * sum(r for _, r in f)
    r = dict(sym=sym, te=te, tx=tx, pe=pe, px=px, gross=gross, fund=fund, n_fund=len(f), v5_in=v5e, v5_out=v5x, settled=0)
    for Q in Qs:
        c = 2 * fee + slip(Q, v5e) + slip(Q, v5x)
        r[f'cost_{int(Q)}'] = c; r[f'net_{int(Q)}'] = gross + fund - c
    r['net'] = r['net_10000']
    return r


_dm = {}
def daily(sym):
    """심볼 전체 1d 봉 맵(2022-01~), 대조군 전용. 요청 1~2회."""
    if sym not in _dm:
        _dm[sym] = {x[0]: x for x in kl(sym, '1d', 1609459200000, 1790553600000)}
    return _dm[sym]
