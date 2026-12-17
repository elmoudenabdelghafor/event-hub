"""Async port decorators. Retry only operations safe to repeat."""
import asyncio
import random
from functools import wraps


def timeout(seconds: float):
    if seconds <= 0:
        raise ValueError("Timeout must be positive")

    def decorate(operation):
        @wraps(operation)
        async def invoke(*args, **kwargs):
            async with asyncio.timeout(seconds):
                return await operation(*args, **kwargs)
        return invoke
    return decorate


def retry(*, attempts: int, transient=(TimeoutError, ConnectionError), base_delay=0.1,
          max_delay=5.0):
    if attempts < 1 or base_delay < 0 or max_delay < 0:
        raise ValueError("Invalid retry policy")

    def decorate(operation):
        @wraps(operation)
        async def invoke(*args, **kwargs):
            delay = min(base_delay, max_delay)
            for attempt in range(attempts):
                try:
                    return await operation(*args, **kwargs)
                except transient:
                    if attempt == attempts - 1:
                        raise
                    await asyncio.sleep(random.uniform(0, delay))
                    delay = min(max_delay, delay * 2)
        return invoke
    return decorate
