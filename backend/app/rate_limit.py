import time
from collections import defaultdict
from dataclasses import dataclass


@dataclass
class Bucket:
    tokens: float
    updated_at: float


class TokenBucketRateLimiter:
    def __init__(self, rate_per_second: int, burst: int):
        self.rate_per_second = rate_per_second
        self.burst = burst
        self._buckets: dict[str, Bucket] = defaultdict(lambda: Bucket(float(burst), time.monotonic()))

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        bucket = self._buckets[key]
        elapsed = now - bucket.updated_at
        bucket.tokens = min(self.burst, bucket.tokens + elapsed * self.rate_per_second)
        bucket.updated_at = now
        if bucket.tokens < 1:
            return False
        bucket.tokens -= 1
        return True
