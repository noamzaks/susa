from pathlib import Path

import click
import rich_click

from susa.cli._utilities import TransferrerPath, TransferrerPathType


@rich_click.command()
@click.argument("source", type=TransferrerPathType())
@click.argument("destination", type=TransferrerPathType())
def cp(source: TransferrerPath, destination: TransferrerPath) -> None:
    """Copy a file to or from a transferrer, given as TRANSFERRER:PATH."""
    match source, destination:
        case Path() as local, (transferrer, remote):
            transferrer.upload(local, remote)
        case (transferrer, remote), Path() as local:
            transferrer.download(remote, local)
        case _:
            raise click.UsageError("Expected exactly one TRANSFERRER:PATH")
