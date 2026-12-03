"""자동매매 실행기.

안전장치
- 봇이 직접 산 종목만 관리한다. 계좌에 원래 있던 종목은 절대 건드리지 않는다.
- 주문 후 체결 확인이 안 되면 그 종목은 당일 재주문하지 않고, 바로 잔고를 조회해 보정한다.
- 거래정지/상한가/하한가/투자경고 종목은 매수·매도 모두 건너뛴다 (하한가 시장가 매도가
  미체결로 쌓이면서 다음 주기에 중복 주문되는 것을 막기 위해).
"""
import datetime as dt
import json
import threading
import config
import fees
import fx
import logging_setup
import pnl_ledger
import positions
import store
import strategy
import telegram_sender
from brokers import alpaca_broker, kis, upbit

log = logging_setup.get_logger("trader")

BROKERS = {"kis": kis, "alpaca": alpaca_broker, "upbit": upbit}
_lock = threading.Lock()
_cooldown = {}    # key -> 날짜. 같은 날 같은 종목 재주문/중복 알림 방지
_pending = set()  # 주문은 넣었는데 체결 확인이 안 된 종목 (잔고 동기화에서 확정)


def _watchlist() -> dict:
    with open(store.path("watchlist.json"), encoding="utf-8") as f:
        return json.load(f)


def _to_krw(broker: str, amount: float) -> float:
    return amount * fx.get_usd_krw() if broker == "alpaca" else amount


def _notify(text: str):
    log.info(text.replace("\n", " / "))
    telegram_sender.send_text(text)


def _in_cooldown(key: str) -> bool:
    return _cooldown.get(key) == dt.date.today()


def _buy(broker, mod, item, key, price):
    name, symbol = item["name"], item["symbol"]
    _cooldown[key] = dt.date.today()
    if not config.ENABLE_AUTO_TRADING:
        _notify(f"[매수 신호] {name}({symbol}) 현재가 {price:,.4g} {mod.CURRENCY}\n(자동매매 꺼짐 - 주문 안 함)")
        return
    budget = config.MAX_POSITION_KRW / (fx.get_usd_krw() if broker == "alpaca" else 1)
    fill = mod.buy(symbol, budget)
    if not fill:
        _pending.add(key)
        _notify(f"[매수 확인 필요] {name}({symbol}) 주문 결과를 확인하지 못했습니다. 잔고를 다시 조회합니다.")
        sync_broker(broker)
        return
    fee_krw = _to_krw(broker, fees.buy_cost(broker, fill["qty"] * fill["price"]))
    positions.upsert(key, {"broker": broker, "symbol": symbol, "name": name, "qty": fill["qty"],
                           "avg_price": fill["price"], "opened_at": dt.datetime.now().isoformat(timespec="seconds")})
    line = pnl_ledger.record(broker, symbol, name, "매수", fill["qty"], fill["price"], mod.CURRENCY, fee_krw)
    _notify(f"[매수 체결]\n{line}")


def _sell(broker, mod, pos, key, reason):
    name, symbol = pos["name"], pos["symbol"]
    _cooldown[key] = dt.date.today()
    if not config.ENABLE_AUTO_TRADING:
        _notify(f"[매도 신호] {name}({symbol}) {reason}\n(자동매매 꺼짐 - 주문 안 함)")
        return
    fill = mod.sell(symbol, pos["qty"])
    if not fill:
        _pending.add(key)
        _notify(f"[매도 확인 필요] {name}({symbol}) 주문 결과를 확인하지 못했습니다. 잔고를 다시 조회합니다.")
        sync_broker(broker)
        return
    pnl_krw = _to_krw(broker, fees.net_pnl(broker, pos["avg_price"], fill["price"], fill["qty"]))
    fee_krw = _to_krw(broker, fees.sell_cost(broker, fill["qty"] * fill["price"]))
    remaining = pos["qty"] - fill["qty"]
    if remaining > 1e-9:
        positions.upsert(key, {**pos, "qty": remaining})
    else:
        positions.remove(key)
    positions.add_realized(pnl_krw)
    line = pnl_ledger.record(broker, symbol, name, "매도", fill["qty"], fill["price"], mod.CURRENCY,
                             fee_krw, pnl_krw, reason)
    _notify(f"[매도 체결]\n{line}")


