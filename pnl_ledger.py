"""손익기록.txt (사람이 읽는 매매 기록) + cumulative_pnl.json (누적 순손익)."""
import datetime as dt
import store

_LEDGER = "손익기록.txt"
_CUM = "cumulative_pnl.json"


def cumulative_krw() -> float:
    return store.load(_CUM, {"total_krw": 0.0})["total_krw"]


def record(broker, symbol, name, side, qty, price, currency, fee_krw, pnl_krw=None, reason=""):
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = (f"{now} | {broker} | {name}({symbol}) | {side} | 수량 {qty:g} | "
            f"가격 {price:,.4f} {currency} | 수수료·세금 {fee_krw:,.0f}원")
    if pnl_krw is not None:
        total = cumulative_krw() + pnl_krw
        store.save(_CUM, {"total_krw": total})
        line += f" | 순손익 {pnl_krw:+,.0f}원 | 누적 {total:+,.0f}원"
    if reason:
        line += f" | {reason}"
    with open(store.path(_LEDGER), "a", encoding="utf-8") as f:
        f.write(line + "\n")
    return line
