"""Per-process public eval-token limiter; intentionally independent of proxy headers."""
import os
import threading
import time
from collections import deque

from fastapi import HTTPException, Request

_lock = threading.Lock()
_calls: dict[str, deque[float]] = {}


def check_eval_rate(request: Request):
    limit = max(1, int(os.getenv("EVAL_TOKEN_RATE_LIMIT", "60")))
    window = max(1, int(os.getenv("EVAL_TOKEN_RATE_WINDOW_SECONDS", "3600")))
    address = request.client.host if request.client else "unknown"
    stamp = time.monotonic()
    with _lock:
        calls = _calls.setdefault(address, deque())
        while calls and stamp - calls[0] >= window:
            calls.popleft()
        if len(calls) >= limit:
            raise HTTPException(status_code=429, detail="Evaluation token rate limit exceeded", headers={"Retry-After": str(window)})
        calls.append(stamp)
