"""Gestion de l'imprimante dans CUPS (lpadmin / lpstat).

L'imprimante est ajoutée avec :
  - un URI réseau : socket://IP:9100 (défaut, port brut) ou ipp://IP/...
  - un modèle 64 bits (voir drivers.py), typiquement le PPD PostScript générique.
"""
from __future__ import annotations

import re
from typing import List, Optional

from .common import (
    APP,
    DEFAULT_PRINTER,
    admin_run,
    err,
    info,
    ok,
    run,
    step,
    warn,
)
from .drivers import DriverSpec


def _lpadmin(*args: str) -> None:
    admin_run(["lpadmin", *args])


def list_printers() -> List[str]:
    """Liste des queues d'impression configurées."""
    proc = run(["lpstat", "-p"], check=False, quiet=True)
    names = []
    for line in (proc.stdout or "").splitlines():
        m = re.match(r"printer\s+(\S+)", line)
        if m:
            names.append(m.group(1))
    return names


def default_printer() -> Optional[str]:
    proc = run(["lpstat", "-d"], check=False, quiet=True)
    out = (proc.stdout or "").strip()
    if "no system default" in out or not out:
        return None
    # "system default destination: NAME"
    parts = out.rsplit(":", 1)
    return parts[-1].strip() if len(parts) == 2 else out


def printer_uri(name: str) -> Optional[str]:
    """URI (device) d'une queue, si existante."""
    proc = run(["lpstat", "-v", name], check=False, quiet=True)
    out = (proc.stdout or "").strip()
    if not out:
        return None
    # "device for NAME : socket://1.2.3.4:9100"  (ou "matériel pour ...")
    m = re.search(r"(?:socket|ipp|ipps|usb|lpr|http)://\S+", out)
    return m.group(0) if m else out


def add_printer(
    name: str,
    uri: str,
    model: DriverSpec,
    location: Optional[str] = None,
    description: Optional[str] = None,
    make_default: bool = True,
    make_shared: bool = True,
) -> None:
    """Ajouter (ou remplacer) la queue d'impression dans CUPS."""
    step(f"Ajout de la queue « {name} » …")
    info(f"   URI    : {uri}")
    info(f"   Modèle : {model.label}")

    args = ["-p", name, "-E", "-v", uri, "-m", model.model]
    # Le PPD foo2hbpl1 est en Letter par défaut, mais le bac de la C1660w
    # est A4 : l'écart provoque un décalage/rognure. On cale sur A4.
    args += ["-o", "PageSize=A4"]
    if location:
        args += ["-L", location]
    if description:
        args += ["-D", description]
    _lpadmin(*args)

    # Partage réseau (au niveau serveur) — best-effort : c'est un réglage
    # serveur qui peut demander root ; son échec ne doit pas casser l'ajout.
    if make_shared:
        proc = run(["cupsctl", "--share-printers"], check=False, quiet=True)
        if proc.returncode == 0:
            ok("Partage réseau activé.")
        else:
            warn("Partage réseau non activé (nécessite peut-être sudo). "
                 "Sans impact sur l'impression locale/Wi-Fi.")

    if make_default:
        _lpadmin("-d", name)
        ok(f"« {name} » est maintenant l'imprimante par défaut.")

    # S'assurer que la queue est acceptée et activée.
    admin_run(["cupsaccept", name])
    admin_run(["cupsenable", name])
    ok(f"Queue « {name} » configurée (acceptée + activée).")


def enable(name: str) -> None:
    admin_run(["cupsenable", name])
    ok(f"« {name} » activée.")


def set_default(name: str) -> None:
    _lpadmin("-d", name)
    ok(f"« {name} » définie par défaut.")


def remove_printer(name: str) -> None:
    step(f"Suppression de la queue « {name} » …")
    admin_run(["lpadmin", "-x", name])
    ok("Supprimée.")


def find_or_use(name: Optional[str]) -> str:
    """Retourne la queue à utiliser pour imprimer.

    Priorité (outil dédié à la C1660w) :
      1. nom fourni via -d
      2. la queue « Dell-C1660w » si elle existe
      3. l'imprimante par défaut du système
      4. la première queue trouvée
    """
    if name:
        return name
    printers = list_printers()
    if DEFAULT_PRINTER in printers:
        return DEFAULT_PRINTER
    d = default_printer()
    if d:
        return d
    if printers:
        warn("Aucune C1660w ni par défaut — j'utilise la première : " + printers[0])
        return printers[0]
    err("Aucune imprimante configurée. Lancez : "
        f"python3 -m {APP} add --ip <IP>")
    raise SystemExit(2)


def ensure_uri_is_network(uri: str) -> None:
    if uri.startswith("usb://"):
        warn("L'URI actuelle est en USB. Pour le Wi-Fi, utilisez "
             "socket://IP:9100 ou ipp://IP/…")
