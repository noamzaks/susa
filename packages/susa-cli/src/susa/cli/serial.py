import click
import rich_click

from susa.cli._utilities import ObjectType
from susa.core import SerialAccessible, interact


@rich_click.command()
@click.argument("object", type=ObjectType(SerialAccessible))
def serial(object: SerialAccessible) -> None:
    """Attach to a serial console."""
    with object.serial() as stream:
        interact(stream, stream)
