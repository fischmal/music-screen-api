"""Optional per-task timings. No background work, network or persistent state."""
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from itertools import count
import logging
import time

LOG = logging.getLogger(__name__)
enabled = False
_active = ContextVar("performance_sample", default=None)
_ids = count(1)


def field(name, value):
    sample = _active.get()
    if sample is not None:
        sample[name] = value


def stage(name):
    sample = _active.get()
    return _stage(sample, name) if sample is not None else nullcontext()


@contextmanager
def _stage(sample, name):
    start = time.perf_counter()
    try:
        yield
    finally:
        sample[name] = sample.get(name, 0.0) + (time.perf_counter() - start) * 1000


def measure(trigger):
    return _measure(trigger) if enabled else nullcontext()


@contextmanager
def _measure(trigger):
    parent = _active.get()
    background = trigger in ("radio_lookup", "music_lookup", "prefetch")
    sample = {"id": next(_ids), "trigger": trigger}
    if background and parent:
        sample["parent"] = parent["id"]
    token = _active.set(sample)
    start = time.perf_counter()
    try:
        yield
    except BaseException as error:
        sample["error"] = type(error).__name__
        raise
    finally:
        _active.reset(token)
        if background or "display_ms" in sample or "error" in sample:
            sample["total_ms"] = (time.perf_counter() - start) * 1000
            if "display_ms" in sample:
                sample["ui_ms"] = max(0, sample["display_ms"] - sample.get("resize_ms", 0))
            LOG.info("PERF %s", " ".join(
                f"{key}={value:.1f}" if isinstance(value, float) else f"{key}={value}"
                for key, value in sample.items()))
