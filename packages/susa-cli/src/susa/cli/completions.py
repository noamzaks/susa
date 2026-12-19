import os
import subprocess
from pathlib import Path

import click
import rich_click


@rich_click.command()
@click.argument("shell", type=click.Choice(["bash", "zsh", "fish"]))
@click.option("--install", is_flag=True, help="Write it where SHELL loads it.")
def completions(shell: str, install: bool) -> None:
    """Print the completion script of SHELL, or install it.

    --install writes it to:
        bash: ${XDG_DATA_HOME:-~/.local/share}/bash-completion/completions/susa
        fish: ${XDG_CONFIG_HOME:-~/.config}/fish/completions/susa.fish
        zsh: ~/.zfunc/_susa, add fpath+=~/.zfunc to ~/.zshrc just before compinit

    Then restart your shell.
    """
    environment = {**os.environ, "_SUSA_COMPLETE": f"{shell}_source"}
    script = subprocess.run(
        ["susa"], env=environment, stdout=subprocess.PIPE, text=True, check=True
    ).stdout

    if not install:
        click.echo(script, nl=False)
        return

    path = _path(shell)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(script)
    click.echo(f"Wrote {path}")


def _path(shell: str) -> Path:
    home = Path.home()
    match shell:
        case "bash":
            data = os.environ.get("XDG_DATA_HOME") or home / ".local/share"
            return Path(data) / "bash-completion/completions/susa"
        case "fish":
            config = os.environ.get("XDG_CONFIG_HOME") or home / ".config"
            return Path(config) / "fish/completions/susa.fish"
        case "zsh":
            return home / ".zfunc/_susa"
        case _:
            raise KeyError(f"Unknown shell {shell!r}")
