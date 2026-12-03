"""로컬 보유 포지션 + 당일 실현손익 기록 (positions.json)."""
import datetime as dt
import store

_FILE = "positions.json"


def _load():
    return store.load(_FILE, {"positions": {}, "daily": {"date": "", "realized_krw": 0.0}})


def all_positions() -> dict:
    return _load()["positions"]


def get(key: str):
    return _load()["positions"].get(key)


def upsert(key: str, pos: dict):
    data = _load()
    data["positions"][key] = pos
    store.save(_FILE, data)


def remove(key: str):
    data = _load()
    data["positions"].pop(key, None)
    store.save(_FILE, data)


def add_realized(pnl_krw: float):
    data = _load()
    today = dt.date.today().isoformat()
    if data["daily"]["date"] != today:
        data["daily"] = {"date": today, "realized_krw": 0.0}
    data["daily"]["realized_krw"] += pnl_krw
    store.save(_FILE, data)


def today_realized_krw() -> float:
    daily = _load()["daily"]
    return daily["realized_krw"] if daily["date"] == dt.date.today().isoformat() else 0.0
