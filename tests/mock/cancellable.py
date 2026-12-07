#!/usr/bin/env python3
"""A thread that the scheduler's real task registry can cancel like a running logic."""

import datetime
import threading
import time
from collections.abc import Callable

from lib.scheduler import RunningTask, TaskCancelled, _TaskRegistry


class CancellableWorker:
    """Run ``func`` on a thread registered as a running logic; ``cancelled`` tells whether the cancel reached it."""

    def __init__(self, func: Callable[[], object]):
        self.cancelled = False
        self.started = threading.Event()
        self._func = func
        self._registry = _TaskRegistry()
        self._task = None
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self.started.wait(5)

    def _run(self):
        self._task = RunningTask(
            thread_ident=threading.get_ident(),
            task_type='logic',
            name='logics.test',
            started=time.monotonic(),
            started_at=datetime.datetime.now(),
        )
        self._registry.start(self._task)
        self.started.set()
        try:
            self._func()
        except TaskCancelled:
            self.cancelled = True
        finally:
            self._registry.finish(self._task.thread_ident)

    def cancel(self):
        """Request cancellation the way the admin interface does."""
        self._registry.request_cancel(self._task.thread_ident, self._task.task_id, time.monotonic())

    def join(self):
        """Wait for the thread to end."""
        self._thread.join(10)
