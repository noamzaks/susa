import io
import os
from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor
from subprocess import CalledProcessError, CompletedProcess, TimeoutExpired
from typing import IO, BinaryIO

from typing_extensions import Buffer, override

from susa.core.stream import StreamEndedError, read_until


class RunnerError(Exception):
    def __init__(self, command: str) -> None:
        super().__init__(f"Could not run {command!r}")
        self.command = command


class Runner(ABC):
    @abstractmethod
    def run(
        self, command: str, timeout: float | None = None
    ) -> CompletedProcess[bytes]: ...

    def check(self, command: str, timeout: float | None = None) -> bytes:
        r = self.run(command, timeout)
        r.check_returncode()
        return r.stdout


class AsyncProcess(ABC):
    @property
    @abstractmethod
    def command(self) -> str: ...

    @property
    @abstractmethod
    def stdin(self) -> IO[bytes]: ...

    @property
    @abstractmethod
    def stdout(self) -> IO[bytes]: ...

    @property
    @abstractmethod
    def stderr(self) -> IO[bytes]: ...

    @abstractmethod
    def poll(self) -> int | None: ...

    @abstractmethod
    def wait(self, timeout: float | None = None) -> int: ...

    @abstractmethod
    def kill(self) -> None: ...

    def complete(self, timeout: float | None = None) -> CompletedProcess[bytes]:
        self.stdin.close()

        with self.stdout, self.stderr, ThreadPoolExecutor(max_workers=2) as executor:
            stdout = executor.submit(self.stdout.read)
            stderr = executor.submit(self.stderr.read)

            try:
                returncode = self.wait(timeout)
            except TimeoutExpired:
                self.kill()
                self.wait()
                raise

            return CompletedProcess(
                self.command, returncode, stdout.result(), stderr.result()
            )

    def kill_and_complete(self) -> CompletedProcess[bytes]:
        self.kill()
        return self.complete()


def process_wait_until(
    process: AsyncProcess, expected: bytes, timeout: float | None = None
) -> bytes:
    try:
        return read_until(process.stdout, expected, timeout)
    except StreamEndedError as error:
        stderr = process.stderr.read()
        raise CalledProcessError(
            process.wait(), process.command, error.received, stderr
        ) from error


class AsyncRunner(Runner):
    @abstractmethod
    def start(self, command: str) -> AsyncProcess: ...

    @override
    def run(
        self, command: str, timeout: float | None = None
    ) -> CompletedProcess[bytes]:
        return self.start(command).complete(timeout)


class AsyncTerminalRunner(AsyncRunner):
    @abstractmethod
    def terminal(
        self, command: str, size: os.terminal_size | None = None
    ) -> AsyncProcess: ...


class ProcessIO(io.RawIOBase, BinaryIO):
    def __init__(self, process: AsyncProcess) -> None:
        self._process = process

    @override
    def readable(self) -> bool:
        return True

    @override
    def writable(self) -> bool:
        return True

    @override
    def fileno(self) -> int:
        return self._process.stdout.fileno()

    @override
    def readinto(self, buffer: Buffer) -> int:
        view = memoryview(buffer).cast("B")
        data = self._process.stdout.read(len(view))
        view[: len(data)] = data
        return len(data)

    @override
    def write(self, data: Buffer) -> int:
        written = self._process.stdin.write(data)
        self._process.stdin.flush()
        return written

    @override
    def close(self) -> None:
        if self.closed:
            return

        self._process.kill_and_complete()
        super().close()
