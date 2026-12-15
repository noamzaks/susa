import time


class Deadline:
    def __init__(self, timeout: float | None) -> None:
        self._timeout = timeout
        self._end = None if timeout is None else time.monotonic() + timeout

    def remaining(self) -> float | None:
        if self._end is None:
            return None

        remaining = self._end - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(f"The deadline of {self._timeout} seconds passed")

        return remaining

    def sleep(self, duration: float) -> None:
        remaining = self.remaining()
        if remaining is not None:
            duration = min(duration, remaining)

        time.sleep(duration)
