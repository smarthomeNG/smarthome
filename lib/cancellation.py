#!/usr/bin/env python3
"""
Delivery of asynchronous exceptions to threads, held back while a thread is in a protected section.

An exception raised from another thread lands at an arbitrary bytecode boundary, also between acquiring a lock
and the ``try`` that releases it. Code owning a resource that must not be left behind protects its section with
:func:`shield` (or the :func:`hold`/:func:`resume` pair, where acquire and release are separate methods); a
cancellation requested meanwhile is raised when the outermost section ends.
"""

import contextlib
import ctypes
import threading
from collections.abc import Iterator

_lock = threading.Lock()
_depth: dict[int, int] = {}  # thread ident -> number of nested protected sections
_pending: dict[int, type[BaseException]] = {}  # thread ident -> exception held back until its sections end


def _set_async_exc(thread_ident: int, exc: type[BaseException] | None) -> None:
    """
    Raise ``exc`` in thread ``thread_ident`` at its next bytecode boundary; None clears a pending one.

    A thread blocked in a C call (sleep, lock, socket, ...) gets the exception only when that call returns.
    """
    ctypes.pythonapi.PyThreadState_SetAsyncExc(
        ctypes.c_ulong(thread_ident), None if exc is None else ctypes.py_object(exc)
    )


def raise_in(thread_ident: int, exc: type[BaseException]) -> None:
    """Raise ``exc`` in thread ``thread_ident``, deferred while that thread is in a protected section."""
    with _lock:
        if _depth.get(thread_ident):
            _pending[thread_ident] = exc
        else:
            _set_async_exc(thread_ident, exc)


def withdraw(thread_ident: int) -> None:
    """
    Drop everything outstanding for thread ``thread_ident``: undelivered exceptions and open sections.

    To be called by that thread when its task ends, so nothing carries over to its next one.
    """
    with _lock:
        _depth.pop(thread_ident, None)
        _pending.pop(thread_ident, None)
        _set_async_exc(thread_ident, None)


def hold() -> None:
    """Open a protected section on the calling thread; pair every call with :func:`resume`."""
    ident = threading.get_ident()
    with _lock:
        _depth[ident] = _depth.get(ident, 0) + 1


def resume() -> None:
    """
    Close the calling thread's innermost protected section.

    :raises BaseException: the exception deferred by :func:`raise_in`, once the outermost section is closed
    """
    ident = threading.get_ident()
    with _lock:
        depth = _depth.get(ident, 0) - 1
        if depth > 0:
            _depth[ident] = depth
            return
        _depth.pop(ident, None)
        exc = _pending.pop(ident, None)
    if exc is not None:
        raise exc


@contextlib.contextmanager
def shield() -> Iterator[None]:
    """Run a block as a protected section."""
    hold()
    try:
        yield
    finally:
        resume()
