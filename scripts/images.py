import argparse
import gzip
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any, TypeVar
from xml.etree import ElementTree

from susa.container import Container
from susa.core import HOST, read_until
from susa.core.deadline import Deadline
from susa.core.paths import image_dir
from susa.core.serializable import Serializable
from susa.libvirt import Domain
from susa.recipes import Recipe

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

Found = TypeVar("Found", bound=Serializable)


@dataclass(frozen=True)
class Download:
    url: str
    sha256: str


@dataclass(frozen=True)
class CloudImage:
    source: Download


@dataclass(frozen=True)
class Installer:
    kernel: Download
    initrd: Download
    mirror: str
    disk: str
    console: str
    preseed: str = ""


@dataclass(frozen=True)
class FreeBSDImage:
    source: Download


def sources() -> dict[str, CloudImage | Installer | FreeBSDImage]:
    cloud = "https://cloud.debian.org/images/cloud/trixie/20261116-2664"
    archive = "https://archive.debian.org/debian/dists"
    snapshot = "https://snapshot.debian.org/archive/debian/20261101T000000Z/dists"
    armhf = f"{snapshot}/trixie/main/installer-armhf/20250803+deb13u7/images/netboot"
    armel = f"{archive}/jessie/main/installer-armel/current/images/versatile/netboot"
    mips = f"{archive}/buster/main/installer-mips/current/images/malta/netboot"
    i386 = f"{archive}/wheezy/main/installer-i386/current/images/netboot/debian-installer/i386"
    freebsd = "https://download.freebsd.org/releases/VM-IMAGES"
    freebsd_archive = (
        "http://ftp-archive.freebsd.org/pub/FreeBSD-Archive/old-releases/VM-IMAGES"
    )

    return {
        "debian-13-x86_64": CloudImage(
            Download(
                f"{cloud}/debian-13-generic-amd64-20261116-2664.qcow2",
                "8909a284450ae3167a63d5b3671ebd4fa1e178a8c6521770c1d5e0f6450288cc",
            )
        ),
        "debian-13-aarch64": CloudImage(
            Download(
                f"{cloud}/debian-13-generic-arm64-20261116-2664.qcow2",
                "ff1fb3915fa184d480e64ede40752319fff894f810c8b89b7aca2bdd7bd97810",
            )
        ),
        "debian-13-ppc64le": CloudImage(
            Download(
                f"{cloud}/debian-13-generic-ppc64el-20261116-2664.qcow2",
                "4bb0ff9ae2a249c7bcc843792fcc144cb925960597b54c2a8ad1d2a86d341347",
            )
        ),
        "debian-13-riscv64": CloudImage(
            Download(
                f"{cloud}/debian-13-generic-riscv64-20261116-2664.qcow2",
                "11b916b50d2620e850765d9fd1d644dcb477720a0fff38cd4241dd72981531c9",
            )
        ),
        "debian-13-armv7l": Installer(
            Download(
                f"{armhf}/vmlinuz",
                "b508abca3127cb0d9e1b3aba37f400cbd7dac170040641756807e0e496039de8",
            ),
            Download(
                f"{armhf}/initrd.gz",
                "e7ca77e9dfd998ef8a6f5a39ae3bf7d8c6cfcbdc3c4f59b84077ace585928fbb",
            ),
            mirror="deb.debian.org",
            disk="/dev/vda",
            console="ttyAMA0",
        ),
        "debian-8-armv5l": Installer(
            Download(
                f"{armel}/vmlinuz-3.16.0-6-versatile",
                "91d2afb95936c1e94e23141dc0d519e23680a199bbe4607e62ea64ce2588c21a",
            ),
            Download(
                f"{armel}/initrd.gz",
                "deed59d6f8ec9b8c02cb3fc62658abf1820b81a806f225c9a2166a1da0083c70",
            ),
            mirror="archive.debian.org",
            disk="/dev/sda",
            console="ttyAMA0",
        ),
        "debian-10-mips": Installer(
            Download(
                f"{mips}/vmlinux-4.19.0-21-4kc-malta",
                "3803357ef7821dbf691c901105fb9b2b00382abf67fce8a4be2a0d592267dc61",
            ),
            Download(
                f"{mips}/initrd.gz",
                "a0b66748ad43868299cbbd37b4c750d0416d53eee79bb60681f3d7d01ed4a4c5",
            ),
            mirror="archive.debian.org",
            disk="/dev/sda",
            console="ttyS0",
        ),
        "debian-7-i386": Installer(
            Download(
                f"{i386}/linux",
                "00868e4293775db5e249e2a352bd2036707698f50331a340ea6997bae3fce97b",
            ),
            Download(
                f"{i386}/initrd.gz",
                "47da3a15f0f50997c7381aef4ea6908a78916f21c98fac92873db327bc23febd",
            ),
            mirror="archive.debian.org",
            disk="/dev/sda",
            console="ttyS0",
            preseed="d-i base-installer/kernel/image string linux-image-486\n",
        ),
        "freebsd-15.1-x86_64": FreeBSDImage(
            Download(
                f"{freebsd}/15.1-RELEASE/amd64/Latest/FreeBSD-15.1-RELEASE-amd64-ufs.qcow2.xz",
                "25ad16e9d0c037f40a43c6f3c474b5c1ba62eaf9204dbd7f034fdbffe2c3dae5",
            )
        ),
        "freebsd-10.4-x86_64": FreeBSDImage(
            Download(
                f"{freebsd_archive}/10.4-RELEASE/amd64/Latest/FreeBSD-10.4-RELEASE-amd64.qcow2.xz",
                "743214328e3cd3a6cf1691ecb0fe6da6d6b28f0475a5168d196cd9517bfbf761",
            )
        ),
    }


