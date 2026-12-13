from typing_extensions import override

from susa.core.resource import Resource
from susa.libvirt._entity import Entity as _Entity


class Network(_Entity, Resource):
    @property
    def exists(self) -> bool:
        return self._name in self._virsh("net-list", "--all", "--name").splitlines()

    @override
    def create(self) -> None:
        self._virsh_with_xml("net-create")

    @override
    def destroy(self) -> None:
        self._virsh("net-destroy", self._name)
