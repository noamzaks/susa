from pathlib import Path

from susa.core.host import LocalHost


def state_dir() -> Path:
    result = Path(LocalHost().state_dir)
    result.mkdir(parents=True, exist_ok=True)
    return result


def sessions_dir() -> Path:
    result = state_dir() / "sessions"
    result.mkdir(exist_ok=True)
    return result


def image_dir() -> Path:
    return Path("/var/opt/machines")