def build(
    name: str, source: CloudImage | Installer | FreeBSDImage, directory: Path
) -> None:
    partial = directory / f"{name}.partial.qcow2"
    partial.unlink(missing_ok=True)

    try:
        build_partial(name, source, directory, partial)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise

    partial.chmod(0o666)
    partial.rename(directory / f"{name}.qcow2")


def build_partial(
    name: str,
    source: CloudImage | Installer | FreeBSDImage,
    directory: Path,
    partial: Path,
) -> None:
    match source:
        case CloudImage():
            convert(download(source.source, directory), partial)
            customize_debian(partial)
        case Installer():
            install(name, source, directory, partial)
            extract_boot_files(name, partial, directory)
        case FreeBSDImage():
            image = decompress(download(source.source, directory))
            provision_freebsd(name, image, partial)


def download(source: Download, directory: Path) -> Path:
    path = directory / "downloads" / source.url.split("://", 1)[1]
    if path.exists():
        return path

    make_directory(path.parent)
    partial = path.with_name(f"{path.name}.partial")
    urllib.request.urlretrieve(source.url, partial)

    with partial.open("rb") as file:
        sha256 = hashlib.sha256()
        while chunk := file.read(1 << 20):
            sha256.update(chunk)

    digest = sha256.hexdigest()
    if digest != source.sha256:
        partial.unlink()
        raise ValueError(
            f"Expected {source.url} to have the SHA-256 {source.sha256}, got {digest}"
        )

    partial.rename(path)
    return path


def make_directory(path: Path) -> None:
    for missing in reversed([path, *path.parents]):
        if not missing.exists():
            missing.mkdir()
            missing.chmod(0o777)


def convert(source: Path, destination: Path) -> None:
    subprocess.run(
        ["qemu-img", "convert", "-q", "-O", "qcow2", source, destination], check=True
    )


def decompress(path: Path) -> Path:
    decompressed = path.with_suffix("")
    if not decompressed.exists():
        subprocess.run(["xz", "-dk", path], check=True)

    return decompressed


def customize_debian(path: Path) -> None:
    subprocess.run(
        [
            "virt-customize",
            "--quiet",
            "--add",
            path,
            "--root-password",
            "password:a",
            "--append-line",
            "/etc/ssh/sshd_config.d/susa.conf:PermitRootLogin yes",
            "--append-line",
            "/etc/ssh/sshd_config.d/susa.conf:PasswordAuthentication yes",
            "--append-line",
            "/etc/cloud/cloud.cfg.d/99-susa.cfg:datasource_list: [ None ]",
        ],
        env=guestfs_environment(),
        check=True,
    )


