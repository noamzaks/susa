import json
import os
import shlex
from collections.abc import Generator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from ipaddress import IPv4Network
from subprocess import CalledProcessError
from typing import Final

from typing_extensions import override

from susa.core.host import HOST, Host
from susa.core.resource import Resource
from susa.core.runner import process_wait_until
from susa.core.serializable import JSONLike


@dataclass
class SubnetReservation(Resource):
    subnet: Final[IPv4Network]
    setup_timeout: Final[float | None] = None
    host: Final[Host] = field(default_factory=HOST.get)
    _stack: ExitStack | None = field(
        default=None, init=False, repr=False, compare=False
    )

    @override
    def create(self) -> None:
        directory = f"{self.host.state_dir}/subnets"
        self.host.check(shlex.join(["mkdir", "-p", directory]))
        path = f"{directory}/{self.subnet.with_prefixlen.replace('/', '_')}"

        with ExitStack() as stack:
            process = self.host.start(
                shlex.join(
                    [
                        "flock",
                        "--nonblock",
                        f"--conflict-exit-code={os.EX_TEMPFAIL}",
                        path,
                        "sh",
                        "-c",
                        "echo held; exec cat",
                    ]
                )
            )
            stack.callback(process.kill_and_complete)
            process_wait_until(process, b"held", self.setup_timeout)

            self._stack = stack.pop_all()

    @override
    def destroy(self) -> None:
        assert self._stack is not None
        self._stack.close()
        self._stack = None

    @staticmethod
    @contextmanager
    def new(
        setup_timeout: float | None = None,
        host: Host | None = None,
    ) -> Generator["SubnetReservation"]:
        host = host or HOST.get()
        routes: list[dict[str, JSONLike]] = json.loads(
            host.check(shlex.join(["ip", "-4", "-json", "route"]))
        )
        routed = [
            IPv4Network(str(route["dst"]))
            for route in routes
            if route["dst"] != "default"
        ]

        for subnet in IPv4Network("10.0.0.0/16").subnets(new_prefix=24):
            if any(subnet.overlaps(other) for other in routed):
                continue

            reservation = SubnetReservation(subnet, setup_timeout, host)
            with ExitStack() as stack:
                try:
                    stack.enter_context(reservation)
                except CalledProcessError as error:
                    if error.returncode != os.EX_TEMPFAIL:
                        raise
                    continue

                yield reservation
                return

        raise RuntimeError("Failed reserving a new subnet")
