"""한국투자증권 (한국 주식). 심볼 예: 005930

tr_id는 KIS 공식 샘플(github.com/koreainvestment/open-trading-api) 기준.
KIS가 tr_id를 바꾸면 아래 _TR만 고치면 된다.
"""
import datetime as dt
import time
import requests
import config
import logging_setup
import store
from ratelimit import RateLimiter, request_with_retry

log = logging_setup.get_logger("kis")

NAME, CURRENCY = "kis", "KRW"
_TR = {  # (실전, 모의)
    "buy": ("TTTC0012U", "VTTC0012U"),
    "sell": ("TTTC0011U", "VTTC0011U"),
    "ccld": ("TTTC0081R", "VTTC0081R"),
    "balance": ("TTTC8434R", "VTTC8434R"),
}
# 종목상태구분코드: 51 관리, 52 투자위험, 53 투자경고, 58 거래정지, 59 단기과열
_BLOCKED_STATUS = {"51", "52", "53", "58", "59"}
_TOKEN_FILE = ".kis_token.json"
_lim = RateLimiter(2 if config.KIS_MOCK else 15)


def _base():
    return ("https://openapivts.koreainvestment.com:29443" if config.KIS_MOCK
            else "https://openapi.koreainvestment.com:9443")


def _tr(name):
    return _TR[name][1 if config.KIS_MOCK else 0]


def _token() -> str:
    """토큰 발급은 1분에 1번 제한이라 파일에 캐싱해서 24시간 재사용한다."""
    cached = store.load(_TOKEN_FILE, {})
    if (cached.get("key_tail") == config.KIS_APP_KEY[-6:] and cached.get("mock") == config.KIS_MOCK
            and cached.get("expires_at", 0) > time.time() + 600):
        return cached["access_token"]
    r = requests.post(f"{_base()}/oauth2/tokenP", timeout=10, json={
        "grant_type": "client_credentials", "appkey": config.KIS_APP_KEY, "appsecret": config.KIS_APP_SECRET})
    d = r.json()
    if "access_token" not in d:
        raise RuntimeError(f"KIS 토큰 발급 실패: {d}")
    store.save(_TOKEN_FILE, {"access_token": d["access_token"], "expires_at": time.time() + int(d["expires_in"]),
                             "key_tail": config.KIS_APP_KEY[-6:], "mock": config.KIS_MOCK})
    return d["access_token"]


def _headers(tr_id):
    return {"content-type": "application/json; charset=utf-8", "authorization": f"Bearer {_token()}",
            "appkey": config.KIS_APP_KEY, "appsecret": config.KIS_APP_SECRET, "tr_id": tr_id, "custtype": "P"}


def _get(path, tr_id, params):
    r = request_with_retry(_lim, "GET", _base() + path, headers_fn=lambda: _headers(tr_id), params=params)
    d = r.json()
    if d.get("rt_cd") != "0":
        raise RuntimeError(f"KIS 오류 {d.get('msg_cd')}: {d.get('msg1')}")
    return d


def _account():
    return {"CANO": config.KIS_ACCOUNT_NO, "ACNT_PRDT_CD": config.KIS_ACCOUNT_PRODUCT}


def is_market_open() -> bool:
    """평일 09:00~15:20 (장 마감 동시호가 제외). 공휴일은 판단하지 않으므로 주문이 거부되고 로그만 남는다."""
    now = dt.datetime.now()
    return now.weekday() < 5 and dt.time(9, 0) <= now.time() < dt.time(15, 20)


