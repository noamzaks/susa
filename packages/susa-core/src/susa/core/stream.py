import io
import os
import select
import sys
import termios
import threading
import tty
from collections.abc import Callable, Generator
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeoutError
from contextlib import contextmanager, nullcontext
from typing import IO, TypeVar

T = TypeVar("T")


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


def read_all(stream: IO[bytes]) -> Future[bytes]:
    def read() -> bytes:
        with stream:
            return stream.read()

    return _run_in_thread(read)


def read_available(stream: IO[bytes]) -> bytes:
    os.set_blocking(stream.fileno(), False)
    return stream.read() or b""


def read_until(
    stream: IO[bytes], expected: bytes, timeout: float | None = None
) -> bytes:
    received = bytearray()

    def read() -> None:
        while not received.endswith(expected) and (data := stream.read(1)):
            received.extend(data)

    try:
        _run_in_thread(read).result(timeout)
    except FutureTimeoutError as error:
        assert timeout is not None
        raise StreamTimeoutError(expected, bytes(received), timeout) from error

    if not received.endswith(expected):
        raise StreamEndedError(expected, bytes(received))

    return bytes(received)


def interact(
    output: IO[bytes],
    input: IO[bytes],
    error: IO[bytes] | None = None,
    escape: bytes | None = b"\x1d",
) -> None:
    is_terminal = sys.stdin.isatty()
    finished_fd = os.eventfd(0)

    stdin_forwarder = threading.Thread(
        target=_forward_stdin,
        args=(input, escape if is_terminal else None, finished_fd),
    )
    stdout_forwarder = threading.Thread(
        target=_forward, args=(output, sys.stdout.buffer, finished_fd)
    )

    forwarders = [stdin_forwarder, stdout_forwarder]
    if error is not None:
        stderr_forwarder = threading.Thread(
            target=_forward, args=(error, sys.stderr.buffer, finished_fd)
        )
        forwarders.append(stderr_forwarder)

    with _raw_stdin() if is_terminal else nullcontext():
        for forwarder in forwarders:
            forwarder.start()

        for forwarder in forwarders:
            forwarder.join()

    os.close(finished_fd)


@contextmanager
def _raw_stdin() -> Generator[None]:
    attributes = termios.tcgetattr(sys.stdin)
    tty.setraw(sys.stdin)
    try:
        yield
    finally:
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, attributes)


def _forward(source: IO[bytes], destination: IO[bytes], finished_fd: int) -> None:
    try:
        while data := source.read(io.DEFAULT_BUFFER_SIZE):
            destination.write(data)
            destination.flush()
    finally:
        os.eventfd_write(finished_fd, 1)


def _forward_stdin(input: IO[bytes], escape: bytes | None, finished_fd: int) -> None:
    with input, open(sys.stdin.fileno(), "rb", buffering=0, closefd=False) as stdin:
        while True:
            ready, _, _ = select.select([stdin.fileno(), finished_fd], [], [])
            if finished_fd in ready:
                return

            typed = stdin.read(io.DEFAULT_BUFFER_SIZE)
            if not typed:
                return

            sent = typed if escape is None else typed.partition(escape)[0]
            try:
                input.write(sent)
                input.flush()
            except BrokenPipeError:
                return

            if sent != typed:
                return


def _run_in_thread(read: Callable[[], T]) -> Future[T]:
    future: Future[T] = Future()

    def run() -> None:
        try:
            future.set_result(read())
        except (OSError, ValueError) as error:
            future.set_exception(error)

    threading.Thread(target=run, daemon=True).start()
    return future
