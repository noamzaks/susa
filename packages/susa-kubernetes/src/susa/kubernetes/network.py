from typing import ClassVar

from susa.kubernetes._entity import Entity as _Entity


class NetworkAttachmentDefinition(_Entity):
    _RESOURCE: ClassVar[str] = "network-attachment-definitions.k8s.cni.cncf.io"