def _quote(symbol):
    return _get("/uapi/domestic-stock/v1/quotations/inquire-price", "FHKST01010100",
                {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": symbol})["output"]


def get_daily_closes(symbol: str, count: int = 40):
    """최근 30거래일까지 제공 (20일 이평 계산에는 충분)."""
    rows = _get("/uapi/domestic-stock/v1/quotations/inquire-daily-price", "FHKST01010400",
                {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": symbol,
                 "FID_PERIOD_DIV_CODE": "D", "FID_ORG_ADJ_PRC": "0"})["output"]
    closes = [float(r["stck_clpr"]) for r in rows if r.get("stck_clpr")]
    return list(reversed(closes))[-count:]


def get_price(symbol: str) -> float:
    return float(_quote(symbol)["stck_prpr"])


def get_trading_status(symbol: str):
    q = _quote(symbol)
    if q.get("temp_stop_yn") == "Y":
        return False, "거래정지"
    if q.get("iscd_stat_cls_code") in _BLOCKED_STATUS:
        return False, f"위험 상태 종목(코드 {q['iscd_stat_cls_code']})"
    price, upper, lower = int(q["stck_prpr"]), int(q.get("stck_mxpr") or 0), int(q.get("stck_llam") or 0)
    if upper and price >= upper:
        return False, "상한가"
    if lower and price <= lower:
        return False, "하한가"
    return True, ""


def _wait_fill(odno: str, symbol: str, timeout: int = 10):
    today = dt.date.today().strftime("%Y%m%d")
    params = {**_account(), "INQR_STRT_DT": today, "INQR_END_DT": today, "SLL_BUY_DVSN_CD": "00",
              "PDNO": symbol, "CCLD_DVSN": "00", "INQR_DVSN": "00", "INQR_DVSN_3": "00",
              "ORD_GNO_BRNO": "", "ODNO": odno, "INQR_DVSN_1": "", "CTX_AREA_FK100": "",
              "CTX_AREA_NK100": "", "EXCG_ID_DVSN_CD": "KRX"}
    deadline, filled = time.time() + timeout, None
    while time.time() < deadline:
        time.sleep(1)
        try:
            rows = _get("/uapi/domestic-stock/v1/trading/inquire-daily-ccld", _tr("ccld"), params)["output1"]
        except Exception as e:
            log.warning(f"체결 조회 오류: {e}")
            continue
        for row in rows:
            if row.get("odno", "").lstrip("0") != odno.lstrip("0"):
                continue
            qty = int(row.get("tot_ccld_qty") or 0)
            if qty > 0:
                filled = {"qty": qty, "price": float(row.get("avg_prvs") or 0)}
                if int(row.get("rmn_qty") or 0) == 0:
                    return filled
    if not filled:
        log.warning(f"체결 확인 실패 (주문번호 {odno}) - 잔고 동기화에서 보정됩니다")
    return filled


def _order(symbol: str, qty: int, side: str):
    body = {**_account(), "PDNO": symbol, "ORD_DVSN": "01", "ORD_QTY": str(qty), "ORD_UNPR": "0",
            "EXCG_ID_DVSN_CD": "KRX"}
    r = request_with_retry(_lim, "POST", _base() + "/uapi/domestic-stock/v1/trading/order-cash",
                           headers_fn=lambda: _headers(_tr(side)), json=body, retry_server_errors=False)
    d = r.json()
    if d.get("rt_cd") != "0":
        log.error(f"KIS 주문 실패 {d.get('msg_cd')}: {d.get('msg1')}")
        return None
    return _wait_fill(d["output"]["ODNO"], symbol)


def buy(symbol: str, budget_krw: float):
    qty = int(budget_krw // get_price(symbol))
    if qty < 1:
        log.info(f"{symbol}: 예산 {budget_krw:,.0f}원으로 1주도 살 수 없음")
        return None
    return _order(symbol, qty, "buy")


def sell(symbol: str, qty: float):
    return _order(symbol, int(qty), "sell")


def get_holdings() -> dict:
    params = {**_account(), "AFHR_FLPR_YN": "N", "OFL_YN": "", "INQR_DVSN": "02", "UNPR_DVSN": "01",
              "FUND_STTL_ICLD_YN": "N", "FNCG_AMT_AUTO_RDPT_YN": "N", "PRCS_DVSN": "00",
              "CTX_AREA_FK100": "", "CTX_AREA_NK100": ""}
    rows = _get("/uapi/domestic-stock/v1/trading/inquire-balance", _tr("balance"), params)["output1"]
    return {r["pdno"]: {"qty": int(r["hldg_qty"]), "avg_price": float(r["pchs_avg_pric"])}
            for r in rows if int(r.get("hldg_qty") or 0) > 0}
