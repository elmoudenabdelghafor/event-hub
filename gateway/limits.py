"""Atomic fixed windows, keyed only by server-resolved identities."""
import os
from functools import lru_cache
from fastapi import HTTPException
from redis.asyncio import Redis
from redis.exceptions import RedisError

INCREMENT = """
local n = redis.call('INCRBY', KEYS[1], ARGV[1])
if n == tonumber(ARGV[1]) then redis.call('EXPIRE', KEYS[1], ARGV[2]) end
return n
"""


@lru_cache
def client():
    return Redis.from_url(os.environ["REDIS_URL"], socket_timeout=1, socket_connect_timeout=1)


async def limit(scope, name, maximum, seconds=60, units=1):
    if not os.getenv("REDIS_URL"):
        return
    try:
        count = await client().eval(INCREMENT, 1, f"limit:{name}:{scope}", units, seconds)
    except RedisError as exc:
        raise HTTPException(503, "Quota service unavailable") from exc
    if count > maximum:
        raise HTTPException(429, "Request limit reached", headers={"Retry-After": str(seconds)})
