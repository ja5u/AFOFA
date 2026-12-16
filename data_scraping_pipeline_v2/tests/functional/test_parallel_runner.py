import threading
from collections import Counter

from filelock import Timeout

from capterra_pipeline.config import Settings
from capterra_pipeline.services import parallel_runner


def test_runner_creates_configured_workers_and_processes_pages_concurrently(monkeypatch, tmp_path):
    worker_count = 3
    barrier = threading.Barrier(worker_count)
    guard = threading.Lock()
    active = 0
    peak = 0
    completed_fetchers = Counter()
    made_fetchers = []

    class Lock:
        def acquire(self):
            return True

        def release(self):
            pass

    class Scheduler:
        def __init__(self, settings, fetcher):
            self.lock = Lock()

        def step(self, fetcher, runner_lock_held=False):
            nonlocal active, peak
            assert runner_lock_held is True
            if completed_fetchers[fetcher] > 0:
                return False
            with guard:
                active += 1
                peak = max(peak, active)
            try:
                barrier.wait(timeout=5)
                completed_fetchers[fetcher] += 1
                return True
            finally:
                with guard:
                    active -= 1

    class Fetcher:
        def __init__(self, settings):
            self.closed = 0
            made_fetchers.append(self)

        def close(self):
            self.closed += 1

    monkeypatch.setattr(parallel_runner, "CrawlScheduler", Scheduler)
    monkeypatch.setattr(parallel_runner, "PlaywrightFetcher", Fetcher)
    settings = Settings(db_path=str(tmp_path / "state.db"), category_concurrency=worker_count)

    assert parallel_runner.run_workers(settings) is True
    assert len(made_fetchers) == worker_count
    assert all(completed_fetchers[fetcher] == 1 for fetcher in made_fetchers)
    assert peak == worker_count
    assert all(fetcher.closed >= 1 for fetcher in made_fetchers)


def test_runner_exits_if_another_process_holds_scheduler_lock(monkeypatch, tmp_path):
    class LockedScheduler:
        def __init__(self, settings, fetcher):
            self.lock = self

        def acquire(self):
            raise Timeout("already running")

    monkeypatch.setattr(parallel_runner, "CrawlScheduler", LockedScheduler)
    settings = Settings(db_path=str(tmp_path / "state.db"))

    assert parallel_runner.run_workers(settings) is False


def test_runner_stops_claiming_when_control_switch_turns_off(monkeypatch, tmp_path):
    calls = []

    class Lock:
        def acquire(self):
            pass

        def release(self):
            pass

    class Scheduler:
        def __init__(self, settings, fetcher):
            self.lock = Lock()

        def step(self, fetcher, runner_lock_held=False):
            calls.append(fetcher)
            return True

    class Fetcher:
        def __init__(self, settings):
            pass

        def close(self):
            pass

    monkeypatch.setattr(parallel_runner, "CrawlScheduler", Scheduler)
    monkeypatch.setattr(parallel_runner, "PlaywrightFetcher", Fetcher)
    settings = Settings(db_path=str(tmp_path / "state.db"), category_concurrency=2)
    enabled = iter([True, True, False, False])

    assert parallel_runner.run_workers(settings, should_run=lambda: next(enabled)) is True
    assert len(calls) == 2
