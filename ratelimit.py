"""API 호출 속도 제한 + 재시도.

주의: 주문(POST)은 서버 오류(5xx)나 타임아웃에 재시도하면 같은 주문이 두 번
나갈 수 있으므로 retry_server_errors=False로 호출한다. 429(요청 거부)는
주문이 접수되지 않은 것이라 재시도해도 안전하다.
"""
import threading
import time
import requests


class RateLimiter:
    def __init__(self, per_sec: float):
        self._interval = 1.0 / per_sec
        self._lock = threading.Lock()
        self._next = 0.0

    def wait(self):
        with self._lock:
            now = time.monotonic()
            if now < self._next:
                time.sleep(self._next - now)
                now = self._next
            self._next = now + self._interval


def request_with_retry(limiter: RateLimiter, method: str, url: str, headers_fn=None,
                       retries: int = 3, retry_server_errors: bool = True, **kwargs) -> requests.Response:
    """headers_fn은 매 시도마다 새로 호출된다 (Upbit처럼 nonce가 매번 달라야 하는 인증용)."""
    for attempt in range(retries + 1):
        limiter.wait()
        if headers_fn:
            kwargs["headers"] = headers_fn()
        try:
            r = requests.request(method, url, timeout=10, **kwargs)
        except requests.RequestException:
            if not retry_server_errors or attempt == retries:
                raise
            time.sleep(2 ** attempt)
            continue
        retryable = r.status_code == 429 or (retry_server_errors and r.status_code >= 500)
        if retryable and attempt < retries:
            time.sleep(2 ** attempt)
            continue
        return r
    return r