def _handle(broker, mod, item):
    symbol = item["symbol"]
    key = f"{broker}:{symbol}"
    if _in_cooldown(key) or key in _pending:
        return
    pos = positions.get(key)
    closes = mod.get_daily_closes(symbol)
    price = mod.get_price(symbol)

    if pos:
        reason = strategy.exit_reason(pos["avg_price"], price, closes)
        if not reason:
            return
    elif not strategy.should_buy(closes):
        return
    elif positions.today_realized_krw() <= -config.MAX_DAILY_LOSS_KRW:
        log.info(f"{symbol}: 일일 손실한도 도달로 신규 매수 중단")
        return

    ok, why = mod.get_trading_status(symbol)
    if not ok:
        log.info(f"{item['name']}({symbol}) 건너뜀: {why}")
        return
    if pos:
        _sell(broker, mod, pos, key, reason)
    else:
        _buy(broker, mod, item, key, price)


def run_cycle():
    with _lock:
        watch = _watchlist()
        for broker, mod in BROKERS.items():
            if not config.market_enabled(broker):
                continue
            try:
                if not mod.is_market_open():
                    continue
            except Exception as e:
                log.error(f"[{broker}] 장 운영 여부 확인 실패: {e}")
                continue
            for item in watch.get(broker, []):
                try:
                    _handle(broker, mod, item)
                except Exception as e:
                    log.exception(f"[{broker}] {item.get('symbol')} 처리 중 오류: {e}")


def sync_broker(broker: str, final: bool = False):
    """브로커 실제 보유량 기준으로 봇이 관리하는 포지션만 보정한다.

    final=False(주문 직후)면 아직 체결이 안 잡힌 종목을 확인 대기 상태로 남겨두고,
    final=True(매일 08:50 정기 동기화)에서 최종 정리한다.
    """
    mod = BROKERS[broker]
    holdings = mod.get_holdings()
    for key, pos in list(positions.all_positions().items()):
        if pos["broker"] != broker:
            continue
        h = holdings.get(pos["symbol"])
        if not h:
            positions.remove(key)
            _notify(f"[잔고 보정] {pos['name']}({pos['symbol']}) 실제 보유가 없어 기록에서 제거했습니다.")
        elif abs(h["qty"] - pos["qty"]) > 1e-9:
            positions.upsert(key, {**pos, "qty": h["qty"], "avg_price": h["avg_price"]})
            _notify(f"[잔고 보정] {pos['name']}({pos['symbol']}) 수량 {pos['qty']:g} -> {h['qty']:g}")
    names = {f"{broker}:{i['symbol']}": i["name"] for i in _watchlist().get(broker, [])}
    for key in [k for k in _pending if k.startswith(broker + ":")]:
        symbol = key.split(":", 1)[1]
        if symbol in holdings and not positions.get(key):
            h = holdings[symbol]
            positions.upsert(key, {"broker": broker, "symbol": symbol, "name": names.get(key, symbol),
                                   "qty": h["qty"], "avg_price": h["avg_price"],
                                   "opened_at": dt.datetime.now().isoformat(timespec="seconds")})
            _notify(f"[잔고 보정] {symbol} 체결이 확인되어 기록에 추가했습니다 (수량 {h['qty']:g}).")
            _pending.discard(key)
        elif final:
            _pending.discard(key)


def sync_balances():
    with _lock:
        for broker in BROKERS:
            if config.market_enabled(broker):
                try:
                    sync_broker(broker, final=True)
                except Exception as e:
                    log.error(f"[{broker}] 잔고 동기화 실패: {e}")
