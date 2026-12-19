import io
import sys
from contextlib import suppress

import click
import rich_click

from susa.cli._utilities import ObjectType
from susa.core import Sniffable


@rich_click.command()
@click.option("-n", "--network", type=ObjectType(Sniffable), required=True)
def sniff(network: Sniffable) -> None:
    """Write a network's packets as pcap, useful for piping into Wireshark or tcpdump."""
    with suppress(KeyboardInterrupt), network.sniffer() as sniffer:
        while data := sniffer.read(io.DEFAULT_BUFFER_SIZE):
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()
