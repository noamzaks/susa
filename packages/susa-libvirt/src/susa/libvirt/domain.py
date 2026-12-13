from typing_extensions import override

from susa.core.resource import Resource
from susa.libvirt._entity import Entity as _Entity


class Domain(_Entity, Resource):
    @property
    def exists(self) -> bool:
        return self._name in self._virsh("list", "--all", "--name").splitlines()

    @override
    def create(self) -> None:
        self._virsh_with_xml("define")

        try:
            self._virsh("start", self._name)
        except BaseException:
            self._undefine()
            raise

    @override
    def destroy(self) -> None:
        self._virsh("destroy", self._name)
        self._undefine()

    def _undefine(self) -> None:
        self._virsh("undefine", "--nvram", self._name)
