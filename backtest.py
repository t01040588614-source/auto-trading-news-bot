"""현재 전략(5/20 이평 크로스 + 익절/손절)을 과거 일봉 종가로 간이 검증.

- 종가에 사고 종가에 판다고 가정 (실제 체결가와 차이 있음, 참고용)
- Upbit은 키 없이도 가능, Alpaca는 키 필요
- KIS는 API가 최근 30거래일만 줘서 검증 기간이 짧음 (참고만)
"""
import config
import fees
import fx
import strategy
import trader


def simulate(broker: str, closes):
    trades, pos = [], None
    for i in range(strategy.LONG + 1, len(closes)):
        window, price = closes[: i + 1], closes[i]
        if pos is None:
            if strategy.should_buy(window):
                pos = price
        elif strategy.exit_reason(pos, price, window):
            trades.append(fees.net_pnl(broker, pos, price, 1) / pos * 100)  # 수익률(%)
            pos = None
    return trades


def main():
    watch = trader._watchlist()
    for broker, mod in trader.BROKERS.items():
        if broker != "upbit" and not config.market_enabled(broker):
            print(f"[{broker}] 키가 없어 건너뜀")
            continue
        for item in watch.get(broker, []):
            try:
                closes = mod.get_daily_closes(item["symbol"], 200)
            except Exception as e:
                print(f"[{broker}] {item['name']}: 시세 조회 실패 ({e})")
                continue
            trades = simulate(broker, closes)
            if not trades:
                print(f"[{broker}] {item['name']}: {len(closes)}일 동안 완료된 매매 없음")
                continue
            wins = sum(1 for t in trades if t > 0)
            total = sum(trades)
            per_trade_krw = config.MAX_POSITION_KRW * total / 100
            print(f"[{broker}] {item['name']}: {len(closes)}일, 매매 {len(trades)}회, 승률 {wins / len(trades):.0%}, "
                  f"수익률 합계 {total:+.2f}% (종목당 {config.MAX_POSITION_KRW:,.0f}원 기준 약 {per_trade_krw:+,.0f}원)")
    print(f"\n참고 환율: {fx.get_usd_krw():,.1f}원/USD")


if __name__ == "__main__":
    main()