def guestfs_environment() -> dict[str, str]:
    return {**os.environ, "LIBGUESTFS_BACKEND": "direct"}


def install(
    name: str, installer: Installer, directory: Path, destination: Path
) -> None:
    disk_size = "8G"
    timeout = 3 * 60 * 60

    kernel = download(installer.kernel, directory)
    initrd = preseeded_initrd(name, installer, directory)

    with tempfile.TemporaryDirectory(dir=directory) as work:
        Path(work).chmod(0o777)
        empty = Path(work) / "empty.qcow2"
        subprocess.run(
            ["qemu-img", "create", "-q", "-f", "qcow2", empty, disk_size], check=True
        )

        changes = {
            "kernel": str(kernel),
            "initrd": str(initrd),
            "cmdline": f"console={installer.console} auto=true priority=critical ipv6.disable=1",
        }
        with session_recipe(name, empty, changes, Path(work)).build() as objects:
            domain = only(objects, Domain)

            with domain.serial() as serial:
                output = read_until(serial, b"Requesting system reboot", timeout)
            domain.power_off()

            log = directory / "downloads" / f"{name}.install.log"
            log.write_bytes(output)
            export_disk(domain, destination)


def preseeded_initrd(name: str, installer: Installer, directory: Path) -> Path:
    initrd = download(installer.initrd, directory)

    with tempfile.TemporaryDirectory() as work:
        (Path(work) / "preseed.cfg").write_text(preseed(installer))
        archive = subprocess.run(
            ["cpio", "-o", "-H", "newc", "--quiet"],
            input=b"preseed.cfg\n",
            cwd=work,
            capture_output=True,
            check=True,
        ).stdout

    path = directory / "downloads" / f"{name}.initrd.gz"
    path.write_bytes(initrd.read_bytes() + gzip.compress(archive))
    path.chmod(0o666)
    return path


def preseed(installer: Installer) -> str:
    return f"""\
d-i debian-installer/locale string en_US.UTF-8
d-i keyboard-configuration/xkb-keymap select us
d-i netcfg/choose_interface select auto
d-i netcfg/get_hostname string debian
d-i netcfg/get_domain string
d-i hw-detect/load_firmware boolean false
d-i mirror/country string manual
d-i mirror/http/hostname string {installer.mirror}
d-i mirror/http/directory string /debian
d-i mirror/http/proxy string
d-i passwd/root-login boolean true
d-i passwd/make-user boolean false
d-i passwd/root-password password a
d-i passwd/root-password-again password a
d-i debian-installer/allow_unauthenticated boolean true
d-i clock-setup/utc boolean true
d-i time/zone string UTC
d-i clock-setup/ntp boolean false
d-i partman-auto/disk string {installer.disk}
d-i partman-auto/method string regular
d-i partman-auto/expert_recipe string root :: 1000 50 -1 ext4 $primary{{ }} $bootable{{ }} method{{ format }} \
format{{ }} use_filesystem{{ }} filesystem{{ ext4 }} mountpoint{{ / }} .
d-i partman-partitioning/choose_label select msdos
d-i partman-partitioning/default_label string msdos
d-i partman-partitioning/confirm_write_new_label boolean true
d-i partman-basicfilesystems/no_swap boolean false
d-i partman/choose_partition select finish
d-i partman/confirm boolean true
d-i partman/confirm_nooverwrite boolean true
d-i apt-setup/services-select multiselect
d-i apt-setup/non-free-firmware boolean false
d-i base-installer/install-recommends boolean false
tasksel tasksel/first multiselect
d-i pkgsel/include string openssh-server
d-i pkgsel/upgrade select none
popularity-contest popularity-contest/participate boolean false
d-i grub-installer/only_debian boolean true
d-i grub-installer/bootdev string {installer.disk}
d-i preseed/late_command string sed -i '/PermitRootLogin/d' /target/etc/ssh/sshd_config && \
echo 'PermitRootLogin yes' >> /target/etc/ssh/sshd_config
d-i finish-install/reboot_in_progress note
{installer.preseed}"""


