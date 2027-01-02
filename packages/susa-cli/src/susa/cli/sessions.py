import json
from collections.abc import Generator, Mapping
from contextlib import ExitStack, contextmanager
from pathlib import Path

import click
import rich_click
from rich.console import Console
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeElapsedColumn,
)
from rich.table import Table

from susa.cli._utilities import get_session
from susa.container import Container
from susa.core import HOST, Serializable, Session
from susa.recipes import Recipe


@rich_click.command()
@click.argument("recipe", type=click.Path(exists=True, dir_okay=False, path_type=Path))
def start(recipe: Path) -> None:
    """Start a session from a recipe and open IPython with its objects."""
    with ExitStack() as stack:
        with _progress(f"Creating {_name(recipe)}"):
            objects = stack.enter_context(_session(recipe))

        _ipython(objects)

        with _progress(f"Destroying {_name(recipe)}"):
            stack.close()


@rich_click.command()
@click.pass_context
def attach(context: click.Context) -> None:
    """Open IPython with the objects of the session."""
    session = get_session(context)
    if session is None:
        raise click.UsageError("Expected --session")

    _ipython(session.load())


@rich_click.command()
@click.option("--json", "as_json", is_flag=True, help="Print them as JSON.")
def ps(as_json: bool) -> None:
    """List the running sessions and their objects."""
    sessions = {
        session.name: [key for key in session.keys if not key.startswith("_")]
        for session in Session.all()
    }

    if as_json:
        click.echo(json.dumps(sessions))
        return

    table = Table("Session", "Objects")
    for name, objects in sessions.items():
        table.add_row(name, ", ".join(objects))
    Console().print(table)


def _name(recipe: Path) -> str:
    return recipe.stem.removesuffix(".susa")


def _ipython(objects: Mapping[str, Serializable]) -> None:
    import IPython

    IPython.start_ipython(  # type: ignore[no-untyped-call] # pyright: ignore[reportUnknownMemberType]
        argv=[], user_ns=dict(objects), display_banner=False
    )


@contextmanager
def _session(recipe: Path) -> Generator[Mapping[str, Serializable]]:
    parsed = Recipe.read(recipe)

    with (
        Session.create(_name(recipe)) as session,
        Container() as container,
        HOST.set(container.inside),
        parsed.build() as objects,
    ):
        session.dump(objects)
        yield objects


@contextmanager
def _progress(description: str) -> Generator[None]:
    with Progress(
        SpinnerColumn(),
        TextColumn(description),
        BarColumn(bar_width=None),
        TimeElapsedColumn(),
        console=Console(stderr=True),
        expand=True,
        transient=True,
    ) as progress:
        progress.add_task(description, total=None)
        yield
