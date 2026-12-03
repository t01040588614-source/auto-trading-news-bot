"""메인 루프가 살아있다는 신호를 파일에 남긴다 (watchdog.py가 확인)."""
import json
import os
import time
import config

_HEARTBEAT_FILE = os.path.join(config.PROJECT_ROOT, "heartbeat.json")


def beat():
    tmp = _HEARTBEAT_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"last_beat": time.time()}, f)
    os.replace(tmp, _HEARTBEAT_FILE)


def last_beat_age_sec():
    try:
        with open(_HEARTBEAT_FILE, encoding="utf-8") as f:
            return time.time() - json.load(f)["last_beat"]
    except (FileNotFoundError, ValueError, KeyError):
        return None
