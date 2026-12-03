"""Alpaca (미국 주식). 금액 단위는 USD."""
import datetime as dt
import math
import time
import config
import logging_setup
from ratelimit import RateLimiter, request_with_retry

log = logging_setup.get_logger("alpaca")

NAME, CURRENCY = "alpaca", "USD"
DATA = "https://data.alpaca.markets"
_lim = RateLimiter(3)  # 분당 200회 제한


def _base():
    return "https://paper-api.alpaca.markets" if config.ALPACA_PAPER else "https://api.alpaca.markets"


def _headers():
    return {"APCA-API-KEY-ID": config.ALPACA_API_KEY, "APCA-API-SECRET-KEY": config.ALPACA_SECRET_KEY}


def _get(url, **params):
    r = request_with_retry(_lim, "GET", url, headers_fn=_headers, params=params or None)
    r.raise_for_status()
    return r.json()


def is_market_open() -> bool:
    return bool(_get(f"{_base()}/v2/clock")["is_open"])


def get_daily_closes(symbol: str, count: int = 40):
    start = (dt.datetime.utcnow() - dt.timedelta(days=count * 2)).date().isoformat()
    data = _get(f"{DATA}/v2/stocks/{symbol}/bars", timeframe="1Day", start=start,
                limit=1000, feed="iex", adjustment="all")
    return [float(b["c"]) for b in (data.get("bars") or [])][-count:]


def get_price(symbol: str) -> float:
    return float(_get(f"{DATA}/v2/stocks/{symbol}/trades/latest", feed="iex")["trade"]["p"])


def _asset(symbol: str) -> dict:
    return _get(f"{_base()}/v2/assets/{symbol}")


def get_trading_status(symbol: str):
    a = _asset(symbol)
    if a.get("status") != "active" or not a.get("tradable"):
        return False, "거래 불가 종목(비활성/거래정지)"
    return True, ""


def _wait_fill(order_id: str, timeout: int = 10):
    deadline = time.time() + timeout
    d = {}
    while time.time() < deadline:
        time.sleep(1)
        d = _get(f"{_base()}/v2/orders/{order_id}")
        if d.get("status") in ("filled", "canceled", "expired", "rejected"):
            break
    qty = float(d.get("filled_qty") or 0)
    if qty > 0:
        return {"qty": qty, "price": float(d["filled_avg_price"])}
    log.warning(f"체결 확인 실패 (order={order_id}, status={d.get('status')}) - 잔고 동기화에서 보정됩니다")
    return None


def _order(body: dict):
    body.update(type="market", time_in_force="day")
    r = request_with_retry(_lim, "POST", f"{_base()}/v2/orders", headers_fn=_headers,
                           json=body, retry_server_errors=False)
    if r.status_code not in (200, 201):
        log.error(f"Alpaca 주문 실패 {r.status_code}: {r.text[:300]}")
        return None
    return _wait_fill(r.json()["id"])


def buy(symbol: str, budget_usd: float):
    if _asset(symbol).get("fractionable"):
        if budget_usd < 1:
            return None
        return _order({"symbol": symbol, "side": "buy", "notional": f"{budget_usd:.2f}"})
    qty = math.floor(budget_usd / get_price(symbol))
    if qty < 1:
        log.info(f"{symbol}: 예산 ${budget_usd:.2f}로 1주도 살 수 없음")
        return None
    return _order({"symbol": symbol, "side": "buy", "qty": str(qty)})


def sell(symbol: str, qty: float):
    return _order({"symbol": symbol, "side": "sell", "qty": f"{qty:g}"})


def get_holdings() -> dict:
    return {p["symbol"]: {"qty": float(p["qty"]), "avg_price": float(p["avg_entry_price"])}
            for p in _get(f"{_base()}/v2/positions")}
