"""Impression, état, page de test, annulation (lp / lpstat / cancel).

La page de test est un PostScript généré à la volée : pas de binaire à
embarquer. Elle dessine des barres de couleurs CMJN pour vérifier que le
moteur couleur de la Phaser 6000B fonctionne.
"""
from __future__ import annotations

import os
import tempfile
from typing import List, Optional, Sequence

from .common import err, info, ok, run, step, warn

# PostScript minimal et auto-suffisant (ASCII, sans accent) pour la page test.
TEST_PAGE_PS = r"""%!PS-Adobe-3.0
%%Title: Dell C1660w test page
%%Creator: dell1660w
%%Orientation: Portrait
%%Pages: 1
%%PageOrder: Ascend
%%EndComments
/bar {
  /h exch def /w exch def /y exch def /x exch def
  newpath
  x y moveto
  x w add y lineto
  x w add y h add lineto
  x y h add lineto
  closepath
  fill
} def
% Marge haute ~35 pt (zone imprimeable des lasers) ; tient sur A4 (842) et Letter (792)
/Helvetica findfont 18 scalefont setfont
1 0 0 setrgbcolor
60 755 moveto (Dell C1660w  -  Xerox Phaser 6000B) show
0 0 0 setrgbcolor
/Helvetica findfont 12 scalefont setfont
60 730 moveto (Pilote 64 bits - foo2hbpl1 (HBPL) via port 9100) show
60 713 moveto (Si les barres ci-dessous sont en couleur, tout fonctionne.) show
0 0 0     setrgbcolor   60 640 100 40 bar
0 0 1     setrgbcolor  170 640 100 40 bar
0 1 0     setrgbcolor  280 640 100 40 bar
1 1 0     setrgbcolor  390 640 100 40 bar
1 0 0     setrgbcolor  500 640 100 40 bar
1 0 1     setrgbcolor   60 580 100 40 bar
0 1 1     setrgbcolor  170 580 100 40 bar
0.5 0.5 0.5 setrgbcolor 280 580 100 40 bar
1 1 1     setrgbcolor  390 580 100 40 bar
0 0 0 setrgbcolor
/Helvetica findfont 10 scalefont setfont
60 545 moveto (K   B   V   J   R) show
60 485 moveto (M   C   Gris   Blanc) show
showpage
%%EOF
"""


def _write_test_ps() -> str:
    fd, path = tempfile.mkstemp(prefix="dell1660w_test_", suffix=".ps")
    with os.fdopen(fd, "w", encoding="ascii") as f:
        f.write(TEST_PAGE_PS)
    return path


def print_files(
    files: Sequence[str],
    dest: Optional[str] = None,
    copies: int = 1,
    title: Optional[str] = None,
    media: Optional[str] = None,
    sides: Optional[str] = None,
    extra_options: Optional[Sequence[str]] = None,
) -> None:
    """Imprimer des fichiers avec `lp`."""
    missing = [f for f in files if not os.path.exists(f)]
    if missing:
        err("Fichier(s) introuvable(s) : " + ", ".join(missing))
        raise SystemExit(2)

    cmd = ["lp"]
    if dest:
        cmd += ["-d", dest]
    if copies > 1:
        cmd += ["-n", str(copies)]
    if title:
        cmd += ["-t", title]
    if media:
        cmd += ["-o", f"media={media}"]
    if sides:
        cmd += ["-o", f"sides={sides}"]
    for opt in extra_options or []:
        cmd += ["-o", opt]
    cmd += list(files)
    run(cmd, capture=False)
    ok("Job déposé.")
    info("Suivi avec : lpstat -o   (ou  python3 -m dell1660w status)")


def test_page(dest: Optional[str] = None, copies: int = 1,
              extra_options: Optional[Sequence[str]] = None) -> None:
    """Générer et imprimer la page de test PS."""
    path = _write_test_ps()
    try:
        print_files([path], dest=dest, copies=copies, title="Page de test Dell C1660w",
                    extra_options=extra_options)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def status(dest: Optional[str] = None) -> None:
    """Afficher l'état des imprimantes et des jobs en cours."""
    step("Imprimantes :")
    run(["lpstat", "-p"], check=False, capture=False)
    d = default_printer_name()
    if d:
        ok(f"Imprimante par défaut : {d}")
    else:
        warn("Aucune imprimante par défaut.")
    if dest:
        step(f"Jobs de « {dest} » :")
        run(["lpstat", "-l", "-o", dest], check=False, capture=False)
    else:
        step("Jobs en attente (toutes queues) :")
        run(["lpstat", "-o"], check=False, capture=False)


def default_printer_name() -> Optional[str]:
    from .configure import default_printer
    return default_printer()


def cancel_all(dest: Optional[str] = None) -> None:
    if dest:
        run(["cancel", "-d", dest])
    else:
        run(["cancel", "-a"])
    ok("Jobs annulés.")


def cancel_job(job: str) -> None:
    run(["cancel", job])
    ok(f"Job {job} annulé.")
