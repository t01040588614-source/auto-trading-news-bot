"""매매 신호: 5일/20일 이동평균 크로스 + %익절/손절. closes는 오래된 순 -> 최신 순."""
import config

SHORT, LONG = 5, 20


def _sma(values, n):
    return sum(values[-n:]) / n


def cross(closes):
    """'golden' / 'dead' / None"""
    if len(closes) < LONG + 1:
        return None
    prev_s, prev_l = _sma(closes[:-1], SHORT), _sma(closes[:-1], LONG)
    cur_s, cur_l = _sma(closes, SHORT), _sma(closes, LONG)
    if prev_s <= prev_l and cur_s > cur_l:
        return "golden"
    if prev_s >= prev_l and cur_s < cur_l:
        return "dead"
    return None


def should_buy(closes) -> bool:
    return cross(closes) == "golden"


def exit_reason(avg_price: float, cur_price: float, closes):
    """매도해야 하면 사유 문자열, 아니면 None"""
    pct = (cur_price / avg_price - 1) * 100
    if pct >= config.TAKE_PROFIT_PCT:
        return f"익절 {pct:+.2f}%"
    if pct <= config.STOP_LOSS_PCT:
        return f"손절 {pct:+.2f}%"
    if cross(closes) == "dead":
        return f"데드크로스 ({pct:+.2f}%)"
    return None
