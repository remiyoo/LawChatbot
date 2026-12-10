"""Small context-manager timer for elapsed wall-clock durations."""

from __future__ import annotations

from time import perf_counter
from types import TracebackType
from typing import Self


class Timer:
    """Measure elapsed time while executing a ``with`` block."""

    def __init__(self) -> None:
        self.elapsed: float | None = None
        self._started: float | None = None

    def __enter__(self) -> Self:
        self._started = perf_counter()
        return self

    def __exit__(
        self,
        _exception_type: type[BaseException] | None,
        _exception: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        del _exception_type, _exception, _traceback
        if self._started is None:
            raise RuntimeError("Timer was not started.")
        self.elapsed = perf_counter() - self._started
