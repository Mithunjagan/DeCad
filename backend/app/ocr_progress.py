"""Best-effort progress snapshots for one digital recognition request."""
from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic


_observer = ContextVar('ocr_progress', default=None)


def emit(phase, *, stage='wiring', flush=False, **counts):
    observer = _observer.get()
    if observer is not None:
        observer(phase, stage, flush, counts)


@contextmanager
def track(write_status, info):
    progress = {}
    last_stage = None
    last_write = float('-inf')

    def observe(phase, stage, flush, counts):
        nonlocal last_stage, last_write
        now = monotonic()
        first_counts = counts.keys() - progress.keys()
        progress.update(phase=phase, **counts)
        milestone = (phase, stage)
        if milestone == last_stage and not first_counts and now - last_write < 0.75 and not flush:
            return
        last_stage, last_write = milestone, now
        try:
            write_status({**info, 'state': 'running', 'stage': stage, 'progress': dict(progress)})
        except OSError:
            # A temporary status-file failure must not interrupt recognition.
            pass

    token = _observer.set(observe)
    try:
        yield progress
    finally:
        _observer.reset(token)
