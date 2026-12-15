import os
from pathlib import Path


def state_dir() -> Path:
    state = os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state"
    result = Path(state) / "susa"
    result.mkdir(parents=True, exist_ok=True)
    return result


def sessions_dir() -> Path:
    result = state_dir() / "sessions"
    result.mkdir(exist_ok=True)
    return result
