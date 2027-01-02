import json
from collections.abc import Mapping

import pydantic


def network_manifest(
    name: str, namespace: str, config: Mapping[str, pydantic.JsonValue]
) -> str:
    return json.dumps(
        {
            "apiVersion": "k8s.cni.cncf.io/v1",
            "kind": "NetworkAttachmentDefinition",
            "metadata": {"name": name, "namespace": namespace},
            "spec": {"config": json.dumps(config)},
        }
    )
