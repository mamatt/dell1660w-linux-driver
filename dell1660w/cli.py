"""Interface en ligne de commande de `dell1660w`.

Usage courant :
  python3 -m dell1660w discover                 # trouver l'imprimante
  python3 -m dell1660w add --ip 192.168.1.50    # la configurer (Wi-Fi, PS 64 bits)
  python3 -m dell1660w test                     # imprimer une page de test
  python3 -m dell1660w print rapport.pdf -n 2   # imprimer un fichier
  python3 -m dell1660w status                   # état + jobs
"""
from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from . import __version__
from .common import (
    APP,
    DEFAULT_PRINTER,
    err,
    info,
    ok,
    step,
    warn,
)
from .configure import (
    add_printer,
    find_or_use,
    printer_uri,
    remove_printer,
    set_default,
)
from .drivers import (
    get_driver,
    list_drivers,
    pick_default_driver,
)
from .jobs import cancel_all, cancel_job, print_files, status, test_page
from .probe import discover, ip_from_uri, probe_ip, wait_ready
from .vendor_driver import install as install_driver

# Délai par défaut pour attendre l'état « Ready » avant d'envoyer un job
# (démarrage après mise sous tension : ~30-90 s sur cette imprimante).
DEFAULT_READY_TIMEOUT = 90


