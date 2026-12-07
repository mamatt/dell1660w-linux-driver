"""Découverte réseau de l'imprimante (Wi-Fi).

Trois méthodes, du plus précis au plus générique :
  1. `ippfind` (fourni par CUPS)  -> annonce IPP/IPP Everywhere.
  2. sondes TCP sur 9100/631/80  -> confirme qu'une imprimante écoute.
  3. avahi-browse / dns-sd        -> nom mDNS (si disponible).

Aucune dépendance externe : uniquement `socket` (stdlib) + les CLIs CUPS.
"""
from __future__ import annotations

import re
import socket
import time
import urllib.request
from dataclasses import dataclass, field
from typing import List, Optional

from .common import info, has, run, warn


@dataclass
class Candidate:
    """Une imprimante potentielle trouvée sur le réseau."""

    address: str
    ports: List[int] = field(default_factory=list)
    via: str = ""          # comment elle a été trouvée (ippfind / sonde / mDNS)
    product: str = ""      # nom produit si connu

    @property
    def uri_socket(self) -> str:
        return f"socket://{self.address}:9100"

    @property
    def uri_ipp(self) -> str:
        return f"ipp://{self.address}/printers"


def tcp_open(address: str, port: int, timeout: float = 1.5) -> bool:
    """Vérifie qu'un port TCP répond (sans dépendance externe)."""
    try:
        with socket.create_connection((address, port), timeout=timeout):
            return True
    except OSError:
        return False


def probe_ip(address: str, ports: tuple = (9100, 631, 80), timeout: float = 1.5) -> Optional[Candidate]:
    """Sonde une adresse IP. Renvoie un Candidate si au moins un port imprimante répond."""
    open_ports = [p for p in ports if tcp_open(address, p, timeout)]
    if not open_ports:
        return None
    return Candidate(address=address, ports=open_ports, via="sonde TCP")


def run_ippfind(timeout: int = 4) -> List[Candidate]:
    """Lancer ippfind et parsez les URIs qu'il trouve."""
    out: List[Candidate] = []
    if not has("ippfind"):
        warn("ippfind introuvable (paquet cups) — découverte IPP désactivée.")
        return out
    try:
        proc = run(["ippfind", "-t", str(timeout)], check=False, quiet=True)
    except Exception as e:  # noqa: BLE001
        warn(f"ippfind en échec : {e}")
        return out
    for line in (proc.stdout or "").splitlines():
        line = line.strip()
        if not line.startswith(("ipp://", "ipps://", "dnssd:")):
            continue
        # Ex : ipp://Bureau._ipp._tcp.local./printers/xxx  ou  ipp://1.2.3.4/...
        addr = line.split("://", 1)[1].split("/", 1)[0]
        if not addr:
            continue
        c = Candidate(address=addr, via="ippfind")
        if "._ipp._tcp" in line or "dnssd" in line:
            c.via = "ippfind (mDNS)"
        out.append(c)
    return out


def discover(timeout: int = 4, ip: Optional[str] = None) -> List[Candidate]:
    """Point d'entrée de découverte. Retourne une liste (triée) de candidats."""
    cands: List[Candidate] = []
    seen = set()

    if ip:
        info(f"Sondage de l'IP fournie : {ip}")
        c = probe_ip(ip)
        if c:
            c.via = "sonde TCP (IP fournie)"
            cands.append(c)
        else:
            warn(f"Aucun port imprimante (9100/631/80) ne répond sur {ip}.")
    else:
        info("Découverte IPP (ippfind)…")
        for c in run_ippfind(timeout=timeout):
            if c.address not in seen:
                seen.add(c.address)
                cands.append(c)

    return cands


def wait_for_printer(address: str, ports: tuple = (9100, 631), tries: int = 6,
                     delay: float = 2.0) -> bool:
    """Attendre que l'imprimante soit joignable (après mise sous tension/Wi-Fi)."""
    for i in range(tries):
        if any(tcp_open(address, p, timeout=1.5) for p in ports):
            return True
        info(f"… attente de {address} ({i + 1}/{tries})")
        time.sleep(delay)
    return False


# ---------------------------------------------------------------------------
# Statut « Ready » via le web CentreWare IS
# ---------------------------------------------------------------------------
# Après un démarrage (ou un réveil), l'imprimante peut mettre ~30-90 s à être
# prête. Un job envoyé avant est ANNULE par la machine (job timeout 30 s).
# La page events.htm affiche « Ready » dans la colonne Details quand elle
# l'est, ou le message d'erreur/état sinon.
def web_status(address: str, timeout: float = 5.0) -> Optional[str]:
    """Statut de l'imprimante (CentreWare IS, port 80).

    Retourne le texte de la colonne « Details » (ex. « Ready »,
    « Error - ... ») ou None si l'imprimante est injoignable
    (éteinte / en veille profonde).
    """
    url = f"http://{address}/status/events.htm"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            html = resp.read().decode("utf-8", "replace")
    except OSError:
        return None
    values = [v.strip() for v in re.findall(r"<font size=-1>\s*([^<]*?)\s*</font>", html)]
    non_empty = [v for v in values if v]
    return non_empty[-1] if non_empty else ""


def wait_ready(address: str, timeout: int = 90, interval: int = 5) -> str:
    """Attendre que l'imprimante annonce « Ready » (démarrage / réveil).

    Retourne le dernier statut lu (« Ready » en cas de succès).
    """
    deadline = time.time() + timeout
    last = "injoignable"
    while time.time() < deadline:
        st = web_status(address)
        if st is None:
            last = "injoignable (éteinte ? en veille ?)"
        else:
            last = st
            # La machine annonce « Ready/Standby » quand elle est prête.
            if st.lower().startswith("ready"):
                return st
        info(f"Statut imprimante : {last} — attente…")
        time.sleep(interval)
    return last


def ip_from_uri(uri: str) -> Optional[str]:
    """Extraire l'adresse IP d'une URI CUPS (socket://IP:9100, ipp://IP/…)."""
    m = re.match(r"[a-z+]+://([^:/]+)", uri or "")
    return m.group(1) if m else None
