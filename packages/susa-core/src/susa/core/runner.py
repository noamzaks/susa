from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor
from subprocess import CompletedProcess, TimeoutExpired
from typing import IO

from typing_extensions import override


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


class AsyncRunner(Runner):
    @abstractmethod
    def start(self, command: str) -> AsyncProcess: ...

    @override
    def run(
        self, command: str, timeout: float | None = None
    ) -> CompletedProcess[bytes]:
        return self.start(command).complete(timeout)
