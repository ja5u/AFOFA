"""
Dispatcher = how work gets scheduled. Two interchangeable implementations:

  * InlineDispatcher  - in-process FIFO queue (no Redis/Celery needed; used by tests + `run`)
  * CeleryDispatcher  - lives in tasks.py

The orchestrator depends only on the `Dispatcher` protocol (dependency inversion).
"""
from __future__ import annotations

import logging
import time
from collections import deque
from typing import Protocol

from ..domain.errors import BlockedError, TransientFetchError


log = logging.getLogger("pipeline")


class Dispatcher(Protocol):
    def enqueue_tick(self) -> None: ...
    def enqueue_listing(self, item_id: int) -> None: ...
    def enqueue_product(self, category_id: int, product_id: str) -> None: ...


class InlineDispatcher:
    def __init__(self, max_retries: int = 3, backoff_base: float = 0.0, *, stop_on_block: bool = False):
        self.queue: deque = deque()
        self.orch = None
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self.stop_on_block = stop_on_block

    def bind(self, orchestrator) -> None:
        self.orch = orchestrator

    def enqueue_tick(self) -> None:
        self.queue.append(("tick", (), 0))

    def enqueue_listing(self, item_id: int) -> None:
        self.queue.append(("listing", (item_id,), 0))

    def enqueue_product(self, category_id: int, product_id: str) -> None:
        self.queue.append(("product", (category_id, product_id), 0))

    def drain(self) -> int:
        steps = 0
        while self.queue:
            kind, args, attempt = self.queue.popleft()
            steps += 1
            try:
                {"tick": self.orch.tick, "listing": self.orch.run_listing,
                 "product": self.orch.run_product}[kind](*args)
            except TransientFetchError as e:
                if self.stop_on_block and isinstance(e, BlockedError):
                    raise
                if attempt < self.max_retries:
                    delay = self.backoff_base * 2 ** attempt
                    log.warning("Retrying %s in %g seconds (retry %d/%d). %s",
                                kind, delay, attempt + 1, self.max_retries, e)
                    if delay:
                        time.sleep(delay)
                    self.queue.append((kind, args, attempt + 1))
                else:
                    self._give_up(kind, args, str(e))
            except Exception as e:                                   # permanent / unexpected
                self._give_up(kind, args, f"{type(e).__name__}: {e}")
        return steps

    def _give_up(self, kind, args, reason) -> None:
        if kind == "listing":
            self.orch.fail_listing(args[0], reason)
        elif kind == "product":
            self.orch.fail_product(args[0], args[1], reason)
        else:
            raise RuntimeError(reason)