def _ensure_ready(dest: str, timeout: int = DEFAULT_READY_TIMEOUT) -> None:
    """Avant impression : attendre que l'imprimante réseau soit « Ready ».

    Après un démarrage (ou un réveil), un job envoyé trop tôt est ANNULE par
    l'imprimante. On lit son statut web (events.htm) jusqu'à « Ready ».
    Sans effet (ni délai) si la queue n'est pas réseau ou si elle est prête.
    """
    uri = printer_uri(dest)
    ip = ip_from_uri(uri) if uri else None
    if not ip:
        return
    st = wait_ready(ip, timeout=timeout)
    if not st.lower().startswith("ready"):
        warn(f"Imprimante pas « Ready » après {timeout}s (dernier statut : {st}).")
        warn(f"J'envoie quand même ; le job pourrait être annulé. "
             f"Pour forcer l'attente :  {APP} wake --ip {ip}")


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog=APP,
        description="Pilote Linux (64 bits) pour la Dell C1660w / Xerox Phaser 6000B.",
    )
    p.add_argument("--version", action="version", version=f"{APP} {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    # install
    s = sub.add_parser("install", help="Préparer le système pour une stratégie de pilote.")
    s.add_argument("--driver", default="hbpl",
                   choices=[d.key for d in list_drivers()],
                   help="Stratégie à préparer (défaut : hbpl).")

    # drivers
    sub.add_parser("drivers", help="Lister les stratégies de pilote disponibles.")

    # discover
    s = sub.add_parser("discover", help="Trouver l'imprimante sur le réseau Wi-Fi.")
    s.add_argument("--ip", help="Sondage d'une IP précise au lieu de la découverte.")
    s.add_argument("--timeout", type=int, default=4, help="Durée de la découverte IPP (s).")

    # add
    s = sub.add_parser("add", help="Configurer l'imprimante dans CUPS (Wi-Fi).")
    s.add_argument("--ip", help="Adresse IP de l'imprimante.")
    s.add_argument("--uri", help="URI CUPS complète (ex. socket://IP:9100 ou ipp://IP/printers).")
    s.add_argument("--driver", default=None,
                   choices=[d.key for d in list_drivers()],
                   help="Stratégie de pilote (défaut : hbpl).")
    s.add_argument("--name", default=DEFAULT_PRINTER, help=f"Nom de la queue (défaut : {DEFAULT_PRINTER}).")
    s.add_argument("--location", default=None, help="Emplacement (affiché dans CUPS).")
    s.add_argument("--desc", default="Dell C1660w (Xerox Phaser 6000B) — Wi-Fi",
                   help="Description.")
    s.add_argument("--no-default", action="store_true", help="Ne pas définir comme imprimante par défaut.")
    s.add_argument("--no-share", action="store_true", help="Ne pas partager sur le réseau.")
    s.add_argument("--test", action="store_true", help="Imprimer une page de test à la fin.")

    # print
    s = sub.add_parser("print", help="Imprimer un ou plusieurs fichiers.")
    s.add_argument("files", nargs="+", help="Fichier(s) à imprimer.")
    s.add_argument("-d", "--dest", default=None, help="Queue d'impression (défaut : par défaut).")
    s.add_argument("-n", "--copies", type=int, default=1, help="Nombre de copies.")
    s.add_argument("-t", "--title", default=None, help="Titre du job.")
    s.add_argument("--media", default=None, help="Format papier (ex. a4, letter).")
    s.add_argument("--sides", default=None, choices=["one-sided", "two-sided-long-edge", "two-sided-short-edge"])
    g = s.add_mutually_exclusive_group()
    g.add_argument("--mono", action="store_true",
                   help="Forcer le noir et blanc (ColorMode=Monochrome).")
    g.add_argument("--color", action="store_true",
                   help="Forcer la couleur (ColorMode=Color).")
    s.add_argument("-o", "--opt", action="append", default=[],
                   help="Option CUPS supplémentaire (ex. print-quality=high). Répétable.")
    s.add_argument("--no-wait", action="store_true",
                   help="Ne pas attendre l'état « Ready » avant d'envoyer.")
    s.add_argument("--wait-timeout", type=int, default=DEFAULT_READY_TIMEOUT,
                   help=f"Délai d'attente « Ready » en s (défaut : {DEFAULT_READY_TIMEOUT}).")

    # test
    s = sub.add_parser("test", help="Imprimer une page de test (couleurs).")
    s.add_argument("-d", "--dest", default=None)
    s.add_argument("-n", "--copies", type=int, default=1)
    g = s.add_mutually_exclusive_group()
    g.add_argument("--mono", action="store_true",
                   help="Forcer le noir et blanc (ColorMode=Monochrome).")
    g.add_argument("--color", action="store_true",
                   help="Forcer la couleur (ColorMode=Color).")
    s.add_argument("--no-wait", action="store_true",
                   help="Ne pas attendre l'état « Ready » avant d'envoyer.")
    s.add_argument("--wait-timeout", type=int, default=DEFAULT_READY_TIMEOUT,
                   help=f"Délai d'attente « Ready » en s (défaut : {DEFAULT_READY_TIMEOUT}).")

    # wake
    s = sub.add_parser("wake", help="Attendre que l'imprimante soit « Ready » (démarrage/réveil).")
    s.add_argument("--ip", default=None, help="IP de l'imprimante (défaut : celle de la queue par défaut).")
    s.add_argument("--timeout", type=int, default=DEFAULT_READY_TIMEOUT,
                   help=f"Délai d'attente en s (défaut : {DEFAULT_READY_TIMEOUT}).")

    # status
    s = sub.add_parser("status", help="Afficher l'état des imprimantes et des jobs.")
    s.add_argument("-d", "--dest", default=None, help="Queue précise (sinon toutes).")

    # cancel
    s = sub.add_parser("cancel", help="Annuler des jobs.")
    s.add_argument("job", nargs="?", default=None, help="ID du job (ex. 123).")
    s.add_argument("-a", "--all", action="store_true", help="Tout annuler.")
    s.add_argument("-d", "--dest", default=None, help="Annuler tous les jobs de cette queue.")

    # remove
    s = sub.add_parser("remove", help="Supprimer la queue d'impression.")
    s.add_argument("-d", "--dest", default=None, help="Queue à supprimer (défaut : par défaut).")

    # default
    s = sub.add_parser("default", help="Définir l'imprimante par défaut.")
    s.add_argument("-d", "--dest", default=None, help="Queue à définir par défaut.")

    return p


# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------
def cmd_install(args) -> int:
    install_driver(args.driver)
    return 0


def cmd_drivers(_args) -> int:
    step("Stratégies de pilote disponibles :")
    for d in list_drivers():
        mark = "  " if d.key != pick_default_driver().key else "→ "
        print(f" {mark} {d.key:<11} {d.label}")
        print(f"     modèle : {d.model}")
        if d.note:
            print(f"     {d.note}")
    return 0


def cmd_discover(args) -> int:
    cands = discover(timeout=args.timeout, ip=args.ip)
    if not cands:
        warn("Aucune imprimante trouvée.")
        info("Vérifiez que la C1660w est allumée, connectée au Wi-Fi,")
        info("et sur le même sous-réseau que cet ordinateur.")
        info("Sinon, fournissez son IP :  " + APP + " discover --ip 192.168.x.x")
        return 1
    step("Candidats trouvés :")
    for c in cands:
        print(f"  • {c.address:<16} ports={c.ports}  via={c.via}")
        print(f"      URI (brut)  : {c.uri_socket}")
        print(f"      URI (IPP)   : {c.uri_ipp}")
    info("Pour configurer :  " + APP + " add --ip <IP>")
    return 0


def _resolve_uri(args) -> str:
    if args.uri:
        return args.uri
    if args.ip:
        # sondage rapide pour confirmer que l'imprimante répond
        c = probe_ip(args.ip)
        if c and 9100 in c.ports:
            from .vendor_driver import hbpl_backend_installed
            if hbpl_backend_installed():
                # Backend « hbpl » : attente « Ready » pour tout le système.
                return f"hbpl://{args.ip}:9100"
            warn("Backend « hbpl » (attente Ready système) non installé — "
                 "j'utilise socket:// brut.")
            warn(f"Pour l'activer :  {APP} install --driver hbpl  (sudo une fois)")
            return c.uri_socket
        if c and 631 in c.ports:
            return c.uri_ipp
        warn(f"Port 9100/631 non ouvert sur {args.ip} — j'essaie quand même (brut 9100).")
        return f"socket://{args.ip}:9100"
    err("Il faut fournir --ip ou --uri.")
    raise SystemExit(2)


def cmd_add(args) -> int:
    uri = _resolve_uri(args)
    driver = get_driver(args.driver) if args.driver else pick_default_driver()

    # Garde-fous selon la stratégie
    if driver.key == "hbpl":
        from .drivers import hbpl_available
        if not hbpl_available():
            err("Le PPD foo2hbpl1 (Dell C1660) n'est pas exposé par lpinfo.")
            err("Installez le paquet :  sudo apt install printer-driver-foo2zjs")
            return 2
    if driver.key in ("ps", "pcl"):
        warn(f"ATTENTION : la C1660w ne parle pas {driver.key.upper()} brut "
             "(vérifié — le flux est jeté silencieusement).")
        warn("Préférez --driver hbpl (le PDL réel de la machine).")
    if driver.key == "xerox32":
        from .vendor_driver import xerox32_ppd_present
        if not xerox32_ppd_present():
            err("Le pilote Xerox 32 bits n'est pas installé.")
            err("Lancez d'abord :  " + APP + " install --driver xerox32")
            return 2

    add_printer(
        name=args.name,
        uri=uri,
        model=driver,
        location=args.location,
        description=args.desc,
        make_default=not args.no_default,
        make_shared=not args.no_share,
    )

    if args.test:
        _ensure_ready(args.name)
        step("Impression d'une page de test …")
        test_page(dest=args.name)
    else:
        info("Pour vérifier :  " + APP + " test")
    return 0


def _color_options(args) -> List[str]:
    """Options couleur/noir-et-blanc (option PPD ColorMode du pilote)."""
    opts = list(getattr(args, "opt", []) or [])
    if getattr(args, "mono", False):
        opts.append("ColorMode=Monochrome")
    elif getattr(args, "color", False):
        opts.append("ColorMode=Color")
    return opts


def cmd_print(args) -> int:
    dest = find_or_use(args.dest)
    if not args.no_wait:
        _ensure_ready(dest, timeout=args.wait_timeout)
    print_files(
        files=args.files,
        dest=dest,
        copies=args.copies,
        title=args.title,
        media=args.media,
        sides=args.sides,
        extra_options=_color_options(args),
    )
    return 0


def cmd_test(args) -> int:
    dest = find_or_use(args.dest)
    if not args.no_wait:
        _ensure_ready(dest, timeout=args.wait_timeout)
    test_page(dest=dest, copies=args.copies, extra_options=_color_options(args))
    return 0


def cmd_wake(args) -> int:
    ip = args.ip
    if not ip:
        dest = find_or_use(None)
        uri = printer_uri(dest)
        ip = ip_from_uri(uri) if uri else None
        if not ip:
            err("Impossible de trouver l'IP (queue non réseau ?). Utilisez --ip.")
            return 2
    step(f"Attente que l'imprimante {ip} soit « Ready » (timeout {args.timeout}s) …")
    st = wait_ready(ip, timeout=args.timeout)
    if st.lower().startswith("ready"):
        ok("Imprimante prête à imprimer.")
        return 0
    err(f"Imprimante pas prête après {args.timeout}s (dernier statut : {st}).")
    return 2


def cmd_status(args) -> int:
    status(dest=args.dest)
    return 0


def cmd_cancel(args) -> int:
    if args.job:
        cancel_job(args.job)
    elif args.all:
        cancel_all(dest=args.dest)
    elif args.dest:
        cancel_all(dest=args.dest)
    else:
        err("Précisez un job, ou utilisez --all / -d <queue>.")
        return 2
    return 0


def cmd_remove(args) -> int:
    name = find_or_use(args.dest) if not args.dest else args.dest
    remove_printer(name)
    return 0


def cmd_default(args) -> int:
    name = find_or_use(args.dest) if not args.dest else args.dest
    set_default(name)
    return 0


_DISPATCH = {
    "install": cmd_install,
    "drivers": cmd_drivers,
    "discover": cmd_discover,
    "add": cmd_add,
    "print": cmd_print,
    "test": cmd_test,
    "wake": cmd_wake,
    "status": cmd_status,
    "cancel": cmd_cancel,
    "remove": cmd_remove,
    "default": cmd_default,
}


def main(argv: Optional[List[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        return _DISPATCH[args.cmd](args)
    except KeyboardInterrupt:
        err("Interrompu.")
        return 130
    except SystemExit as e:
        return int(e.code or 0)
    except Exception as e:  # noqa: BLE001
        err(f"Erreur : {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
