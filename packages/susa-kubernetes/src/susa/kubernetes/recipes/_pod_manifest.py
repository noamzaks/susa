import json
from collections.abc import Mapping

from susa.core.paths import image_dir


def pod_manifest(
    name: str,
    namespace: str,
    image: str,
    resources: Mapping[str, str],
    node_selector: Mapping[str, str],
    interfaces: Mapping[str, str],
) -> str:
    images = str(image_dir())
    init = """
umount /sys/fs/cgroup
mount -t cgroup2 cgroup2 /sys/fs/cgroup
exec /sbin/init
"""

    annotations: dict[str, str] = {}
    if interfaces:
        annotations["k8s.v1.cni.cncf.io/networks"] = json.dumps(
            [
                {"name": network, "interface": interface}
                for interface, network in interfaces.items()
            ]
        )

    return json.dumps(
        {
            "apiVersion": "v1",
            "kind": "Pod",
            "metadata": {
                "name": name,
                "namespace": namespace,
                "annotations": annotations,
            },
            "spec": {
                "restartPolicy": "Never",
                "terminationGracePeriodSeconds": 1,
                "nodeSelector": dict(node_selector),
                "containers": [
                    {
                        "name": "susa",
                        "image": image,
                        "command": ["unshare", "--cgroup", "sh", "-ec", init],
                        "env": [{"name": "container", "value": "kubernetes"}],
                        "resources": {"limits": dict(resources)},
                        "securityContext": {"privileged": True},
                        "readinessProbe": {
                            "exec": {
                                "command": ["virsh", "-c", "qemu:///system", "version"]
                            },
                            "periodSeconds": 1,
                        },
                        "volumeMounts": [{"name": "images", "mountPath": images}],
                    }
                ],
                "volumes": [
                    {
                        "name": "images",
                        "hostPath": {"path": images, "type": "Directory"},
                    }
                ],
            },
        }
    )
