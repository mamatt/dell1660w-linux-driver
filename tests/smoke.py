#!/usr/bin/env python3
"""Test de fumée SANS sudo (ne touche pas CUPS, n'imprime rien).

Lancer :  python3 tests/smoke.py
Vérifie la logique pure : découverte (URIs), choix du pilote, et que la page
de test PostScript est valide (via ghostscript s'il est présent).
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

PASS, FAIL = 0, 0


def check(name, cond):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK]   {name}")
    else:
        FAIL += 1
        print(f"  [KO]   {name}")


def main():
    from dell1660w.probe import Candidate
    from dell1660w.drivers import (
        get_driver,
        pick_default_driver,
        hbpl_available,
    )
    from dell1660w.jobs import TEST_PAGE_PS

    print("== découverte (URIs) ==")
    c = Candidate(address="192.168.1.50", ports=[9100, 631])
    check("uri socket", c.uri_socket == "socket://192.168.1.50:9100")
    check("uri ipp", c.uri_ipp == "ipp://192.168.1.50/printers")

    print("== choix du pilote ==")
    if shutil.which("lpinfo") and hbpl_available():
        check("pilote par défaut = hbpl", pick_default_driver().key == "hbpl")
    else:
        check("pilote par défaut raisonnable",
              pick_default_driver().key in ("hbpl", "xerox32", "everywhere"))
    check("hbpl existe", get_driver("hbpl").model)
    check("ps existe", get_driver("ps").model)
    check("pcl existe", get_driver("pcl").model)
    check("everywhere existe", get_driver("everywhere").model)
    if shutil.which("lpinfo"):
        check("PPD foo2hbpl1 résolu par lpinfo", hbpl_available())

    print("== page de test PostScript ==")
    check("PS contient def (procédure)", "} def" in TEST_PAGE_PS or "}def" in TEST_PAGE_PS)
    gs = shutil.which("gs")
    if gs:
        fd, path = tempfile.mkstemp(suffix=".ps")
        with os.fdopen(fd, "w") as f:
            f.write(TEST_PAGE_PS)
        try:
            r = subprocess.run(
                [gs, "-dNOPAUSE", "-dBATCH", "-dSAFER",
                 "-sDEVICE=nullpage", path],
                capture_output=True,
            )
            check("PS valide (gs nullpage, exit 0)", r.returncode == 0)
        finally:
            os.unlink(path)
    else:
        print("  [SKIP] ghostscript absent, validation PS ignorée")

    print(f"\nRésultat : {PASS} OK, {FAIL} KO")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
