"""Outils communs : exécution de commandes, journalisation, couleurs.

Toute interaction avec le système passe par `run()` pour garder un journal
cohérent et des codes de sortie prévisibles.
"""
from __future__ import annotations

import os
import subprocess
import sys
from typing import List, Optional, Sequence

APP = "dell1660w"

# Nom CUPS par défaut de l'imprimante.
DEFAULT_PRINTER = "Dell-C1660w"


# ---------------------------------------------------------------------------
# Couleurs (désactivées automatiquement si stdout n'est pas un TTY)
# ---------------------------------------------------------------------------
def _use_color() -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if not sys.stdout.isatty():
        return False
    return True


class C:
    """Codes couleur. Champs vides si la couleur est désactivée."""

    def __init__(self) -> None:
        on = _use_color()
        self.reset = "\033[0m" if on else ""
        self.red = "\033[31m" if on else ""
        self.green = "\033[32m" if on else ""
        self.yellow = "\033[33m" if on else ""
        self.blue = "\033[34m" if on else ""
        self.bold = "\033[1m" if on else ""


col = C()


def info(msg: str) -> None:
    print(f"{col.blue}[i]{col.reset} {msg}", file=sys.stderr)


def ok(msg: str) -> None:
    print(f"{col.green}[+]{col.reset} {msg}", file=sys.stderr)


def warn(msg: str) -> None:
    print(f"{col.yellow}[!]{col.reset} {msg}", file=sys.stderr)


def err(msg: str) -> None:
    print(f"{col.red}[x]{col.reset} {msg}", file=sys.stderr)


def step(msg: str) -> None:
    print(f"{col.bold}==>{col.reset} {msg}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Exécution de commandes
# ---------------------------------------------------------------------------
class CommandError(Exception):
    """Une commande externe a échoué."""

    def __init__(self, cmd: Sequence[str], code: int, stdout: str, stderr: str):
        super().__init__(f"command failed ({code}): {' '.join(cmd)}")
        self.cmd = list(cmd)
        self.code = code
        self.stdout = stdout
        self.stderr = stderr


def has(cmd: str) -> bool:
    """Vrai si la commande existe dans le PATH."""
    from shutil import which
    return which(cmd) is not None


def run(
    cmd: Sequence[str],
    check: bool = True,
    input: Optional[str] = None,
    capture: bool = True,
    timeout: Optional[float] = None,
    quiet: bool = False,
) -> subprocess.CompletedProcess:
    """Exécuter une commande.

    - `quiet=True` supprime le journal (utile pour les sondes).
    - Lève `CommandError` si `check=True` et que le code n'est pas 0.
    """
    printable = " ".join(cmd)
    if not quiet:
        info(f"$ {printable}")
    try:
        proc = subprocess.run(
            list(cmd),
            input=input,
            text=True,
            stdout=subprocess.PIPE if capture else None,
            stderr=subprocess.PIPE if capture else None,
            timeout=timeout,
        )
    except FileNotFoundError as e:
        if check:
            raise CommandError(cmd, 127, "", str(e)) from e
        return subprocess.CompletedProcess(cmd, 127, "", str(e))
    except subprocess.TimeoutExpired as e:
        if check:
            raise CommandError(cmd, 124, e.stdout or "", "timeout") from e
        return subprocess.CompletedProcess(cmd, 124, e.stdout or "", "timeout")

    if proc.returncode != 0 and check:
        raise CommandError(cmd, proc.returncode, proc.stdout or "", proc.stderr or "")
    return proc


def is_root() -> bool:
    return os.geteuid() == 0


def root_or_die(cmd: Sequence[str]) -> subprocess.CompletedProcess:
    """Exécuter `cmd` en root : directement si euid==0, sinon via sudo."""
    if is_root():
        return run(cmd)
    return run(["sudo"] + list(cmd))


def admin_run(cmd: Sequence[str]) -> subprocess.CompletedProcess:
    """Exécuter une commande d'administration CUPS.

    CUPS 2.x autorise souvent les membres du groupe `lpadmin` à gérer les
    queues **sans** root. On tente donc d'abord en utilisateur courant ; si
    cela échoue (droits), on réessaie en root via sudo (prompt possible).
    """
    if is_root():
        return run(cmd)
    proc = run(cmd, check=False, quiet=True)
    if proc.returncode == 0:
        info(f"$ {' '.join(cmd)}")
        return proc
    warn(f"Échec en utilisateur courant ; nouvelle tentative en root (sudo) …")
    return run(["sudo"] + list(cmd))
