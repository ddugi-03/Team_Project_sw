"""Bounded retries for upstream AI generation (Python 3.10+)."""
import asyncio
import time
from collections import Counter

import httpx

from app.core.exceptions import AIResponseParseException, OllamaConnectionException
from app.core import ai_diagnostics as diag

CALL_TIMEOUT = 60.0
TOTAL_TIMEOUT = 185.0
MAX_ATTEMPTS = 3
RETRY_DELAY = 0.5


class AITimeoutException(Exception):
    def __init__(self, message="AI 응답 대기 시간을 초과했습니다. 잠시 후 다시 시도해 주세요."):
        self.message = message
        super().__init__(message)


class AIModelServerException(Exception):
    def __init__(self, upstream_status, message="AI 모델 서버가 요청을 처리하지 못했습니다."):
        self.upstream_status = upstream_status
        self.message = message
        super().__init__(message)


async def retry_ai(call, validate, *, max_attempts=MAX_ATTEMPTS, delay=RETRY_DELAY,
                   call_timeout=CALL_TIMEOUT, total_timeout=TOTAL_TIMEOUT):
    """At most three calls; type-specific retry allowances are shared across attempts."""
    if max_attempts < 1 or call_timeout <= 0 or total_timeout <= 0 or delay < 0:
        raise ValueError("Invalid AI retry limits")
    max_attempts = min(max_attempts, MAX_ATTEMPTS)
    deadline = time.monotonic() + total_timeout
    failures = Counter()
    for attempt in range(1, max_attempts + 1):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise AITimeoutException()
        started = time.monotonic()
        diag.attempt_start(attempt, max_attempts)
        try:
            raw = await asyncio.wait_for(call(), timeout=min(call_timeout, remaining))
            result = validate(raw)
            if time.monotonic() >= deadline:
                raise AITimeoutException()
            diag.attempt_end(started, http_status=200)
            return result
        except (asyncio.TimeoutError, httpx.TimeoutException, AITimeoutException) as exc:
            diag.attempt_end(started, exc, http_status=504, reason="timeout")
            if isinstance(exc, AITimeoutException):
                raise
            raise AITimeoutException() from exc
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status == 504:
                diag.attempt_end(started, exc, http_status=504, reason="upstream_timeout")
                raise AITimeoutException() from exc
            error = AIModelServerException(status)
            error.__cause__ = exc
            kind, allowance = 'server', 2 if status == 429 or 500 <= status <= 599 else 0
        except (httpx.NetworkError, httpx.RemoteProtocolError, httpx.ProxyError) as exc:
            error = OllamaConnectionException()
            error.__cause__ = exc
            kind, allowance = 'connection', 1
        except httpx.RequestError as exc:
            # Other transport errors (e.g. unsupported protocol) are not retried.
            diag.attempt_end(started, exc, http_status=502, reason="transport")
            raise OllamaConnectionException() from exc
        except AIResponseParseException as exc:
            error = exc
            kind, allowance = 'parse', 2
        except Exception as exc:
            diag.attempt_end(started, exc, http_status=500, reason="internal")
            raise
        failures[kind] += 1
        retry = attempt < max_attempts and failures[kind] <= allowance
        enough_time = deadline - time.monotonic() > delay
        diag.attempt_end(started, error, retry=retry and enough_time,
                         http_status=503 if kind == 'server' else 502, reason=kind)
        if not retry:
            raise error
        if not enough_time:
            raise AITimeoutException() from error
        await asyncio.sleep(delay)
    raise AssertionError('unreachable retry loop')


async def ai_timeout_handler(request, exc):
    from fastapi.responses import JSONResponse
    from app.schemas.idea import ErrorResponse
    return JSONResponse(status_code=504, content=ErrorResponse(
        error_code='AI_TIMEOUT', message=exc.message).model_dump())


async def ai_model_server_handler(request, exc):
    from fastapi.responses import JSONResponse
    from app.schemas.idea import ErrorResponse
    return JSONResponse(status_code=503, content=ErrorResponse(
        error_code='AI_SERVER_ERROR', message=exc.message,
        detail=f'Ollama HTTP {exc.upstream_status}').model_dump())
