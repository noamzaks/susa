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
from susa.core import HOST, Host, Serializable, Session
from susa.recipes import Recipe


@rich_click.command()
@click.argument("recipe", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option(
    "--host",
    "host_recipe",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="A recipe with the host to use (defaults to this machine).",
)
def start(recipe: Path, host_recipe: Path | None) -> None:
    """Start a session from a recipe and open IPython with its objects."""
    with ExitStack() as stack:
        with _progress(f"Creating {_name(recipe)}"):
            objects = stack.enter_context(_session(recipe, host_recipe))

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

    IPython.start_ipython(argv=[], user_ns=dict(objects), display_banner=False)


@contextmanager
def _session(
    recipe: Path, host_recipe: Path | None
) -> Generator[Mapping[str, Serializable]]:
    parsed = Recipe.read(recipe)
    if host_recipe is not None:
        shared = parsed.provides() & Recipe.read(host_recipe).provides()
        if shared:
            raise click.UsageError(f"Both recipes define {', '.join(sorted(shared))}")

    with (
        Session.create(_name(recipe)) as session,
        _host(host_recipe) as (host, host_objects),
        HOST.set(host),
        parsed.build(existing=host_objects) as session_objects,
    ):
        objects = {**host_objects, **session_objects}
        session.dump(objects)
        yield objects


@contextmanager
def _host(
    recipe: Path | None,
) -> Generator[tuple[Host, Mapping[str, Serializable]]]:
    if recipe is None:
        yield HOST.get(), {}
        return

    with Recipe.read(recipe).build() as objects:
        hosts = [value for value in objects.values() if isinstance(value, Host)]
        if len(hosts) != 1:
            raise click.UsageError(f"Expected one host in {recipe}, got {len(hosts)}")

        yield hosts[0], objects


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
