"""Upbit (코인). 심볼 예: KRW-BTC"""
import hashlib
import time
import uuid
from urllib.parse import unquote, urlencode
import jwt
import config
import logging_setup
from ratelimit import RateLimiter, request_with_retry

log = logging_setup.get_logger("upbit")

NAME, CURRENCY = "upbit", "KRW"
BASE = "https://api.upbit.com"
MIN_ORDER_KRW = 5000
_quote = RateLimiter(8)   # 시세 조회 초당 10회 제한
_exch = RateLimiter(7)    # 주문 초당 8회 제한
_market_cache = {"data": None, "ts": 0.0}


def _auth(params=None):
    payload = {"access_key": config.UPBIT_ACCESS_KEY, "nonce": str(uuid.uuid4())}
    if params:
        q = unquote(urlencode(params, doseq=True)).encode()
        payload["query_hash"] = hashlib.sha512(q).hexdigest()
        payload["query_hash_alg"] = "SHA512"
    token = jwt.encode(payload, config.UPBIT_SECRET_KEY, algorithm="HS256")
    return {"Authorization": f"Bearer {token}"}


def is_market_open() -> bool:
    return True


def get_daily_closes(symbol: str, count: int = 40):
    r = request_with_retry(_quote, "GET", f"{BASE}/v1/candles/days",
                           params={"market": symbol, "count": count})
    r.raise_for_status()
    return [float(c["trade_price"]) for c in reversed(r.json())]


def get_price(symbol: str) -> float:
    r = request_with_retry(_quote, "GET", f"{BASE}/v1/ticker", params={"markets": symbol})
    r.raise_for_status()
    return float(r.json()[0]["trade_price"])


def get_trading_status(symbol: str):
    if not _market_cache["data"] or time.time() - _market_cache["ts"] > 600:
        r = request_with_retry(_quote, "GET", f"{BASE}/v1/market/all", params={"isDetails": "true"})
        r.raise_for_status()
        _market_cache.update(data={m["market"]: m for m in r.json()}, ts=time.time())
    m = _market_cache["data"].get(symbol)
    if not m:
        return False, "상장되지 않았거나 폐지된 마켓"
    event = m.get("market_event") or {}
    if m.get("market_warning") == "CAUTION" or event.get("warning"):
        return False, "투자유의 종목"
    return True, ""


def _wait_fill(order_uuid: str, timeout: int = 10):
    params = {"uuid": order_uuid}
    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(1)
        r = request_with_retry(_exch, "GET", f"{BASE}/v1/order", params=params,
                               headers_fn=lambda: _auth(params))
        if r.status_code != 200:
            continue
        d = r.json()
        executed = float(d.get("executed_volume") or 0)
        # 시장가 매수는 잔여 금액 때문에 state가 'cancel'로 끝나는 게 정상
        if d.get("state") in ("done", "cancel") and executed > 0:
            funds = sum(float(t["funds"]) for t in d.get("trades", []))
            price = funds / executed if funds else float(d.get("price") or 0)
            return {"qty": executed, "price": price}
    log.warning(f"체결 확인 시간 초과 (uuid={order_uuid}) - 다음 잔고 동기화에서 보정됩니다")
    return None


def _order(params: dict):
    r = request_with_retry(_exch, "POST", f"{BASE}/v1/orders", json=params,
                           headers_fn=lambda: _auth(params), retry_server_errors=False)
    if r.status_code not in (200, 201):
        log.error(f"Upbit 주문 실패 {r.status_code}: {r.text[:300]}")
        return None
    return _wait_fill(r.json()["uuid"])


def buy(symbol: str, budget_krw: float):
    if budget_krw < MIN_ORDER_KRW:
        log.info(f"{symbol}: 주문 금액 {budget_krw:,.0f}원이 최소 {MIN_ORDER_KRW}원 미만")
        return None
    return _order({"market": symbol, "side": "bid", "ord_type": "price", "price": str(int(budget_krw))})


def sell(symbol: str, qty: float):
    volume = f"{qty:.8f}".rstrip("0").rstrip(".")
    return _order({"market": symbol, "side": "ask", "ord_type": "market", "volume": volume})


def get_holdings() -> dict:
    r = request_with_retry(_exch, "GET", f"{BASE}/v1/accounts", headers_fn=_auth)
    r.raise_for_status()
    out = {}
    for a in r.json():
        qty = float(a["balance"]) + float(a["locked"])
        if a["currency"] != "KRW" and qty > 0:
            out[f"{a['unit_currency']}-{a['currency']}"] = {"qty": qty, "avg_price": float(a["avg_buy_price"])}
    return out
