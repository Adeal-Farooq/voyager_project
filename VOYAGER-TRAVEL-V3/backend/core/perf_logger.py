"""Structured performance logging for the VOYAGER backend.

Provides lightweight timing decorators and context managers
to track performance of key operations (GTFS loading, routing,
geometry building, API calls) without external dependencies.
"""
import time
import logging
from functools import wraps
from typing import Optional
import asyncio

logger = logging.getLogger("voyager.perf")


class PerfLogger:
    """Simple performance event logger with optional counters."""

    def __init__(self):
        self._timers = {}
        self._counters = {}
        self._events = []

    def start(self, name: str):
        self._timers[name] = time.time()

    def end(self, name: str, details: Optional[dict] = None):
        elapsed = time.time() - self._timers.pop(name, time.time())
        self._events.append({
            "name": name,
            "elapsed_ms": round(elapsed * 1000, 1),
            "details": details or {},
        })
        logger.info("[PERF] %s: %.1fms %s", name, elapsed * 1000,
                     f"({details})" if details else "")
        return elapsed

    def increment(self, name: str, delta: int = 1):
        self._counters[name] = self._counters.get(name, 0) + delta

    def get_events(self):
        return list(self._events)

    def get_counters(self):
        return dict(self._counters)

    def reset(self):
        self._timers.clear()
        self._events.clear()
        self._counters.clear()


perf_logger = PerfLogger()


def timed(name: Optional[str] = None):
    """Decorator that logs function execution time."""
    def decorator(func):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            label = name or func.__name__
            perf_logger.start(label)
            try:
                result = await func(*args, **kwargs)
                return result
            finally:
                perf_logger.end(label)
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            label = name or func.__name__
            perf_logger.start(label)
            try:
                result = func(*args, **kwargs)
                return result
            finally:
                perf_logger.end(label)
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper
    return decorator
