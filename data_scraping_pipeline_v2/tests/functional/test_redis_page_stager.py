import json

import pytest

from capterra_pipeline.domain.models import ProductCard
from capterra_pipeline.infra.redis_page_stager import RedisPageStager, StagedPage
from capterra_pipeline.services.category_page import collect_page


class FakePipeline:
    def __init__(self, client):
        self.client = client
        self.commands = []

    def set(self, *args, **kwargs):
        self.commands.append(("set", args, kwargs))
        return self

    def sadd(self, *args):
        self.commands.append(("sadd", args, {}))
        return self

    def execute(self):
        return [getattr(self.client, name)(*args, **kwargs)
                for name, args, kwargs in self.commands]

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class FakeRedis:
    def __init__(self):
        self.values = {}
        self.sets = {}

    def pipeline(self, transaction=True):
        return FakePipeline(self)

    def set(self, key, value, nx=False, ex=None):
        if nx and key in self.values:
            return None
        self.values[key] = value
        return True

    def get(self, key):
        return self.values.get(key)

    def sadd(self, key, value):
        self.sets.setdefault(key, set()).add(value)
        return 1

    def smembers(self, key):
        return set(self.sets.get(key, set()))

    def srem(self, key, value):
        self.sets.get(key, set()).discard(value)
        return 1

    def exists(self, key):
        return int(key in self.values)

    def eval(self, script, numkeys, *args):
        if numkeys == 3:
            page_key, lock_key, index_key, token = args
            if self.values.get(lock_key) != token:
                return 0
            self.values.pop(page_key, None)
            self.values.pop(lock_key, None)
            self.srem(index_key, page_key)
            return 1
        lock_key, token = args
        if self.values.get(lock_key) != token:
            return 0
        self.values.pop(lock_key, None)
        return 1


def test_staged_page_survives_until_ack_after_commit():
    client = FakeRedis()
    stager = RedisPageStager("unused", client=client)
    payload = {"attempt_id": 41, "records": {"101": {"identity": {"product_id": "101"}}}}

    staged = stager.stage(payload)
    assert stager.has_attempt(41)
    assert json.loads(client.get(staged.key)) == payload
    assert client.values["capterra:page-staging:v1:claim:41"] == staged.token

    stager.release(staged)
    replay = stager.claim_pending()
    assert replay is not None and replay.payload == payload
    stager.acknowledge(replay)

    assert not stager.has_attempt(41)
    assert not client.smembers("capterra:page-staging:v1:pending")


class PageRepo:
    def __init__(self, fail_commit=False):
        self.fail_commit = fail_commit
        self.events = []

    def page_history(self, *_args, **_kwargs):
        return []

    def start_page_attempt(self, *_args, **_kwargs):
        return 9

    def saved_ids(self, *_args):
        return set()

    def previous_page_ids(self, *_args):
        return set()

    def get_product(self, *_args):
        return None

    def finish_page_attempt(self, *args, **kwargs):
        self.events.append("postgres_commit")
        if self.fail_commit:
            raise RuntimeError("database unavailable")
        self.saved = (args, kwargs)


class PageStager:
    def __init__(self):
        self.events = []
        self.payload = None

    def stage(self, payload):
        self.events.append("redis_stage")
        self.payload = payload
        return StagedPage("page", "lease", payload)

    def acknowledge(self, _staged):
        self.events.append("redis_ack")
        self.payload = None

    def release(self, _staged):
        self.events.append("redis_release")


def page_fetch(_url, _page, _saved):
    card = ProductCard("101", "demo", "Demo", "https://example.test/demo", 1)
    record = {"identity": {"product_id": "101", "name": "Demo"}}
    return [card], 1, {"records": [record], "error": None}


def test_postgres_path_stages_page_before_database_and_acknowledges_after():
    repo, stager = PageRepo(), PageStager()
    repo.events = stager.events
    category = type("CategoryStub", (), {"id": 2, "slug": "demo", "url": "https://example.test"})()

    assert collect_page(repo, None, category, 1, page_fetch, stager=stager) == (1, True)

    assert stager.events == ["redis_stage", "postgres_commit", "redis_ack"]
    assert repo.saved[0][4] == {"101": None}


def test_database_failure_keeps_staged_batch_for_replay():
    repo, stager = PageRepo(fail_commit=True), PageStager()
    repo.events = stager.events
    category = type("CategoryStub", (), {"id": 2, "slug": "demo", "url": "https://example.test"})()

    with pytest.raises(RuntimeError, match="database unavailable"):
        collect_page(repo, None, category, 1, page_fetch, stager=stager)

    assert stager.events == ["redis_stage", "postgres_commit", "redis_release"]
    assert stager.payload["attempt_id"] == 9
    assert stager.payload["valid_product_ids"] == ["101"]
