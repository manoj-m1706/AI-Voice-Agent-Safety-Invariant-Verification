"""
VoiceGuard Bounded Async Processing Queue & Worker Pool.

Supports:
- Bounded queue backpressure
- Configurable worker concurrency
- Retry with exponential backoff
- Dead-letter queue (DLQ) handling
- Idempotent task execution
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from voiceguard.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class QueueTask:
    """Unit of work in the bounded processing queue."""

    task_id: str
    payload: Any
    attempts: int = 0
    max_retries: int = 3
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    last_error: str | None = None


class BoundedProcessingQueue:
    """In-process bounded async worker queue with retry and DLQ."""

    def __init__(
        self,
        handler: Callable[[QueueTask], Awaitable[None]],
        *,
        maxsize: int = 1000,
        worker_count: int = 4,
        max_retries: int = 3,
        base_retry_delay: float = 0.05,
    ) -> None:
        self._handler = handler
        self._queue: asyncio.Queue[QueueTask] = asyncio.Queue(maxsize=maxsize)
        self._worker_count = max(1, worker_count)
        self._max_retries = max_retries
        self._base_retry_delay = base_retry_delay
        self._workers: list[asyncio.Task[None]] = []
        self._seen_task_ids: set[str] = set()
        self._dlq: list[QueueTask] = []
        self._processed_count = 0
        self._failed_count = 0
        self._running = False

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._workers = [
            asyncio.create_task(self._worker_loop(i), name=f"vg-worker-{i}")
            for i in range(self._worker_count)
        ]

    async def stop(self, *, drain: bool = True) -> None:
        if not self._running:
            return
        if drain:
            await self._queue.join()
        self._running = False
        for w in self._workers:
            w.cancel()
        await asyncio.gather(*self._workers, return_exceptions=True)
        self._workers.clear()

    async def enqueue(self, task_id: str, payload: Any) -> bool:
        """
        Enqueue a task idempotently.
        Returns False if task_id was already accepted.
        """
        if task_id in self._seen_task_ids:
            return False
        self._seen_task_ids.add(task_id)
        task = QueueTask(
            task_id=task_id, payload=payload, max_retries=self._max_retries
        )
        await self._queue.put(task)
        return True

    async def _worker_loop(self, worker_idx: int) -> None:
        while self._running:
            try:
                task = await self._queue.get()
            except asyncio.CancelledError:
                break
            try:
                await self._process_with_retry(task)
            finally:
                self._queue.task_done()

    async def _process_with_retry(self, task: QueueTask) -> None:
        while True:
            try:
                task.attempts += 1
                await self._handler(task)
                self._processed_count += 1
                return
            except Exception as exc:
                task.last_error = str(exc)
                if task.attempts > task.max_retries:
                    self._failed_count += 1
                    self._dlq.append(task)
                    logger.error(
                        "voiceguard.worker.dlq",
                        task_id=task.task_id,
                        attempts=task.attempts,
                        error=str(exc),
                    )
                    return
                delay = self._base_retry_delay * (2 ** (task.attempts - 1))
                await asyncio.sleep(delay)

    @property
    def dlq(self) -> list[QueueTask]:
        return list(self._dlq)

    def stats(self) -> dict[str, int]:
        return {
            "queue_depth": self._queue.qsize(),
            "worker_count": self._worker_count,
            "processed": self._processed_count,
            "failed": self._failed_count,
            "dlq_depth": len(self._dlq),
        }
