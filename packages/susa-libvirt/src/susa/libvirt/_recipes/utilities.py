import random
import shlex
import string

from susa.core.host import Host


def random_name() -> str:
    length = 10

    characters = random.choices(string.ascii_letters + string.digits, k=length)
    return f"susa-{''.join(characters)}"


def is_x86(arch: str) -> bool:
    return arch in ("i686", "x86_64")


def have_kvm(arch: str, host: Host) -> bool:
    if host.check("uname -m").decode().strip() != arch:
        return False

    result = host.run(shlex.join(["test", "-e", "/dev/kvm"]))
    if result.returncode == 1:
        return False

    result.check_returncode()
    return True
