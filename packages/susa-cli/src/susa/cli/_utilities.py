from typing import TypeVar

import click
from click.shell_completion import CompletionItem
from typing_extensions import override

from susa.core import Session

T = TypeVar("T")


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


def get_session(context: click.Context) -> Session | None:
    session = context.find_root().params["session"]
    assert session is None or isinstance(session, Session)
    return session
