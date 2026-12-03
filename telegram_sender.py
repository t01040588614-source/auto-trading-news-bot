"""텔레그램 메시지 발송.

- 토큰 만료가 없어서 카카오 때 필요했던 재인증/쿨다운 로직이 전부 필요 없다.
- `python telegram_sender.py`        : 테스트 메시지 발송
- `python telegram_sender.py chatid` : 봇에게 보낸 메시지로 Chat ID 확인
"""
import sys
import time
import requests
import config
import logging_setup

log = logging_setup.get_logger("telegram")

_API = "https://api.telegram.org/bot{token}/{method}"
_MAX_LEN = 4000  # 텔레그램 한도 4096자, 여유 있게 자름


def _chunks(text: str):
    parts, buf = [], ""
    for line in text.splitlines(keepends=True):
        while len(line) > _MAX_LEN:
            if buf:
                parts.append(buf)
                buf = ""
            parts.append(line[:_MAX_LEN])
            line = line[_MAX_LEN:]
        if len(buf) + len(line) > _MAX_LEN:
            parts.append(buf)
            buf = ""
        buf += line
    if buf:
        parts.append(buf)
    return parts or [""]


def _send_one(text: str) -> bool:
    url = _API.format(token=config.TELEGRAM_BOT_TOKEN, method="sendMessage")
    data = {"chat_id": config.TELEGRAM_CHAT_ID, "text": text, "disable_web_page_preview": True}
    for attempt in range(3):
        try:
            r = requests.post(url, data=data, timeout=10)
            if r.status_code == 200:
                return True
            if r.status_code == 429:
                wait = r.json().get("parameters", {}).get("retry_after", 5)
                time.sleep(wait)
                continue
            if r.status_code in (400, 401, 403, 404):
                # 토큰/Chat ID가 틀린 경우라 재시도해도 소용없음
                log.error(f"텔레그램 발송 실패({r.status_code}) - 토큰/Chat ID 확인 필요: {r.text[:200]}")
                return False
            log.warning(f"텔레그램 발송 실패({r.status_code}), 재시도 {attempt + 1}/3")
        except requests.RequestException as e:
            log.warning(f"텔레그램 네트워크 오류, 재시도 {attempt + 1}/3: {e}")
        time.sleep(2 ** attempt)
    return False


def send_text(text: str) -> bool:
    if not (config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID):
        log.warning("텔레그램 설정이 비어 있어 발송을 건너뜁니다 (.env 확인)")
        return False
    ok = True
    for part in _chunks(text):
        ok = _send_one(part) and ok
    return ok


def print_chat_ids():
    url = _API.format(token=config.TELEGRAM_BOT_TOKEN, method="getUpdates")
    data = requests.get(url, timeout=10).json()
    chats = {u["message"]["chat"]["id"]: u["message"]["chat"].get("first_name", "")
             for u in data.get("result", []) if "message" in u}
    if not chats:
        print("받은 메시지가 없습니다. 텔레그램에서 내 봇에게 아무 메시지나 보낸 뒤 다시 실행하세요.")
    for cid, name in chats.items():
        print(f"TELEGRAM_CHAT_ID={cid}   ({name})")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "chatid":
        print_chat_ids()
    else:
        print("발송 성공" if send_text("자동매매/뉴스봇 텔레그램 연결 테스트입니다.") else "발송 실패 - 로그 확인")
