"""Installation (validation) du pilote.

La stratégie 64 bits recommandée (« hbpl ») repose sur le paquet Ubuntu
`printer-driver-foo2zjs` (filtre foo2hbpl1 + PPD Dell C1660, 100 % 64 bits) :
aucun binaire propriétaire requis, seulement la présence du paquet et de CUPS.

Le pilote Xerox 32 bits (« xerox32 ») reste disponible comme dernier recours
téléchargeable (lien Xerox mort -> archive.org). À n'utiliser que si la
stratégie 64 bits échoue.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import tempfile
import zipfile
from typing import Optional

from .common import (
    err,
    has,
    info,
    ok,
    run,
    root_or_die,
    step,
    warn,
)

# ---------------------------------------------------------------------------
# CUPS de base
# ---------------------------------------------------------------------------
def cups_available() -> bool:
    return has("lpadmin") and has("lpstat")


def ensure_cups() -> None:
    if cups_available():
        ok("CUPS est déjà installé.")
        return
    step("Installation de CUPS …")
    distro = "inconnu"
    if has("apt-get"):
        root_or_die(["apt-get", "install", "-y", "cups", "cups-client", "cups-bsd",
                     "cups-filters", "ghostscript"])
    elif has("dnf"):
        root_or_die(["dnf", "install", "-y", "cups", "cups-client", "cups-filters"])
    elif has("pacman"):
        root_or_die(["pacman", "-S", "--noconfirm", "cups", "cups-filters", "ghostscript"])
    else:
        err("Installateur de paquets inconnu. Installez CUPS + cups-filters "
            "manuellement.")
        raise SystemExit(2)
    root_or_die(["systemctl", "enable", "--now", "cups"])
    ok("CUPS installé et démarré.")


def ensure_service() -> None:
    if not has("systemctl"):
        return
    proc = run(["systemctl", "is-active", "cups"], check=False, quiet=True)
    if (proc.stdout or "").strip() == "active":
        return
    step("Démarrage de CUPS …")
    root_or_die(["systemctl", "enable", "--now", "cups"])


# ---------------------------------------------------------------------------
# Pilote Xerox 32 bits (dernier recours)
# ---------------------------------------------------------------------------
# Le lien de téléchargement Xerox est mort. Source archivée vérifiée :
XEROX32_ARCHIVE_URL = (
    "https://web.archive.org/web/20201026135951id_/"
    "https://www.support.xerox.com/download/116065"
)
XEROX32_SHA256 = "3cfe21f7186c3895e63f10d64e095cfdaeb2dda8cf6fd198b6be8e9236336d94"
XEROX32_DEB = "deb_1.01_20110210/xerox-phaser-6000-6010_1.0-1_i386.deb"


def xerox32_ppd_present() -> bool:
    return os.path.exists("/usr/share/ppd/Xerox/Xerox_Phaser_6000B.ppd.gz")


def _download(url: str, dest: str) -> None:
    step("Téléchargement du pilote Xerox (archive.org) …")
    info(f"   {url}")
    run(["curl", "-fsSL", "--retry", "2", "-o", dest, url])


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def install_xerox32() -> None:
    """Installer le pilote Xerox 32 bits (i386) — dernier recours."""
    if xerox32_ppd_present():
        ok("Le pilote Xerox 32 bits est déjà installé.")
        return

    warn("ATTENTION : cette stratégie installe un pilote 32 bits (i386).")
    warn("Préférez la stratégie 64 bits « hbpl » (printer-driver-foo2zjs).")
    if not has("dpkg"):
        err("Le pilote Xerox est un .deb : cette distribution n'utilise pas dpkg.")
        raise SystemExit(2)

    # 1. architecture i386
    out = run(["dpkg", "--print-foreign-architectures"], check=False, quiet=True)
    if "i386" not in (out.stdout or ""):
        step("Ajout de l'architecture i386 …")
        root_or_die(["dpkg", "--add-architecture", "i386"])
        run(["apt-get", "update"], check=False)

    # 2. dépendances 32 bits
    step("Installation des dépendances i386 …")
    root_or_die(["apt-get", "install", "-y",
                 "libcupsimage2:i386", "libstdc++6:i386"])

    # 3. téléchargement + vérification
    tmp = tempfile.mkdtemp(prefix="dell1660w_xerox32_")
    zip_path = os.path.join(tmp, "xerox6000.zip")
    try:
        _download(XEROX32_ARCHIVE_URL, zip_path)
        digest = _sha256(zip_path)
        if digest != XEROX32_SHA256:
            err(f"Somme SHA-256 inattendue : {digest}")
            err("Abandon pour des raisons de sécurité.")
            raise SystemExit(3)
        ok("Somme de contrôle OK.")

        # 4. extraction du .deb
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(tmp)
        deb = os.path.join(tmp, XEROX32_DEB)
        if not os.path.exists(deb):
            err(f".deb introuvable dans l'archive : {XEROX32_DEB}")
            raise SystemExit(3)

        # 5. installation
        step("Installation du .deb …")
        root_or_die(["dpkg", "-i", deb])
        ok("Pilote Xerox 32 bits installé.")
        info("Sélectionnez-le avec : --driver xerox32")
    finally:
        _rm_rf(tmp)


def _rm_rf(path: str) -> None:
    try:
        subprocess.run(["rm", "-rf", path], check=False)
    except Exception:  # noqa: BLE001
        pass


def ensure_foo2zjs() -> None:
    """Vérifier que le paquet foo2zjs (filtre foo2hbpl1 + PPD C1660) est présent."""
    from .drivers import hbpl_available
    if hbpl_available():
        ok("Filtre foo2hbpl1 + PPD Dell C1660 présents "
           "(paquet printer-driver-foo2zjs).")
        return
    step("Le PPD foo2hbpl1 de la C1660 n'est pas exposé par lpinfo.")
    if has("apt-get"):
        warn("Installez le paquet (nécessite sudo) :")
        warn("  sudo apt install printer-driver-foo2zjs")
    else:
        warn("Installez le paquet équivalent foo2zjs de votre distribution.")
    raise SystemExit(2)


# ---------------------------------------------------------------------------
# Backend CUPS « hbpl » (attente « Ready » avant envoi, système entier)
# ---------------------------------------------------------------------------
# Le backend attend que l'imprimante annonce « Ready » (web CentreWare IS)
# avant de déléguer au backend socket. Ainsi TOUS les clients du système
# (Chrome, GNOME, lp…) bénéficient de l'attente, pas seulement cet outil.
HBPPL_BACKEND_SRC = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cups", "hbpl")
HBPPL_BACKEND_DEST = "/usr/lib/cups/backend/hbpl"


def hbpl_backend_installed() -> bool:
    """Vrai si le backend CUPS « hbpl » est installé et exécutable."""
    return os.path.isfile(HBPPL_BACKEND_DEST) and os.access(HBPPL_BACKEND_DEST, os.X_OK)


def install_hbpl_backend() -> None:
    """Installer le backend « hbpl » dans /usr/lib/cups/backend (sudo)."""
    if hbpl_backend_installed():
        ok("Backend CUPS « hbpl » déjà installé.")
        return
    if not os.path.isfile(HBPPL_BACKEND_SRC):
        err(f"Script du backend introuvable : {HBPPL_BACKEND_SRC}")
        raise SystemExit(2)
    step("Installation du backend CUPS « hbpl » (attente Ready, nécessite sudo) …")
    root_or_die(["install", "-m", "755", HBPPL_BACKEND_SRC, HBPPL_BACKEND_DEST])
    ok("Backend installé : /usr/lib/cups/backend/hbpl")
    info("Pensez à repointer la queue :  lpadmin -p <QUEUE> -v \"hbpl://IP:9100\"")


def install(driver_key: str = "hbpl") -> None:
    """Point d'entrée `install` : préparer le système pour une stratégie."""
    ensure_cups()
    ensure_service()
    if driver_key == "hbpl":
        ensure_foo2zjs()
        install_hbpl_backend()
    elif driver_key == "xerox32":
        install_xerox32()
    else:
        ok(f"Stratégie « {driver_key} » : aucun binaire propriétaire requis.")
        info("Assurez-vous que cups-filters et ghostscript sont installés "
             "(déjà le cas sur la plupart des distributions récentes).")
