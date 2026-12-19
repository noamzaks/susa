import shlex
from pathlib import Path
from typing import TypeVar

import click
from click.shell_completion import CompletionItem
from typing_extensions import override

from susa.core import Runner, Session, Transferrer

T = TypeVar("T")
TransferrerPath = tuple[Transferrer, str] | Path


class SessionType(click.ParamType[Session, str]):
    name = "session"

    @override
    def convert(
        self, value: str, param: click.Parameter | None, ctx: click.Context | None
    ) -> Session:
        names = [session.name for session in Session.all()]
        if value in names:
            return Session(value)

        matching = [name for name in names if value in name]
        if len(matching) != 1:
            self.fail(f"Expected one of {names}, got {value}", param, ctx)

        return Session(matching[0])

    @override
    def shell_complete(
        self, ctx: click.Context, param: click.Parameter, incomplete: str
    ) -> list[CompletionItem]:
        names = [session.name for session in Session.all()]
        return [CompletionItem(name) for name in names if incomplete in name]


class ObjectType(click.ParamType[T, str]):
    def __init__(self, cls: type[T]) -> None:
        self.cls = cls
        self.name = cls.__name__

    @override
    def convert(
        self, value: str, param: click.Parameter | None, ctx: click.Context | None
    ) -> T:
        assert ctx is not None
        session = get_session(ctx)
        if session is None:
            raise click.UsageError("Expected --session")

        objects = self._objects(session)
        if value not in objects:
            self.fail(f"Expected one of {list(objects)}, got {value}", param, ctx)

        return objects[value]

    @override
    def shell_complete(
        self, ctx: click.Context, param: click.Parameter, incomplete: str
    ) -> list[CompletionItem]:
        session = get_session(ctx)
        if session is None:
            return []

        names = self._objects(session)
        return [CompletionItem(name) for name in names if incomplete in name]

    def _objects(self, session: Session) -> dict[str, T]:
        return {
            name: found
            for name, found in session.load().items()
            if isinstance(found, self.cls)
        }


class TransferrerPathType(click.ParamType[TransferrerPath, str]):
    name = "[TRANSFERRER:]PATH"

    @override
    def convert(
        self, value: str, param: click.Parameter | None, ctx: click.Context | None
    ) -> TransferrerPath:
        name, colon, path = value.partition(":")
        if not colon or "/" in name:
            return Path(value)

        return ObjectType(Transferrer).convert(name, param, ctx), path

    @override
    def shell_complete(
        self, ctx: click.Context, param: click.Parameter, incomplete: str
    ) -> list[CompletionItem]:
        name, colon, path = incomplete.partition(":")
        if colon and "/" not in name:
            return self._complete_remote(ctx, name, path)

        transferrers = ObjectType(Transferrer).shell_complete(ctx, param, incomplete)
        names = [CompletionItem(f"{item.value}:") for item in transferrers]
        return [*names, CompletionItem(incomplete, type="file")]

    def _complete_remote(
        self, ctx: click.Context, name: str, path: str
    ) -> list[CompletionItem]:
        session = get_session(ctx)
        if session is None:
            return []

        found = session.load().get(name)
        if not (isinstance(found, Transferrer) and isinstance(found, Runner)):
            return []

        directory = path[: path.rfind("/") + 1]
        listed = found.run(
            shlex.join(["ls", "-Ap", directory or "."]),
            timeout=2,
        )
        if listed.returncode != 0:
            return []

        paths = [directory + entry for entry in listed.stdout.decode().splitlines()]
        return [
            CompletionItem(f"{name}:{found_path}")
            for found_path in paths
            if found_path.startswith(path)
        ]


def get_session(context: click.Context) -> Session | None:
    session = context.find_root().params["session"]
    assert session is None or isinstance(session, Session)
    return session
