"""진입점. 뉴스 00/06/12/18/22시, 매매 N분 간격, 잔고 동기화 08:50 + 시작 시."""
import atexit
import datetime as dt
import os
from apscheduler.schedulers.blocking import BlockingScheduler
import config
import heartbeat
import logging_setup
import news_bot
import telegram_sender
import trader

log = logging_setup.get_logger("main")
PID_FILE = os.path.join(config.PROJECT_ROOT, "scheduler.pid")


def _write_pid():
    with open(PID_FILE, "w", encoding="utf-8") as f:
        f.write(str(os.getpid()))
    atexit.register(lambda: os.path.exists(PID_FILE) and os.remove(PID_FILE))


def main():
    _write_pid()
    heartbeat.beat()
    markets = [b for b in trader.BROKERS if config.market_enabled(b)]
    mode = "실제 주문" if config.ENABLE_AUTO_TRADING else "신호 알림만"
    log.info(f"시작 - 매매 대상: {markets or '없음'}, 모드: {mode}")
    telegram_sender.send_text(f"[봇 시작] 매매 대상: {', '.join(markets) or '없음(뉴스만)'} / 모드: {mode}")

    trader.sync_balances()

    now = dt.datetime.now()
    sched = BlockingScheduler(timezone="Asia/Seoul")
    sched.add_job(heartbeat.beat, "interval", seconds=20, id="heartbeat")
    sched.add_job(news_bot.run, "cron", hour="0,6,12,18,22", minute=0, id="news",
                  misfire_grace_time=900, max_instances=1)
    if markets:
        sched.add_job(trader.run_cycle, "interval", minutes=config.TRADE_INTERVAL_MINUTES, id="trade",
                      max_instances=1, coalesce=True, next_run_time=now + dt.timedelta(seconds=30))
        sched.add_job(trader.sync_balances, "cron", hour=8, minute=50, id="sync", max_instances=1)
    try:
        sched.start()
    except (KeyboardInterrupt, SystemExit):
        log.info("종료")


if __name__ == "__main__":
    main()
