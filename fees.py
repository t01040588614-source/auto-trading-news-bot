"""브로커별 수수료/세금 계산 (금액은 해당 브로커 통화 기준)."""
import config

# (매수 수수료%, 매도 수수료%, 매도 세금%)
_RATES = {
    "kis": lambda: (config.KIS_FEE_PCT, config.KIS_FEE_PCT, config.KIS_SELL_TAX_PCT),
    "alpaca": lambda: (config.ALPACA_FEE_PCT, config.ALPACA_FEE_PCT, 0.0),
    "upbit": lambda: (config.UPBIT_FEE_PCT, config.UPBIT_FEE_PCT, 0.0),
}


def buy_cost(broker: str, amount: float) -> float:
    return amount * _RATES[broker]()[0] / 100


def sell_cost(broker: str, amount: float) -> float:
    _, fee, tax = _RATES[broker]()
    return amount * (fee + tax) / 100


def net_pnl(broker: str, avg_price: float, sell_price: float, qty: float) -> float:
    """수수료/세금을 뺀 실질 손익."""
    buy_amt, sell_amt = avg_price * qty, sell_price * qty
    return sell_amt - buy_amt - buy_cost(broker, buy_amt) - sell_cost(broker, sell_amt)
