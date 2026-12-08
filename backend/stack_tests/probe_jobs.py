import json
import os
import sys

from redis import Redis

REMEMBER_SECONDS = 60


def record(key: str) -> None:
    redis = Redis.from_url(os.environ["REDIS_URL"])
    redis.set(
        key,
        json.dumps({"pid": os.getpid(), "argv": sys.argv[:1]}),
        ex=REMEMBER_SECONDS,
    )
    redis.close()


def explode(key: str) -> None:
    raise ValueError(key)
