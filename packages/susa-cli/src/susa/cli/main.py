import logging

import click
import rich_click
from rich.console import Console
from rich.logging import RichHandler

from susa.cli._utilities import SessionType
from susa.cli.completions import completions
from susa.cli.cp import cp
from susa.cli.run import run, shell
from susa.cli.serial import serial
from susa.cli.sessions import attach, ps, start
from susa.cli.sniff import sniff
from susa.core import Session


@rich_click.group(
    commands=[start, attach, ps, run, shell, serial, sniff, cp, completions]
)
@click.option("-s", "--session", type=SessionType(), envvar="SUSA_SESSION")
def main(session: Session | None) -> None:
    """Run and manage SUSA sessions in containers from recipes."""
    handler = RichHandler(console=Console(stderr=True), show_time=False)
    logging.basicConfig(format="%(message)s", handlers=[handler])
