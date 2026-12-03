"""실시간 USD/KRW 환율 (10분 캐시 -> 마지막 성공값 -> .env 기본값 순으로 폴백)."""
import time
import requests
import config
import logging_setup
import store

log = logging_setup.get_logger("fx")

_CACHE_FILE = ".fx_cache.json"
_TTL_SEC = 600
_mem = {"rate": None, "ts": 0.0}


def get_usd_krw() -> float:
    if _mem["rate"] and time.time() - _mem["ts"] < _TTL_SEC:
        return _mem["rate"]
    try:
        r = requests.get("https://open.er-api.com/v6/latest/USD", timeout=5)
        rate = float(r.json()["rates"]["KRW"])
        if not 800 < rate < 3000:
            raise ValueError(f"비정상 환율값 {rate}")
        _mem.update(rate=rate, ts=time.time())
        store.save(_CACHE_FILE, {"rate": rate, "ts": time.time()})
        return rate
    except Exception as e:
        log.warning(f"환율 조회 실패: {e}")

    cached = store.load(_CACHE_FILE, None)
    if cached:
        age_h = (time.time() - cached["ts"]) / 3600
        log.warning(f"마지막으로 조회한 환율 {cached['rate']:.1f}원 사용 ({age_h:.1f}시간 전 값)")
        return float(cached["rate"])
    log.warning(f"환율 기록도 없어 .env 기본값 {config.USD_KRW_FALLBACK}원 사용")
    return config.USD_KRW_FALLBACK