def session_recipe(
    name: str, image: Path, changes: Mapping[str, Any], directory: Path
) -> Recipe:
    data = session(name)
    del data["ssh"]

    for disk in data["libvirt"]["disks"].values():
        disk["image"] = str(image)
    for domain in data["libvirt"]["domains"].values():
        domain.update(changes)

    path = directory / f"{name}.json"
    path.write_text(json.dumps(data))
    return Recipe.read(path)


def session(name: str) -> dict[str, Any]:
    path = Path(__file__).parents[1] / "sessions" / f"{name}.susa.toml"
    return tomllib.loads(path.read_text())


def session_domain(name: str) -> dict[str, Any]:
    domains: dict[str, dict[str, Any]] = session(name)["libvirt"]["domains"]
    [domain] = domains.values()
    return domain


def only(objects: Mapping[str, Serializable], kind: type[Found]) -> Found:
    [found] = [value for value in objects.values() if isinstance(value, kind)]
    return found


def export_disk(domain: Domain, destination: Path) -> None:
    [source] = ElementTree.fromstring(domain.xml).iterfind("devices/disk/source")
    domain.host.check(
        shlex.join(
            [
                "qemu-img",
                "convert",
                "-q",
                "-O",
                "qcow2",
                source.attrib["file"],
                str(destination),
            ]
        )
    )


def extract_boot_files(name: str, image: Path, directory: Path) -> None:
    domain = session_domain(name)
    if "kernel" not in domain:
        return

    with tempfile.TemporaryDirectory() as work:
        subprocess.run(
            ["virt-copy-out", "-a", image, "/boot", work],
            env=guestfs_environment(),
            check=True,
        )
        boot = Path(work) / "boot"
        [kernel] = [*boot.glob("vmlinuz-*"), *boot.glob("vmlinux-*")]
        [initrd] = boot.glob("initrd.img-*")

        publish_file(kernel, directory / domain["kernel"])
        publish_file(initrd, directory / domain["initrd"])


def publish_file(source: Path, destination: Path) -> None:
    make_directory(destination.parent)
    shutil.copyfile(source, destination)
    destination.chmod(0o666)


def provision_freebsd(name: str, image: Path, destination: Path) -> None:
    with (
        tempfile.TemporaryDirectory(dir=destination.parent) as work,
        session_recipe(name, image, {}, Path(work)).build() as objects,
    ):
        domain = only(objects, Domain)

        with domain.serial() as serial:
            configure_freebsd(serial)

        wait_until_off(domain)
        export_disk(domain, destination)


def configure_freebsd(serial: IO[bytes]) -> None:
    timeout = 600
    commands = [
        "echo a | pw usermod root -h 0",
        "sysrc sshd_enable=YES",
        "echo 'PermitRootLogin yes' >> /etc/ssh/sshd_config",
        "echo SUSA''CONFIGURED",
    ]

    read_until(serial, b"Autoboot in", timeout)
    serial.write(b"3")
    read_until(serial, b"OK ", timeout)
    serial.write(b"boot -h\r")
    read_until(serial, b"login: ", timeout)
    serial.write(b"root\r")
    read_until(serial, b"# ", timeout)
    serial.write(f"{' && '.join(commands)}\r".encode())
    read_until(serial, b"SUSACONFIGURED", timeout)
    serial.write(b"poweroff\r")


def wait_until_off(domain: Domain) -> None:
    timeout = 600
    interval = 1

    deadline = Deadline(timeout)
    while domain.is_powered_on:
        deadline.sleep(interval)


def main() -> None:
    print(
        "Note: images.py is vibe-coded, please consult your favorite LLM if you encounter any issues."
    )

    images = sources()

    parser = argparse.ArgumentParser(description="Build the images of SUSA's sessions.")
    parser.add_argument(
        "names",
        nargs="*",
        metavar="name",
        help=f"the images to build (default: all of {', '.join(images)})",
    )
    parser.add_argument(
        "--directory",
        type=Path,
        default=image_dir(),
        help=f"where the images go, inside {image_dir()} (default: {image_dir()})",
    )
    arguments = parser.parse_args()

    names = arguments.names or list(images)
    for name in names:
        if name not in images:
            parser.error(f"Expected one of {', '.join(images)}, got {name!r}")

    with Container() as container, HOST.set(container.inside):
        for name in names:
            build(name, images[name], arguments.directory)


if __name__ == "__main__":
    main()
