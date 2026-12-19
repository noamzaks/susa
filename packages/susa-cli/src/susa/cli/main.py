import logging

import rich_click
from rich.console import Console
from rich.logging import RichHandler

from susa.cli.sessions import attach, ps, start


@rich_click.group(commands=[start, attach, ps])
def main() -> None:
    """Run and manage SUSA sessions in containers from recipes."""
    handler = RichHandler(console=Console(stderr=True), show_time=False)
    logging.basicConfig(format="%(message)s", handlers=[handler])
