"""scheduler_main.py 감시.

scheduler_main.py는 죽으면 스스로 살아날 수 없으므로, 이 스크립트를
Windows 작업 스케줄러로 5분마다 따로 실행한다 (README 참고).

- heartbeat가 3분 넘게 멈췄고 프로세스도 죽었음 -> 텔레그램 경고 + 자동 재시작
- 프로세스는 살아있는데 heartbeat만 멈춤(멈춰버린 상태) -> 경고만
  (매매 도중 강제 종료는 위험할 수 있어 사람이 직접 확인)
"""
import os
import subprocess
import sys
import heartbeat
import logging_setup
import telegram_sender

log = logging_setup.get_logger("watchdog")

STALE_THRESHOLD_SEC = 180  # 메인은 20초마다 heartbeat를 남긴다
_ROOT = os.path.dirname(os.path.abspath(__file__))
PID_FILE = os.path.join(_ROOT, "scheduler.pid")
MAIN_SCRIPT = os.path.join(_ROOT, "scheduler_main.py")


def _read_pid():
    try:
        with open(PID_FILE, encoding="utf-8") as f:
            return int(f.read().strip())
    except (FileNotFoundError, ValueError):
        return None


def _is_process_alive(pid: int) -> bool:
    try:
        import psutil
        return psutil.pid_exists(pid)
    except ImportError:
        try:
            out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True)
            return str(pid) in out.stdout
        except Exception:
            return True  # 확인할 방법이 없으면 중복 실행을 막기 위해 살아있다고 가정


def _alert(text: str):
    log.error(text)
    telegram_sender.send_text(text)


def _restart():
    log.info("scheduler_main.py 재시작")
    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "DETACHED_PROCESS", 0)
    subprocess.Popen([sys.executable, MAIN_SCRIPT], cwd=_ROOT, **kwargs)


def check_once():
    age = heartbeat.last_beat_age_sec()
    if age is None:
        log.info("heartbeat 기록 없음 - scheduler_main.py를 먼저 한 번 수동으로 실행해주세요.")
        return
    if age <= STALE_THRESHOLD_SEC:
        return
    pid = _read_pid()
    if pid and _is_process_alive(pid):
        _alert(f"[경고] 자동매매/뉴스봇이 응답이 없습니다 (마지막 신호 {age / 60:.1f}분 전).\n"
               f"프로세스(PID {pid})는 켜져 있지만 멈춘 것으로 보입니다. 직접 확인해주세요.")
    else:
        _alert(f"[경고] 자동매매/뉴스봇이 꺼져 있습니다 (마지막 신호 {age / 60:.1f}분 전). 자동으로 재시작합니다.")
        _restart()


if __name__ == "__main__":
    check_once()
