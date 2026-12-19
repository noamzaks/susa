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

from susa.container import Container
from susa.core import HOST, Serializable, Session
from susa.recipes import Recipe


@rich_click.command()
@click.option(
    "-r",
    "--recipe",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    required=True,
)
def start(recipe: Path) -> None:
    """Start a session from a recipe and open IPython with its objects."""
    with ExitStack() as stack:
        with _progress(f"Creating {recipe.stem}"):
            objects = stack.enter_context(_session(recipe))

        _ipython(objects)

        with _progress(f"Destroying {recipe.stem}"):
            stack.close()


@rich_click.command()
@click.argument("name")
def attach(name: str) -> None:
    """Open IPython with the objects of a running session."""
    session = _find_session(name)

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


def _find_session(name: str) -> Session:
    session = Session(name)
    if session.exists:
        return session

    candidates = [session for session in Session.all() if name in session.name]

    if len(candidates) == 1:
        return candidates[0]

    names = [session.name for session in Session.all()]
    raise click.BadParameter(f"Expected one of {names}, got {name}")


def _ipython(objects: Mapping[str, Serializable]) -> None:
    import IPython

    IPython.start_ipython(argv=[], user_ns=dict(objects), display_banner=False)


@contextmanager
def _session(recipe: Path) -> Generator[Mapping[str, Serializable]]:
    parsed = Recipe.read(recipe)

    with (
        Session.create(recipe.stem) as session,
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
