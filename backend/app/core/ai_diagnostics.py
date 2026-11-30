"""Request-scoped AI diagnostics. Do not log prompts or outputs by default."""
import contextvars
import json
import logging
import os
import time
import uuid

logger = logging.getLogger('uvicorn.error')
_session = contextvars.ContextVar('ai_diagnostics_session', default=None)


def begin(task, model, demo, count):
    state = {'request_id': uuid.uuid4().hex, 'task': task, 'model': model,
             'mode': 'demo' if demo else 'normal', 'expected_count': count,
             'started': time.monotonic(), 'attempt': 0, 'meta': {}}
    token = _session.set(state)
    emit('request_start')
    return token


def end(token, status, error=None):
    try:
        state = _session.get()
        emit('request_end', http_status=status, error_code=error,
             total_elapsed_s=round(time.monotonic() - state['started'], 3))
    finally:
        _session.reset(token)


def attempt_start(attempt, maximum):
    state = _session.get()
    if state is not None:
        state.update(attempt=attempt, meta={})
        emit('attempt_start', max_attempts=maximum)


def record_response(data):
    state = _session.get()
    if state is None or not isinstance(data, dict):
        return
    meta = state['meta']
    for source, target in [('prompt_eval_count', 'prompt_tokens'), ('eval_count', 'output_tokens')]:
        value = data.get(source)
        if type(value) is int and value >= 0:
            meta[target] = value
    reason = data.get('done_reason')
    if isinstance(reason, str):
        meta['done_reason'] = reason if reason in ('stop', 'length', 'load', 'unload') else 'other'
    # Explicit debug opt-in; output can contain user-provided information.
    raw = data.get('response')
    if os.getenv('AI_DEBUG_RAW_RESPONSE', '').lower() in ('1', 'true', 'yes') and isinstance(raw, str):
        emit('debug_model_output', output=raw[:4096], truncated=len(raw)>4096)


def attempt_end(started, error=None, retry=False, http_status=None, reason=None):
    state = _session.get()
    if state is None:
        return
    details = dict(state['meta'])
    if error is not None:
        cause = error.__cause__
        if isinstance(cause, json.JSONDecodeError):
            details.update(parse_line=cause.lineno, parse_column=cause.colno, parse_position=cause.pos)
        details['error_type'] = type(error).__name__
    emit('attempt_end', warn=error is not None, elapsed_s=round(time.monotonic()-started, 3),
         outcome='failure' if error is not None else 'success', retry=retry,
         http_status=http_status, reason=reason, **details)


def emit(event, warn=False, **fields):
    state = _session.get()
    if state is None:
        return
    record = {k: state[k] for k in ('request_id','task','model','mode','expected_count','attempt')}
    record.update(event=event, **fields)
    # JSON escaping prevents control characters from corrupting logs.
    logger.log(logging.WARNING if warn else logging.INFO, 'AI_DIAG %s', json.dumps(record, ensure_ascii=True, separators=(',', ':')))
