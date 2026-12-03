# 자동매매 + 뉴스 브리핑 봇 (텔레그램 버전)

국내·해외 뉴스를 하루 5번(00/06/12/18/22시) Claude로 요약해 텔레그램으로 보내고,
한국 주식(한국투자증권)·미국 주식(Alpaca)·코인(Upbit)을 5/20일 이동평균 크로스 + %익절·손절로 자동매매한다.

> 수익을 보장하지 않습니다. 자동매매는 기본값이 **꺼짐**이고, 켜기 전까지는 매수/매도 **신호만** 텔레그램으로 옵니다.

## 한눈에 보기

1인 개발 프로젝트입니다. 뉴스 수집·요약부터 3개 시장 주문, 손익 기록, 장애 복구까지 사람 손 없이 돌아가도록 만들었습니다.

```mermaid
flowchart LR
    S[scheduler_main.py<br/>APScheduler] -->|00·06·12·18·22시| N[news_bot.py<br/>RSS 수집 + Claude 요약]
    N --> T[telegram_sender.py<br/>텔레그램 발송]
    S -->|N분마다| TR[trader.py]
    TR --> ST[strategy.py<br/>5/20일 이동평균 크로스<br/>%익절·손절]
    TR --> B[brokers/<br/>KIS · Alpaca · Upbit]
    TR --> P[fees.py · pnl_ledger.py<br/>수수료·세금 반영 손익]
    TR --> T
    S -->|20초마다| H[heartbeat.json]
    W[watchdog.py<br/>5분마다 실행] -->|확인| H
    W -->|꺼졌으면 재시작 + 경고| S
```

| 연동 | 용도 | 코드 |
| --- | --- | --- |
| 한국투자증권(KIS) | 국내 주식 | `brokers/kis.py` |
| Alpaca | 미국 주식 | `brokers/alpaca_broker.py` |
| Upbit | 코인 | `brokers/upbit.py` |
| Anthropic(Claude) | 뉴스 요약 | `news_bot.py` |
| Telegram | 브리핑·매매 알림 | `telegram_sender.py` |

### 운영 안정성에서 신경 쓴 점

- **장애 복구**: 메인 프로세스가 20초마다 생존 신호를 남기고, `watchdog.py`가 5분마다 확인합니다. 프로세스가 꺼졌으면 자동 재시작하고, 켜져 있는데 멈췄으면 매매 도중 강제 종료가 위험하므로 경고만 보냅니다.
- **중복 주문 방지**: 주문 요청은 서버 오류가 나도 재시도하지 않고, 같은 종목은 하루 한 번만 주문합니다.
- **체결 확인**: 주문 후 10초 안에 체결이 확인되지 않으면 그 종목을 멈추고 실제 잔고를 다시 조회해 기록을 맞춥니다.
- **토큰 관리**: KIS 접근 토큰을 만료 시간과 함께 저장해 두고, 만료 10분 전에 새로 발급합니다.
- **API 제한 대응**: `ratelimit.py`에서 호출 속도를 조절하고 조회 요청은 재시도합니다.
- **환율**: 실시간 USD/KRW를 10분 캐시하고, 실패하면 마지막 성공값 → `.env` 기본값 순으로 대체합니다.
- **손실 한도**: 하루 실현손실이 한도를 넘으면 그날 신규 매수를 멈춥니다(매도 감시는 계속).
- **예외 종목**: 거래정지·상한가·하한가·투자경고 종목은 매매하지 않습니다.
- **비밀값 분리**: API 키와 계좌번호는 코드에 넣지 않고 `.env`에서만 읽습니다(`.env.example` 참고).

## 새 PC 설치 (Windows)

