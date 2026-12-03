"""콘솔 + logs/trading.log 동시 기록 (5MB x 5개 자동 롤오버)."""
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
import config

_configured = False


def _configure():
    global _configured
    if _configured:
        return
    log_dir = os.path.join(config.PROJECT_ROOT, "logs")
    os.makedirs(log_dir, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)

    fh = RotatingFileHandler(os.path.join(log_dir, "trading.log"),
                             maxBytes=5_000_000, backupCount=5, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)

    # pythonw로 실행하면 콘솔이 없어서 sys.stdout이 None
    if sys.stdout is not None:
        try:
            sys.stdout.reconfigure(errors="replace")  # cp949 콘솔 이모지 출력 오류 방지
        except Exception:
            pass
        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(fmt)
        root.addHandler(sh)

    for noisy in ("urllib3", "apscheduler", "httpx"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    _configured = True


def get_logger(name: str) -> logging.Logger:
    _configure()
    return logging.getLogger(name)
