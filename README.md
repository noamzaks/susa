<h1 align="center">
    <img src="./resources/logo.svg" height="300">
    <br />
    <img alt="License MIT" src="https://img.shields.io/badge/license-MIT-blue.svg">
    <img alt="PRs Welcome" src="https://img.shields.io/badge/PRs-welcome-brightgreen.svg">
    <img alt="Workflow Status" src="https://img.shields.io/github/actions/workflow/status/noamzaks/susa/ci.yaml?logo=github">
    <img alt="Ruff" src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json">
</h1>

<h4 align="center">
    SUSA (a recursive acronym of SUSA Unified Systems API) is a Python library for easily virtualizing and testing things on machines.
</h4>

<p align="center">
    ✨ <a href="#features">Features</a>
    &nbsp;&middot&nbsp;
    🏃 <a href="#getting-started">Getting Started</a>
</p>

## Features

**susa-core** provides abstract class contracts for different systems to implement in different ways, for instance - `Powerable` for things you can turn on and off, `Sniffable` for things you can sniff packets on, `Runner` and `AsyncRunner` for things you can run commands on, `Transferrer` for things you can transfer files to/from, and so on.

Its current main implementer is **susa-libvirt** which can create libvirt `Domain` objects fulfilling many contracts (among them `Powerable`, `Snapshottable`, `KeyPressable`), `Network` objects and disk image linked clones. It does all of this **on any supported SUSA "host"**.

The simplest "host" is the local host (pun not intended) which uses the files and runs commands on your local system. The **susa-container** package provides a Podman `Container` providing a host, based on an image that runs libvirt inside. The **susa-kubernetes** package provides a Kubernetes `Pod` host, using `kubectl`. The **susa-ssh** package provides an `SSH` host (probably more useful for usage with VMs, but if you really want you can also create all of your libvirt objects based on your server or your friend's PC).

**susa-recipes** lets you create SUSA objects from schema-safe configuration files (e.g. JSON or TOML). **susa-container**, **susa-kubernetes**, **susa-libvirt** and **susa-ssh** each provide their section of the configuration files, see [debian-13-x86_64.susa.toml](./sessions/debian-13-x86_64.susa.toml) for an example session.

## Getting Started

The following setup should work on Fedora.

```bash
sudo dnf install uv libvirt-daemon-qemu libvirt-client sshpass socat podman guestfs-tools cpio xz \
    qemu-system-{x86,aarch64,arm,mips,ppc,riscv}-core edk2-{ovmf,aarch64,riscv64}
sudo systemctl enable --now virtqemud.socket
sudo mkdir -m 777 -p /var/opt/machines

# If you haven't done this already, you'll need to log out and back in afterwards.
sudo usermod -aG libvirt $USER

systemctl --user enable --now podman.socket
```

To create the disk images (qcow2) of SUSA's test [sessions](./sessions) in `/var/opt/machines`, see the options of [images.py](./scripts/images.py):

```bash
uv run python scripts/images.py --help
```

Then try the CLI:

```bash
# Install shell completions (bash, zsh or fish).
uv run susa completions fish --install

# Start a session from a recipe and get IPython with its objects (m, n, r, ...).
uv run susa start sessions/debian-13-x86_64.susa.toml
# Or start it in a container (or any other host with a recipe).
uv run susa start --host hosts/container.susa.toml sessions/debian-13-x86_64.susa.toml
# In another terminal, list the running sessions and their objects.
uv run susa ps
# Choose the session (or a unique part of its name), here or with -s before each command.
export SUSA_SESSION=debian-13
# Get IPython with the objects of the running session.
uv run susa attach
# Run an interactive command or a shell on a runner.
uv run susa run r uname -a
uv run susa shell r
# Copy files to and from a transferrer.
uv run susa cp README.md r:/tmp/README.md
uv run susa cp r:/etc/os-release os-release
# Attach to a serial console.
uv run susa serial m
# Sniff a network into tcpdump or Wireshark.
uv run susa sniff n | tcpdump -nr -
uv run susa sniff n | wireshark -k -i -
```

## Kubernetes

**susa-kubernetes** runs sessions inside a pod of an existing cluster. It requires:

- **kubectl** on the machine running SUSA, of the cluster's version (give or take one minor version), and a context for the cluster in its configuration:

    ```bash
    sudo dnf install kubernetes1.34-client
    kubectl config get-contexts
    ```

- **A namespace** which allows privileged pods, because the pod runs its own systemd and libvirt:

    ```bash
    kubectl create namespace susa
    kubectl label namespace susa pod-security.kubernetes.io/enforce=privileged
    ```

- **Permissions** in the namespace to `create`, `delete`, `get`, `list` and `watch` `pods` (and `network-attachment-definitions`, for networks), and to `create` and `get` `pods/exec`.
- **Nodes** with cgroup v2 and the machines' disk images in `/var/opt/machines`. The directory must exist, otherwise the pod doesn't start. Machines are much faster on nodes with `/dev/kvm`.
- **The SUSA image** in a registry the nodes can pull from. The first `susa start` with `--host hosts/container.susa.toml` builds it:

    ```bash
    podman push susa:2 registry.example.com/susa:2
    ```

- **[Multus](https://github.com/k8snetworkplumbingwg/multus-cni)** in the cluster, only for recipes with `kubernetes.networks`, along with the CNI plugins they use.

Then write a recipe with the pod, for example `pod.susa.toml`:

```toml
[kubernetes]
context = "my-cluster"
namespace = "susa"

[kubernetes.pods.p]
image = "registry.example.com/susa:2"
```

And start a session in it:

```bash
uv run susa start --host pod.susa.toml sessions/debian-13-x86_64.susa.toml
```
