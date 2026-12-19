import shlex
import shutil
import sys

import click
import rich_click

from susa.cli._utilities import ObjectType
from susa.core import AsyncProcess, AsyncRunner, AsyncTerminalRunner, interact


@rich_click.command(context_settings={"ignore_unknown_options": True})
@click.option("-r", "--runner", type=ObjectType(AsyncRunner), required=True)
@click.argument("command", nargs=-1, required=True, type=click.UNPROCESSED)
def run(runner: AsyncRunner, command: tuple[str, ...]) -> None:
    """Run an interactive command on a runner."""
    if sys.stdin.isatty() and isinstance(runner, AsyncTerminalRunner):
        process = runner.terminal(shlex.join(command), shutil.get_terminal_size())
    else:
        process = runner.start(shlex.join(command))

    sys.exit(_interact(process))


@rich_click.command()
@click.option("-r", "--runner", type=ObjectType(AsyncTerminalRunner), required=True)
def shell(runner: AsyncTerminalRunner) -> None:
    """Run an interactive shell on a runner."""
    process = runner.terminal(
        'exec "${SHELL:-/bin/sh}" -il', shutil.get_terminal_size()
    )
    sys.exit(_interact(process))


def _interact(process: AsyncProcess) -> int:
    interact(process.stdout, process.stdin, error=process.stderr)
    return process.wait()
