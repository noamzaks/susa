import threading
from concurrent.futures import Future
from typing import IO


class StreamEndedError(EOFError):
    def __init__(self, expected: bytes, received: bytes) -> None:
        super().__init__(f"The stream ended before {expected!r} (got {received!r})")
        self.received = received


def read_until(
    stream: IO[bytes], expected: bytes, timeout: float | None = None
) -> bytes:
    received = bytearray()
    future: Future[None] = Future()

    def read() -> None:
        try:
            while not received.endswith(expected):
                data = stream.read(1)
                if not data:
                    raise StreamEndedError(expected, bytes(received))

                received.extend(data)
        except (EOFError, OSError, ValueError) as error:
            future.set_exception(error)
            return

        future.set_result(None)

    threading.Thread(target=read, daemon=True).start()

    try:
        future.result(timeout)
    except TimeoutError:
        raise TimeoutError(
            f"{expected!r} didn't appear within {timeout} seconds "
            f"(got {bytes(received)!r})"
        ) from None

    return bytes(received)
