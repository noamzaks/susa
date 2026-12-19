import logging

import click
import rich_click
from rich.console import Console
from rich.logging import RichHandler

from susa.cli._utilities import SessionType
from susa.cli.run import run, shell
from susa.cli.sessions import attach, ps, start
from susa.core import Session


@rich_click.group(commands=[start, attach, ps, run, shell])
@click.option("-s", "--session", type=SessionType(), envvar="SUSA_SESSION")
def main(session: Session | None) -> None:
    """Run and manage SUSA sessions in containers from recipes."""
    handler = RichHandler(console=Console(stderr=True), show_time=False)
    logging.basicConfig(format="%(message)s", handlers=[handler])
