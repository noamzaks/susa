from dataclasses import dataclass, field

from typing_extensions import override

from susa.core.serializable import JSONLike
from susa.core.snapshot import Snapshot as CoreSnapshot
from susa.libvirt._entity import Entity as _Entity


@dataclass(frozen=True)
class Snapshot(_Entity, CoreSnapshot):
    _domain: str = field(kw_only=True)

    @property
    def exists(self) -> bool:
        return (
            self._name in self._virsh("snapshot-list", self._domain, "--name").split()
        )

    @override
    def create(self) -> None:
        self._virsh_with_xml("snapshot-create", self._domain)

    @override
    def destroy(self) -> None:
        self.revert()
        self._virsh("snapshot-delete", self._domain, self._name)

    @override
    def revert(self) -> None:
        self._virsh("snapshot-revert", self._domain, self._name)

    @override
    def __getstate__(self) -> JSONLike:
        state = super().__getstate__()
        assert isinstance(state, dict)
        return {**state, "domain": self._domain}

    @override
    def __setstate__(self, state: JSONLike) -> None:
        super().__setstate__(state)
        assert isinstance(state, dict)
        object.__setattr__(self, "_domain", state["domain"])
