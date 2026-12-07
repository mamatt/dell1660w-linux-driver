"""Sélection du pilote 64 bits pour la Dell C1660w (rebrand Xerox Phaser 6000B).

Fait établi (vérifié empiriquement sur la machine, 2026-11-01) :
  La C1660w parle **HBPL v1.0** (page language propriétaire Xerox/Dell —
  famille Dell 1250c / C1660w / C1760w, Epson AcuLaser C1700, Xerox
  DocuPrint CP105b). Elle **n'accepte PAS** de PostScript ni de PCL bruts
  sur le port 9100 : ces flux sont rejetés silencieusement (aucun job,
  aucune page, CUPS affiche quand même « completed successfully »).

  Le pilote adéquat est **foo2hbpl1** (Dave Coffin, paquet Ubuntu
  `printer-driver-foo2zjs`, 100 % 64 bits) + `foomatic-rip` + le PPD
  « Dell C1660 Foomatic/foo2hbpl1 ». La chaîne :
  PS → ghostscript (pamcmyk32) → foo2hbpl1 → HBPL → socket://IP:9100.

  Une version réécrite du pilote existe aussi (github.com/macos2/
  HBPLv1.0_Plus-Printer-driver) si l'on veut du 1200 dpi, du duplex manuel,
  du draft, etc. — mais le foo2hbpl1 du paquet foo2zjs suffit et est
  déjà présent sur la machine.

Stratégies (de la plus recommandée à la plus exotique) :
  * "hbpl"      -> foo2hbpl1 + PPD Dell-C1660 + socket://IP:9100. [défaut]
  * "ps"        -> PPD PostScript générique. TESTÉ : non imprimé (rejet).
  * "pcl"       -> PPD PCL générique.        TESTÉ : non imprimé (rejet).
  * "everywhere"-> driverless IPP Everywhere (port 631 fermé ici).
  * "xerox32"   -> pilote Xerox i386 (32 bits, dernier recours).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import List, Optional

from .common import has, run


@dataclass
class DriverSpec:
    key: str
    label: str
    model: str            # valeur pour lpadmin -m (nom de modèle ou URI drv://)
    needs_port: bool      # True si le job part sur le port brut
    note: str = ""


# Token foomatic du PPD correct (exposé par `lpinfo -m` quand
# printer-driver-foo2zjs est installé). Chemin d'origine :
#   /usr/share/ppd/foo2zjs/Dell-C1660.ppd.gz
HBPL_MODEL_TOKEN = "Dell-C1660.ppd.gz"
HBPL_MODEL_NAME = "Dell C1660 Foomatic/foo2hbpl1 (recommended)"

DRIVERS: List[DriverSpec] = [
    DriverSpec(
        key="hbpl",
        label="foo2hbpl1 (HBPL v1.0) — 64 bits natif [recommandé, vérifié]",
        model=HBPL_MODEL_TOKEN,
        needs_port=True,
        note="CUPS convertit en PS, ghostscript en CMYK, foo2hbpl1 en HBPL "
             "envoyé sur le port brut 9100. C'est LE PDL de la C1660w.",
    ),
    DriverSpec(
        key="ps",
        label="PostScript générique — NON CONSEILLÉ (rejeté par l'imprimante)",
        model="drv:///sample.drv/generic.ppd",
        needs_port=True,
        note="Testé : le flux PS brut est jeté silencieusement par la "
             "C1660w. Ne pas utiliser, sauf diagnostic particulier.",
    ),
    DriverSpec(
        key="pcl",
        label="PCL 5c générique — NON CONSEILLÉ (rejeté par l'imprimante)",
        model="foomatic-db-compressed-ppds:0/ppd/foomatic-ppd/"
              "Generic-PCL_5c_Printer-cljet5.ppd",
        needs_port=True,
        note="Testé : le PCL brut est jeté silencieusement. À éviter.",
    ),
    DriverSpec(
        key="everywhere",
        label="IPP Everywhere (driverless)",
        model="everywhere",
        needs_port=False,
        note="Utilise l'IPP Everywhere (port 631). Fermé sur cette machine.",
    ),
    DriverSpec(
        key="xerox32",
        label="Pilote Xerox Phaser 6000B (i386) — 32 bits [dernier recours]",
        model="Xerox Phaser 6000B v1.0",
        needs_port=True,
        note="Nécessite le .deb Xerox 32 bits + libcupsimage2:i386. "
             "À éviter sur un système 64 bits récent.",
    ),
]


def get_driver(key: str) -> DriverSpec:
    for d in DRIVERS:
        if d.key == key:
            return d
    raise KeyError(f"pilote inconnu : {key} (valeurs : {', '.join(d.key for d in DRIVERS)})")


def list_drivers() -> List[DriverSpec]:
    return DRIVERS


def hbpl_available() -> bool:
    """Vrai si le PPD foo2hbpl1 de la C1660 est exposé par lpinfo."""
    if not has("lpinfo"):
        return False
    try:
        proc = run(["lpinfo", "-m"], check=False, quiet=True)
    except Exception:  # noqa: BLE001
        return False
    out = proc.stdout or ""
    return HBPL_MODEL_TOKEN in out and "foo2hbpl1" in out


def generic_ps_available() -> bool:
    """Vérifie que le modèle PS générique est exposé par lpinfo."""
    if not has("lpinfo"):
        return False
    try:
        proc = run(["lpinfo", "-m"], check=False, quiet=True)
    except Exception:  # noqa: BLE001
        return False
    for line in (proc.stdout or "").splitlines():
        if "drv:///sample.drv/generic.ppd" in line and "PostScript" in line:
            return True
    return False


def xerox32_installed() -> bool:
    """Vrai si le pilote Xerox 32 bits est déjà installé (PPD présent)."""
    ppd = "/usr/share/ppd/Xerox/Xerox_Phaser_6000B.ppd.gz"
    return os.path.exists(ppd)


def pick_default_driver() -> DriverSpec:
    """Choix par défaut : foo2hbpl1 (le PDL réel), sinon everywhere, sinon xerox32."""
    if hbpl_available():
        return get_driver("hbpl")
    if xerox32_installed():
        return get_driver("xerox32")
    return get_driver("everywhere")
