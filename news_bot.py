"""국내/해외 RSS 수집 -> Claude 요약 -> 텔레그램 발송.

기본 피드에서 기사가 거의 안 모이면(피드가 죽었거나 주소가 바뀐 경우) 백업 피드로 보충한다.
`python news_bot.py` 로 한 번 바로 실행해볼 수 있다.
"""
import calendar
import datetime as dt
import time
import feedparser
import requests
import config
import logging_setup
import telegram_sender

log = logging_setup.get_logger("news")

FEEDS = {
    "국내": {
        "main": [
            "https://www.yna.co.kr/rss/economy.xml",
            "https://www.hankyung.com/feed/finance",
            "https://www.mk.co.kr/rss/30100041/",
        ],
        "backup": ["https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=ko&gl=KR&ceid=KR:ko"],
    },
    "해외": {
        "main": [
            "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114",
            "https://feeds.content.dowjones.io/public/rss/mw_topstories",
            "https://finance.yahoo.com/news/rssindex",
        ],
        "backup": ["https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=en-US&gl=US&ceid=US:en"],
    },
}
MAX_AGE_HOURS = 12
MIN_ITEMS = 8  # 그룹당 이보다 적게 모이면 백업 피드 사용
_UA = {"User-Agent": "Mozilla/5.0 (news-bot)"}


def _fetch(url: str):
    try:
        r = requests.get(url, headers=_UA, timeout=10)
        r.raise_for_status()
        entries = feedparser.parse(r.content).entries
    except Exception as e:
        log.warning(f"피드 실패, 건너뜀: {url} ({e})")
        return []
    if not entries:
        log.warning(f"피드에 기사가 없음, 건너뜀: {url}")
    cutoff = time.time() - MAX_AGE_HOURS * 3600
    items = []
    for e in entries:
        ts = e.get("published_parsed") or e.get("updated_parsed")
        if ts and calendar.timegm(ts) < cutoff:
            continue
        title = (e.get("title") or "").strip()
        if title:
            items.append({"title": title, "summary": (e.get("summary") or "")[:200]})
    return items


def _collect(group: dict):
    items, seen = [], set()

    def add(urls):
        for url in urls:
            for it in _fetch(url):
                if it["title"] not in seen:
                    seen.add(it["title"])
                    items.append(it)

    add(group["main"])
    if len(items) < MIN_ITEMS:
        log.info(f"기사 {len(items)}건뿐이라 백업 피드 사용")
        add(group["backup"])
    return items[:40]


def _summarize(domestic, overseas) -> str:
    import anthropic
    lines = ["[국내]"] + [f"- {i['title']}" for i in domestic] + ["", "[해외]"] + [f"- {i['title']}" for i in overseas]
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    msg = client.messages.create(
        model=config.CLAUDE_MODEL,
        max_tokens=1500,
        system=("너는 개인 투자자를 위한 뉴스 비서다. 주어진 헤드라인에서 한국/미국 주식, 코인, 금리, 환율, "
                "반도체, AI 산업에 영향이 큰 뉴스 5~7개만 골라 한국어로 요약한다. 각 항목은 "
                "'번호. 제목 요약 - 왜 중요한지 한 줄' 형식. 마크다운 기호(#, *, **)는 쓰지 않는다. "
                "헤드라인에 없는 사실은 지어내지 않는다."),
        messages=[{"role": "user", "content": "\n".join(lines)}],
    )
    return "".join(b.text for b in msg.content if b.type == "text").strip()


def run():
    domestic = _collect(FEEDS["국내"])
    overseas = _collect(FEEDS["해외"])
    header = f"[뉴스 브리핑 {dt.datetime.now():%m/%d %H시}]"
    if not domestic and not overseas:
        telegram_sender.send_text(f"{header}\n모든 뉴스 피드 수집에 실패했습니다. 로그를 확인해주세요.")
        return
    try:
        body = _summarize(domestic, overseas)
    except Exception as e:
        log.error(f"Claude 요약 실패, 헤드라인만 발송: {e}")
        body = "(요약 실패 - 헤드라인만 전달)\n" + "\n".join(f"- {i['title']}" for i in (domestic[:5] + overseas[:5]))
    telegram_sender.send_text(f"{header}\n\n{body}")
    log.info(f"뉴스 발송 완료 (국내 {len(domestic)}건, 해외 {len(overseas)}건 중 요약)")


if __name__ == "__main__":
    run()
