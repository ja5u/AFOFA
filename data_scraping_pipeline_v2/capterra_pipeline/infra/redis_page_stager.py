"""Durable Redis staging for page-sized PostgreSQL writes.

Staged payloads have no TTL. Configure Redis persistence (AOF or durable RDB
snapshots) and a persistent volume so pending pages survive Redis restarts.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass


_INDEX = "capterra:page-staging:v1:pending"
_PREFIX = "capterra:page-staging:v1:attempt:"
_LOCK_PREFIX = "capterra:page-staging:v1:claim:"


@dataclass(frozen=True)
class StagedPage:
    key: str
    token: str
    payload: dict


class RedisPageStager:
    def __init__(self, url: str, client=None, lease_seconds: int = 300):
        if client is None:
            try:
                from redis import Redis
            except ImportError as exc:
                raise RuntimeError("Redis page staging requires the redis Python package") from exc
            client = Redis.from_url(url, decode_responses=True)
        self.client = client
        self.lease_seconds = max(30, int(lease_seconds))

    @staticmethod
    def _key(attempt_id) -> str:
        return f"{_PREFIX}{attempt_id}"

    def stage(self, payload: dict) -> StagedPage:
        """Persist a page and claim it for the current worker atomically."""
        key = self._key(payload["attempt_id"])
        lock_key = _LOCK_PREFIX + str(payload["attempt_id"])
        token = uuid.uuid4().hex
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        with self.client.pipeline(transaction=True) as pipe:
            pipe.set(key, encoded, nx=True)
            pipe.sadd(_INDEX, key)
            pipe.set(lock_key, token, nx=True, ex=self.lease_seconds)
            stored, _, claimed = pipe.execute()
        if not claimed:
            raise RuntimeError(f"Staged page {payload['attempt_id']} is already being committed")
        if not stored:
            existing = self.client.get(key)
            if existing != encoded:
                self.release(StagedPage(key, token, payload))
                raise RuntimeError(f"Conflicting staged payload for attempt {payload['attempt_id']}")
        return StagedPage(key, token, payload)

    def claim_pending(self) -> StagedPage | None:
        for key in sorted(self.client.smembers(_INDEX)):
            token = uuid.uuid4().hex
            attempt_id = key.removeprefix(_PREFIX)
            if not self.client.set(_LOCK_PREFIX + attempt_id, token,
                                   nx=True, ex=self.lease_seconds):
                continue
            encoded = self.client.get(key)
            if encoded is None:
                self.client.srem(_INDEX, key)
                self.release(StagedPage(key, token, {}))
                continue
            try:
                payload = json.loads(encoded)
            except (TypeError, json.JSONDecodeError):
                self.release(StagedPage(key, token, {}))
                raise RuntimeError(f"Invalid staged page payload at {key}")
            return StagedPage(key, token, payload)
        return None

    def has_attempt(self, attempt_id) -> bool:
        return bool(self.client.exists(self._key(attempt_id)))

    def acknowledge(self, staged: StagedPage) -> None:
        """Delete only after PostgreSQL commit and only for this lease owner."""
        script = """
        if redis.call('GET', KEYS[2]) == ARGV[1] then
            redis.call('DEL', KEYS[1], KEYS[2])
            redis.call('SREM', KEYS[3], KEYS[1])
            return 1
        end
        return 0
        """
        attempt_id = staged.payload.get("attempt_id") or staged.key.removeprefix(_PREFIX)
        removed = self.client.eval(script, 3, staged.key,
                                   _LOCK_PREFIX + str(attempt_id), _INDEX, staged.token)
        if not removed:
            raise RuntimeError(f"Lost Redis staging lease for attempt {attempt_id}; payload retained")

    def release(self, staged: StagedPage) -> None:
        script = """
        if redis.call('GET', KEYS[1]) == ARGV[1] then
            return redis.call('DEL', KEYS[1])
        end
        return 0
        """
        attempt_id = staged.payload.get("attempt_id") or staged.key.removeprefix(_PREFIX)
        self.client.eval(script, 1, _LOCK_PREFIX + str(attempt_id), staged.token)
