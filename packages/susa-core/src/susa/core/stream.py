import io
import os
import sys
import termios
import threading
import tty
from collections.abc import Callable
from concurrent.futures import Future
from typing import IO


class StreamEndedError(EOFError):
    def __init__(self, expected: bytes, received: bytes) -> None:
        super().__init__(f"The stream ended before {expected!r} (got {received!r})")
        self.expected = expected
        self.received = received


class StreamTimeoutError(TimeoutError):
    def __init__(self, expected: bytes, received: bytes, timeout: float) -> None:
        super().__init__(
            f"{expected!r} didn't appear within {timeout} seconds (got {received!r})"
        )
        self.expected = expected
        self.received = received


def read_until(
    stream: IO[bytes], expected: bytes, timeout: float | None = None
) -> bytes:
    received = bytearray()

    def receive(data: bytes) -> bool:
        received.extend(data)
        return received.endswith(expected)

    try:
        _read_in_thread(stream, receive).result(timeout)
    except TimeoutError as error:
        assert timeout is not None
        raise StreamTimeoutError(expected, bytes(received), timeout) from error

    if not received.endswith(expected):
        raise StreamEndedError(expected, bytes(received))

    return bytes(received)


def interact(stream: IO[bytes], escape: bytes = b"\x1d") -> None:
    assert sys.stdin.isatty()

    finish = threading.Event()

    def show(data: bytes) -> bool:
        if finish.is_set():
            return True

        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
        return False

    showing = _read_in_thread(stream, show)

    attributes = termios.tcgetattr(sys.stdin)
    tty.setraw(sys.stdin)
    try:
        while True:
            typed = os.read(sys.stdin.fileno(), io.DEFAULT_BUFFER_SIZE)
            if showing.done():
                showing.result()
                break

            before_escape, escape_typed, _ = typed.partition(escape)
            stream.write(before_escape)
            if not typed or escape_typed:
                finish.set()
                break
    finally:
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, attributes)


def _read_in_thread(stream: IO[bytes], handle: Callable[[bytes], bool]) -> Future[None]:
    future: Future[None] = Future()

    def read() -> None:
        try:
            data = stream.read(1)
            while data and not handle(data):
                data = stream.read(1)
        except (OSError, ValueError) as error:
            future.set_exception(error)
            return

        future.set_result(None)

    threading.Thread(target=read, daemon=True).start()
    return future