```bat
cd C:\봇폴더\auto-trading-news-bot
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

메모장으로 `.env`를 열어 값을 채운다. 저장할 때 파일 형식을 "모든 파일"로 해서 `.env.txt`가 되지 않게 주의.

## 텔레그램 준비 (5분)

1. 텔레그램에서 `@BotFather` 검색 → `/newbot` → 봇 이름 정하기 → 받은 토큰을 `.env`의 `TELEGRAM_BOT_TOKEN`에 입력
2. 방금 만든 내 봇을 검색해서 아무 메시지나 한 번 보내기
3. `python telegram_sender.py chatid` → 출력된 숫자를 `TELEGRAM_CHAT_ID`에 입력
4. `python telegram_sender.py` → 테스트 메시지가 오면 성공

## 실행 순서 (이 순서대로 하나씩)

1. `python config.py` → 쓰려는 항목이 전부 `[OK]`인지 확인
2. `python telegram_sender.py` → 텔레그램 수신 확인
3. `python news_bot.py` → 뉴스 브리핑 한 번 받아보기
4. `python backtest.py` → 감시 종목들의 과거 성과 참고
5. `ENABLE_AUTO_TRADING=false` 상태로 `python scheduler_main.py`를 며칠 돌리기
   → 매수/매도 **신호만** 텔레그램으로 오고 주문은 안 나감
6. 문제없으면 `MAX_POSITION_KRW`를 작게(예: 20000) 잡고 `ENABLE_AUTO_TRADING=true`

## 상시 실행 (Windows 작업 스케줄러)

- 메인: 프로그램 `C:\봇폴더\auto-trading-news-bot\.venv\Scripts\pythonw.exe`,
  인수 `scheduler_main.py`, 시작 위치 `C:\봇폴더\auto-trading-news-bot`, 트리거 "로그온할 때"
- 감시: 같은 pythonw.exe, 인수 `watchdog.py`, 같은 시작 위치, 트리거 5분마다 반복
- 절전 모드에 들어가면 멈추므로 전원 설정에서 절전 해제

## 안전장치

- **봇이 직접 산 종목만 관리**한다. 계좌에 원래 들고 있던 종목은 감시 목록에 있어도 팔지 않는다.
- 같은 종목은 하루에 한 번만 주문한다.
- 주문 후 10초 안에 체결 확인이 안 되면 그 종목을 멈추고 잔고를 다시 조회해 보정한다.
- 주문 요청은 서버 오류 시 재시도하지 않는다 (중복 주문 방지).
- 거래정지·상한가·하한가·투자경고 종목은 매수도 매도도 건너뛴다.
- 하루 실현손실이 `MAX_DAILY_LOSS_KRW`를 넘으면 그날 신규 매수 중단 (매도 감시는 계속).
- 매일 08:50, 그리고 봇 시작 시 실제 잔고와 기록을 맞춘다.

## 알아둘 점

- 업비트 API 키는 발급할 때 **이 PC의 공인 IP**를 허용 IP로 등록해야 주문이 된다.
- 한국 주식은 평일 09:00~15:20에만 매매한다. 공휴일은 따로 판단하지 않아 주문이 거부되고 로그만 남는다.
- KIS는 일봉을 최근 30거래일만 주기 때문에 한국 주식 백테스트는 기간이 짧다.
- 증권거래세 등 수수료·세금 비율은 `.env`에서 본인 조건에 맞게 수정한다.

## 파일 구조

```
config.py          .env 로더, `python config.py`로 키 점검
telegram_sender.py 텔레그램 발송, Chat ID 확인
news_bot.py        뉴스 수집 + Claude 요약 + 발송
trader.py          자동매매 실행 + 잔고 동기화
strategy.py        이동평균 크로스 / 익절·손절 판단
fees.py            수수료·세금 반영 순손익
fx.py              실시간 USD/KRW 환율 (캐시 + 폴백)
positions.py       봇이 보유한 포지션, 당일 실현손익
pnl_ledger.py      손익기록.txt, 누적 순손익
backtest.py        과거 데이터 간이 검증
scheduler_main.py  진입점 (스케줄러)
watchdog.py        메인 프로세스 감시/재시작
heartbeat.py       생존 신호
ratelimit.py       API 속도 제한 + 재시도
logging_setup.py   logs/trading.log
store.py           JSON 파일 저장
watchlist.json     감시 종목 목록 (자유롭게 수정)
brokers/           kis.py, alpaca_broker.py, upbit.py
```
