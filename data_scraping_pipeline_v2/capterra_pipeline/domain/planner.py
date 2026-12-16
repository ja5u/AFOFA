"""
Scheduling policy (pure logic, no I/O -> trivially unit-testable).

LeastProgressFirstPlanner
-------------------------
Always advance the categories that are furthest BEHIND.

    level = smallest `next_page` among ACTIVE categories
    due   = categories sitting at that level, in stable position order
    batch = first `batch_size` of them, each given the window
            [level, level + pages_per_window - 1]   (clipped to total_pages when known)

Consequence (exactly the requested workflow): every category reaches the same
depth before ANY category goes deeper. When the last category of a round is
done, the minimum level rises and the scan restarts from the first category.
"""
from __future__ import annotations

from .models import Category, CategoryStatus, Window


class LeastProgressFirstPlanner:
    def __init__(self, batch_size: int, pages_per_window: int):
        if batch_size < 1 or pages_per_window < 1:
            raise ValueError("batch_size and pages_per_window must be >= 1")
        self.batch_size = batch_size
        self.pages_per_window = pages_per_window

    def plan(self, categories: list[Category]) -> list[Window]:
        active = [c for c in categories if c.status is CategoryStatus.ACTIVE]
        if not active:
            return []
        level = min(c.next_page for c in active)
        due = sorted((c for c in active if c.next_page == level), key=lambda c: c.position)
        windows = []
        for c in due[: self.batch_size]:
            end = c.next_page + self.pages_per_window - 1
            if c.total_pages:
                end = min(end, c.total_pages)
            windows.append(Window(c.id, c.next_page, end))
        return windows
