import subprocess
import tempfile
import urllib.request
from pathlib import Path

from susa.core.paths import image_dir


def download(url: str, path: Path) -> None:
    urllib.request.urlretrieve(url, path)


def customize(path: Path) -> None:
    subprocess.run(
        ["guestfish", "--add", str(path), "--inspector"],
        input="""
sh "echo root:a | chpasswd"
write /etc/ssh/sshd_config.d/susa.conf "PermitRootLogin yes\\nPasswordAuthentication yes\\n"
write /etc/cloud/cloud.cfg.d/99-susa.cfg "datasource_list: [ None ]\\n"
""",
        text=True,
        check=True,
    )


def debian_13_x86_64(directory: Path) -> None:
    url = "https://cloud.debian.org/images/cloud/trixie/20261217-2695/debian-13-generic-amd64-20261217-2695.qcow2"

    with tempfile.TemporaryDirectory(dir=directory) as temporary:
        path = Path(temporary) / "image.qcow2"
        download(url, path)
        customize(path)
        path.rename(directory / "debian-13-x86_64.qcow2")


def main() -> None:
    debian_13_x86_64(image_dir())


if __name__ == "__main__":
    main()
