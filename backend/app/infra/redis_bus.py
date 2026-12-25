"""Redis only signals new events. The ledger owns their content and sequence."""

import logging
import secrets
import time
from contextlib import contextmanager
from threading import Event, RLock, Thread, local

log = logging.getLogger(__name__)
RELEASE = """
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('del', KEYS[1])
end
return 0
"""
RENEW = """
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('pexpire', KEYS[1], ARGV[2])
end
return 0
"""
RATE = """
local n = redis.call('incr', KEYS[1])
if n == 1 then redis.call('expire', KEYS[1], ARGV[1]) end
return n
"""


class CoordinationUnavailable(RuntimeError):
    pass


class RedisCoordinationBus:
    def __init__(self, settings):
        self.client = None
        self.errors = (OSError,)
        self._locks = [RLock() for _ in range(97)]
        self._thread = local()
        if settings.redis_url:
            import redis

            self.errors += (redis.exceptions.RedisError,)
            self.client = redis.Redis.from_url(
                settings.redis_url, socket_timeout=3, socket_connect_timeout=2
            )

    def _renew(self, stop, key, token, ttl_ms):
        while not stop.wait(ttl_ms / 3000):
            try:
                if not self.client.eval(RENEW, 1, key, token, ttl_ms):
                    log.warning("Case lease expired")
                    return
            except self.errors as exc:
                log.warning("Case lease renewal failed (%s)", type(exc).__name__)
                return

    @contextmanager
    def case_lock(self, case_id, ttl_ms=15000):
        # The service nests write transactions inside multi-step turns and judgments.
        with self._locks[hash(case_id) % len(self._locks)]:
            held = self._thread.__dict__.setdefault("held", set())
            if self.client is None or case_id in held:
                yield
                return
            key, token = f"disputeflow:lock:{case_id}", secrets.token_hex(24)
            deadline = time.monotonic() + 3
            delay = 0.025
            try:
                while not self.client.set(key, token, nx=True, px=ttl_ms):
                    if time.monotonic() >= deadline:
                        raise CoordinationUnavailable("Case busy")
                    time.sleep(delay)
                    delay = min(0.25, delay * 2)
            except self.errors as exc:
                raise CoordinationUnavailable("Case lock unavailable") from exc
            stop = Event()
            worker = Thread(
                target=self._renew, args=(stop, key, token, ttl_ms), daemon=True
            )
            worker.start()
            held.add(case_id)
            try:
                yield
            finally:
                held.remove(case_id)
                stop.set()
                worker.join(timeout=0.2)
                try:
                    self.client.eval(RELEASE, 1, key, token)
                except self.errors as exc:
                    log.warning(
                        "Case lock release failed (%s), awaiting expiry",
                        type(exc).__name__,
                    )

    def publish_case_event(self, case_id, event_id):
        if self.client is not None:
            try:
                self.client.publish(f"disputeflow:events:{case_id}", str(event_id))
            except self.errors as exc:
                log.warning(
                    "Redis notification failed (%s), SQL replay available",
                    type(exc).__name__,
                )

    def subscribe(self, case_id):
        if self.client is None:
            return None
        sub = self.client.pubsub(ignore_subscribe_messages=True)
        try:
            sub.subscribe(f"disputeflow:events:{case_id}")
            return sub
        except Exception:
            sub.close()
            raise

    def check_rate_limit(self, key, limit, window_seconds):
        if limit < 1 or window_seconds < 1:
            raise ValueError("Invalid rate limit")
        if self.client is None:
            return True
        return (
            self.client.eval(RATE, 1, f"disputeflow:rate:{key}", window_seconds)
            <= limit
        )

    def close(self):
        if self.client is not None:
            self.client.close()
