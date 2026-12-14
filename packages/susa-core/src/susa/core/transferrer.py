import tempfile
from abc import ABC, abstractmethod
from pathlib import Path


class Transferrer(ABC):
    @abstractmethod
    def upload(
        self, local: Path, remote: str, timeout: float | None = None
    ) -> None: ...

    @abstractmethod
    def download(
        self, remote: str, local: Path, timeout: float | None = None
    ) -> None: ...

    def upload_bytes(
        self, data: bytes, remote: str, timeout: float | None = None
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            local = Path(directory) / "upload.bin"
            local.write_bytes(data)
            self.upload(local, remote, timeout)
