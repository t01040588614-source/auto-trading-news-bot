"""환경변수 로더.

실행 위치와 상관없이 항상 이 파일이 있는 폴더의 .env를 읽는다.
`python config.py` 로 실행하면 키 설정 상태를 점검한다.
"""
import os
from dotenv import load_dotenv

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(PROJECT_ROOT, ".env")
load_dotenv(ENV_PATH)


def _get(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


def _float(name: str, default: float) -> float:
    try:
        return float(_get(name, str(default)))
    except ValueError:
        return default


def _bool(name: str, default: bool = False) -> bool:
    return _get(name, str(default)).lower() in ("1", "true", "yes", "y", "on")


# ---- 알림 (텔레그램) ----
TELEGRAM_BOT_TOKEN = _get("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = _get("TELEGRAM_CHAT_ID")

# ---- 뉴스 요약 (Claude) ----
ANTHROPIC_API_KEY = _get("ANTHROPIC_API_KEY")
CLAUDE_MODEL = _get("CLAUDE_MODEL", "claude-haiku-4-5-20251001")

# ---- 한국투자증권 (한국 주식) ----
KIS_APP_KEY = _get("KIS_APP_KEY")
KIS_APP_SECRET = _get("KIS_APP_SECRET")
KIS_ACCOUNT_NO = _get("KIS_ACCOUNT_NO")            # 계좌번호 앞 8자리
KIS_ACCOUNT_PRODUCT = _get("KIS_ACCOUNT_PRODUCT", "01")  # 계좌번호 뒤 2자리
KIS_MOCK = _bool("KIS_MOCK", False)                # True면 모의투자 서버 사용

# ---- Alpaca (미국 주식) ----
ALPACA_API_KEY = _get("ALPACA_API_KEY")
ALPACA_SECRET_KEY = _get("ALPACA_SECRET_KEY")
ALPACA_PAPER = _bool("ALPACA_PAPER", False)

# ---- Upbit (코인) ----
UPBIT_ACCESS_KEY = _get("UPBIT_ACCESS_KEY")
UPBIT_SECRET_KEY = _get("UPBIT_SECRET_KEY")

# ---- 매매 설정 ----
ENABLE_AUTO_TRADING = _bool("ENABLE_AUTO_TRADING", False)  # False면 신호만 알림, 실제 주문 안 함
TRADE_INTERVAL_MINUTES = int(_float("TRADE_INTERVAL_MINUTES", 10))
MAX_POSITION_KRW = _float("MAX_POSITION_KRW", 100_000)     # 종목당 최대 매수 금액(원)
TAKE_PROFIT_PCT = _float("TAKE_PROFIT_PCT", 5.0)
STOP_LOSS_PCT = _float("STOP_LOSS_PCT", -3.0)
MAX_DAILY_LOSS_KRW = _float("MAX_DAILY_LOSS_KRW", 30_000)  # 하루 실현손실 한도 도달 시 신규 매수 중단
USD_KRW_FALLBACK = _float("USD_KRW_FALLBACK", 1400)        # 실시간 환율 조회가 전부 실패했을 때만 사용

# ---- 수수료/세금 (%) - 본인 계좌 조건에 맞게 조정 ----
KIS_FEE_PCT = _float("KIS_FEE_PCT", 0.015)
KIS_SELL_TAX_PCT = _float("KIS_SELL_TAX_PCT", 0.20)
ALPACA_FEE_PCT = _float("ALPACA_FEE_PCT", 0.0)
UPBIT_FEE_PCT = _float("UPBIT_FEE_PCT", 0.05)


def market_enabled(broker: str) -> bool:
    """키가 채워진 시장만 매매 대상으로 쓴다."""
    return {
        "kis": bool(KIS_APP_KEY and KIS_APP_SECRET and KIS_ACCOUNT_NO),
        "alpaca": bool(ALPACA_API_KEY and ALPACA_SECRET_KEY),
        "upbit": bool(UPBIT_ACCESS_KEY and UPBIT_SECRET_KEY),
    }[broker]


def check():
    # 윈도우 cp949 콘솔에서도 깨지지 않도록 이모지 대신 ASCII 표시만 사용
    print(f".env 경로: {ENV_PATH} (존재: {os.path.exists(ENV_PATH)})")
    groups = {
        "알림(필수)": ["TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"],
        "뉴스 요약(필수)": ["ANTHROPIC_API_KEY"],
        "한국주식(선택)": ["KIS_APP_KEY", "KIS_APP_SECRET", "KIS_ACCOUNT_NO"],
        "미국주식(선택)": ["ALPACA_API_KEY", "ALPACA_SECRET_KEY"],
        "코인(선택)": ["UPBIT_ACCESS_KEY", "UPBIT_SECRET_KEY"],
    }
    for group, keys in groups.items():
        print(f"\n[{group}]")
        for k in keys:
            print(f"  {'[OK]' if _get(k) else '[--]'} {k}")
    print(f"\n자동매매 실제 주문: {'켜짐' if ENABLE_AUTO_TRADING else '꺼짐(신호 알림만)'}")
    print(f"KIS 서버: {'모의투자' if KIS_MOCK else '실전'} / Alpaca: {'paper' if ALPACA_PAPER else 'live'}")
    print(f"종목당 최대 {MAX_POSITION_KRW:,.0f}원, 익절 {TAKE_PROFIT_PCT}%, 손절 {STOP_LOSS_PCT}%, "
          f"일일 손실한도 {MAX_DAILY_LOSS_KRW:,.0f}원")


if __name__ == "__main__":
    check()
