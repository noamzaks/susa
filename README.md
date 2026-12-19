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

The simplest "host" is the local host (pun not intended) which uses the files and runs commands on your local system. The **susa-container** package provides a Podman `Container` providing a host, based on an image that runs libvirt inside. The **susa-ssh** package provides an `SSH` host (probably more useful for usage with VMs, but if you really want you can also create all of your libvirt objects based on your server or your friend's PC).

**susa-recipes** lets you create SUSA objects from schema-safe configuration files (e.g. JSON or TOML). Both **susa-libvirt** and **susa-ssh** provide their section of the configuration files, see [debian-13-x86_64.toml](./sessions/debian-13-x86_64.toml) for an example session.

## Getting Started

The following setup should work on Fedora.

```bash
sudo dnf install uv libvirt-daemon-qemu libvirt-client sshpass podman guestfs-tools cpio xz \
    qemu-system-{x86,aarch64,arm,mips,ppc,riscv}-core edk2-{ovmf,aarch64,riscv64}
sudo systemctl enable --now virtqemud.socket
sudo mkdir -m 777 -p /var/opt/machines

# If you haven't done this already, you'll need to log out and back in afterwards.
sudo usermod -aG libvirt $USER

systemctl --user enable --now podman.socket
```

To create the disk images (qcow2) of SUSA's test [sessions](./sessions) in `/var/opt/machines`, run:

```bash
uv run python scripts/images.py
```
