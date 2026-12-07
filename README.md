# pilote_dell — Dell C1660w sous Linux (64 bits, Wi-Fi)

Pilote **Linux 64 bits** pour l'imprimante **Dell C1660w** (qui est un
rebranding de la **Xerox Phaser 6000B**), accessible **en Wi-Fi**.

Le point important : **aucun pilote propriétaire ni binaire 32 bits n'est
requis.** La C1660w parle **HBPL v1.0** (page language propriétaire
Xerox/Dell — même famille que Dell 1250c/C1760w, Epson AcuLaser C1700,
Xerox DocuPrint CP105b). Elle **n'accepte pas** de PostScript ni de PCL
bruts sur le port `9100` (flux jetés silencieusement — vérifié).

On la pilote donc via **CUPS** avec le filtre libre **`foo2hbpl1`**
(paquet `printer-driver-foo2zjs`, 100 % 64 bits) : CUPS convertit le job en
PostScript, Ghostscript le rasterise en CMJN, `foo2hbpl1` l'encode en HBPL
et l'envoie sur le port brut `9100`.

---

## Pourquoi pas le pilote « officiel » Xerox ?

Dell ne fournit **aucun pilote Linux**. Le seul pilote qui marche est celui
de Xerox pour la Phaser 6000/6010, mais :

- c'est un paquet **`.deb i386` (32 bits)** datant de 2011 ;
- il impose des dépendances 32 bits (`libcupsimage2:i386`, `libstdc++6:i386`)
  fragiles sur un Linux 64 bits récent ;
- **le lien de téléchargement Xerox est mort** (support retiré, EOL).

Ce projet évite tout ça. Le pilote Xerox 32 bits reste disponible **en dernier
recours** (`--driver xerox32`, téléchargé via archive.org) mais il n'est pas
la stratégie recommandée.

## Ce que l'imprimante supporte (vérifié)

| Capability | Détail |
|---|---|
| Plateforme | ZjStream, laser couleur, 600 dpi |
| PDL | **HBPL v1.0** (propriétaire Xerox/Dell). **Pas** de PS ni PCL bruts sur le 9100 (testé : rejet silencieux) |
| Réseau | Wi-Fi (pas d'Ethernet), serveur web **CentreWare IS** (`EWS-NIC5`, port `80`), port brut **9100** ; port IPP `631` fermé |
| Couleur | CMJN, 600 dpi |

C'est le filtre libre **foo2hbpl1** qui rend la solution 64 bits possible
sans pilote propriétaire.

---

## Prérequis

- Linux récent 64 bits (testé sur Ubuntu 25.10, mais portable).
- **CUPS** + **cups-filters** + **ghostscript** (présents par défaut sur la
  plupart des distributions ; sinon `python3 -m dell1660w install`).
- Le paquet **`printer-driver-foo2zjs`** (filtre `foo2hbpl1` + PPD
  « Dell C1660 ») : `sudo apt install printer-driver-foo2zjs`
  (`python3 -m dell1660w install` le vérifie).
- Le **backend CUPS « hbpl »** (attente « Ready » systémique) :
  `python3 -m dell1660w install --driver hbpl` (sudo une fois).
- Python 3 (stdlib uniquement — aucune dépendance externe).
- L'imprimante **allumée et connectée au Wi-Fi**, sur le **même
  sous-réseau** que l'ordinateur.

## Démarrage rapide

```bash
# 1. Trouver l'imprimante sur le Wi-Fi (ou donner son IP)
python3 -m dell1660w discover                 # détection automatique (ippfind)
python3 -m dell1660w discover --ip 192.168.1.50   # si vous connaissez l'IP

# 2. La configurer (stratégie HBPL/foo2hbpl1 64 bits par défaut, port 9100)
python3 -m dell1660w add --ip 192.168.1.50 --test

# 3. Imprimer
python3 -m dell1660w print rapport.pdf -n 2
python3 -m dell1660w print assets/exemple.txt --media a4
python3 -m dell1660w status
```

> `add` écrit dans CUPS via `lpadmin` : sur CUPS 2.x, un membre du groupe
> `lpadmin` peut le faire **sans sudo** (vérifié ici). Sinon, l'outil
> réessaie en root.

Vous pouvez aussi utiliser le lanceur : `./bin/dell1660w add --ip …`

## Commandes

| Commande | Rôle |
|---|---|
| `install [--driver hbpl\|ps\|pcl\|everywhere\|xerox32]` | Préparer CUPS + paquet foo2zjs + backend « hbpl » (attente Ready système) ; ou le pilote Xerox 32 bits. |
| `drivers` | Lister les stratégies de pilote. |
| `discover [--ip IP] [--timeout N]` | Trouver l'imprimante sur le réseau. |
| `add --ip IP [--uri URI] [--driver …] [--name N] [--location L] [--desc D] [--no-default] [--no-share] [--test]` | Configurer l'imprimante dans CUPS (Wi-Fi). |
| `print FICHIER… [-n N] [-d QUEUE] [-t TITRE] [--media a4] [--sides …] [--mono\|--color] [-o opt] [--no-wait] [--wait-timeout N]` | Imprimer des fichiers (attend « Ready » par défaut). |
| `test [-d QUEUE] [-n N] [--mono\|--color] [--no-wait] [--wait-timeout N]` | Imprimer une page de test (barres couleur CMJN). |
| `wake [--ip IP] [--timeout N]` | Attendre que l'imprimante annonce « Ready » (démarrage/réveil). |
| `status [-d QUEUE]` | État des imprimantes + jobs. |
| `cancel JOB\|--all [-d QUEUE]` | Annuler des jobs. |
| `remove [-d QUEUE]` | Supprimer la queue. |
| `default [-d QUEUE]` | Définir l'imprimante par défaut. |

Options d'impression courantes : `-n` (copies), `--media a4|letter`,
`--sides two-sided-long-edge`, `-o print-quality=high`, `-o page-range=1-3`.

### Noir et blanc (économiser le toner couleur)

- **Via l'outil** : `--mono` (ou `--color` pour forcer l'inverse) :
  ```bash
  python3 -m dell1660w print rapport.pdf --mono
  ```
  Cela passe l'option PPD `ColorMode=Monochrome` : le filtre `foo2hbpl1`
  est appelé **sans** `-c` → rendu **noir pur** (pgmraw).
- **Depuis la GUI** (Chrome, GNOME…) : le « noir et blanc » du dialogue
  d'impression envoie l'attribut IPP `print-color-mode=monochrome` ; CUPS
  le mappe automatiquement vers `ColorMode=Monochrome` (vérifié). Si une
  application ne le respecte pas, elle utilise un autre attribut :
  forcer alors via la ligne de commande avec `--mono`.

---

## Stratégies de pilote

`dell1660w drivers` les liste. Ordre de préférence :

1. **`hbpl` (défaut, recommandé, vérifié)** — filtre **`foo2hbpl1`**
   (paquet `printer-driver-foo2zjs`) + PPD « Dell C1660 Foomatic/foo2hbpl1 »
   + `socket://IP:9100`. 100 % 64 bits natif, aucun binaire propriétaire.
   C'est **le PDL réel** de la C1660w.
2. **`everywhere`** — *IPP Everywhere* (driverless), si le firmware l'annonce
   (port 631 fermé sur la machine testée).
3. **`ps` / `pcl`** — PPD PostScript ou PCL génériques. **Testés : non
   imprimés** (l'imprimante jette ces flux bruts silencieusement). À n'utiliser
   que pour du diagnostic.
4. **`xerox32`** — Pilote Xerox 32 bits (i386). **Dernier recours** : installe
   l'architecture i386 + dépendances + le `.deb` (téléchargé depuis
   archive.org, contrôle SHA-256). À éviter sur un système 64 bits récent.

> Variante du pilote avec plus de features (1200 dpi, duplex manuel, draft) :
> <https://github.com/macos2/HBPLv1.0_Plus-Printer-driver> (rewrite récent de
> foo2hbpl1, à compiler avec gcc+make+psicc). **À noter** : son « wake up »
> ne vérifie pas le statut de la machine avant l'envoi (avoué dans son
> README) — l'attente « Ready » de cet outil (`wake`, auto avant
> `print`/`test`) est la solution fiable au problème de démarrage.

## Comment ça marche (architecture)

```
fichier (PDF/image/texte)
        │  lp  (ou Chrome, GNOME, …)
        ▼
  CUPS (spooler)
        │  cups-filters + Ghostscript  →  PostScript  →  raster CMJN
        │  foomatic-rip + foo2hbpl1    →  HBPL v1.0
        ▼
  backend CUPS « hbpl »  →  attend « Ready » (web de l'imprimante)
        │                  puis délègue au backend socket
        ▼
  socket://IP:9100  (port brut, fiable)
        ▼
  Dell C1660w / Xerox Phaser 6000B  →  moteur HBPL  →  impression couleur
```

Le backend « hbpl » (`cups/hbpl`, installé dans
`/usr/lib/cups/backend/hbpl`) rend l'attente « Ready » **systémique** :
toutes les applications (Chrome, GNOME, `lp`) attendent que l'imprimante
soit prête avant l'envoi, et plus seulement l'outil `dell1660w`.

Logique d'attente du backend (3 états) :
- **web vivant** (`http://IP/status/events.htm`) → attend « Ready »
  (démarrage / calibration, ~30-90 s) ;
- **web mort mais port 9100 ouvert** → la machine est en **veille** :
  envoi immédiat (les données reçues sur 9100 la réveillent) ;
- **web mort et 9100 fermé** → éteinte ou veille profonde : attend le
  timeout (`HBPL_TIMEOUT`, 90 s) puis délègue quand même (le job échouera
  et CUPS réessaiera).

- **Port brut `9100`** (`socket://`) : le plus fiable pour cette imprimante.
  C'est le mode classique « raw » des imprimantes réseau.
- **IPP** : le port `631` est **fermé** sur la machine testée — inutile
  d'essayer `--uri ipp://IP/printers`.
- **Piège** : CUPS affiche « job-completed-successfully » même quand
  l'imprimante jette le flux (mauvais PDL). Pour savoir si c'est vraiment
  imprimé, regardez la file de **l'imprimante** :
  `http://IP/job/queue.htm` (CentreWare IS).

## Dépannage

- **`discover` ne trouve rien.** L'imprimante est-elle allumée, connectée au
  Wi-Fi, sur le même sous-réseau ? Donnez son IP : `discover --ip 192.168.x.x`
  (IP visible dans le navigateur à `http://IP/` → CentreWare IS).
- **La queue est créée mais rien n'imprime.** Vérifiez `dell1660w status`,
  puis `dell1660w test`. Si rien ne sort **et** que la file de l'imprimante
  (`http://IP/job/queue.htm`) reste « No Job » : le PDL n'est pas accepté →
  la queue utilise un mauvais modèle. Repointez sur le bon :
  `lpadmin -p <QUEUE> -m "Dell-C1660.ppd.gz"` (ou `add --ip IP --driver hbpl`).
  Vérifiez aussi que le port 9100 répond : `nc -vz IP 9100`
  (ou `discover --ip IP`).
- **CUPS dit « completed » mais rien ne sort.** C'est le piège du PDL
  inconnu (PS/PCL bruts) : l'envoi des octets a réussi, l'imprimante a tout
  jeté. Cf. point précédent.
- **Décalage / rognure en haut de page.** Le PPD foo2hbpl1 est en *Letter*
  par défaut alors que le bac est en *A4* : le raster est ré-échelonné et le
  haut de page est coupé. Corriger : `lpadmin -p <QUEUE> -o PageSize=A4`
  (la commande `add` le fait désormais automatiquement).
- **L'imprimante vient d'être allumée (ou sort de veille) : le job est
  annulé / rien ne sort.** Pendant son démarrage (~30-90 s), l'imprimante
  **annule** les jobs reçus (timeout job 30 s) ; CUPS affiche quand même
  « completed ». Deux niveaux de protection :
  - **Système** : le backend « hbpl » (URI `hbpl://IP:9100`) attend « Ready »
    avant de transmettre — Chrome, GNOME et `lp` en bénéficient tous.
    Installer : `python3 -m dell1660w install --driver hbpl`, puis
    `lpadmin -p <QUEUE> -v "hbpl://IP:9100"`.
  - **Outil** : `print`/`test` attendent aussi « Ready » (statut lu sur
    `http://IP/status/events.htm`) ; `python3 -m dell1660w wake` pour
    forcer l'attente à la main.
- **Couleur qui manque / tons bizarres.** La conversion CMJN est faite par
  Ghostscript + foo2hbpl1. Pour plus de contrôle (1200 dpi, qualité), voir la
  variante `HBPLv1.0_Plus` (lien ci-dessus) ou `--driver xerox32`.
- **L'imprimante était en USB et vous voulez le Wi-Fi.** Créez une nouvelle
  queue Wi-Fi avec `add` (le nom par défaut `Dell-C1660w` est distinct de la
  queue USB existante). Supprimez l'ancienne avec `remove -d <nom-usb>` si
  besoin.
- **Droits refusés sur lpadmin.** L'utilisateur doit être root ou dans le
  groupe `lpadmin`.

## Source du pilote Xerox 32 bits (pour référence)

Le lien officiel Xerox est mort. Source archivée (utilisée par
`install --driver xerox32`) :

- URL : `https://web.archive.org/web/20201026135951id_/https://www.support.xerox.com/download/116065`
- SHA-256 : `3cfe21f7186c3895e63f10d64e095cfdaeb2dda8cf6fd198b6be8e9236336d94`
- Contient : `deb_1.01_20110210/xerox-phaser-6000-6010_1.0-1_i386.deb`

## Structure du projet

```
pilote_dell/
├── README.md               ← ce fichier
├── AGENTS.md               ← notes pour les agents IA (contexte & pièges)
├── bin/dell1660w           ← lanceur (ajoute le projet au PYTHONPATH)
├── assets/                 ← exemples imprimables (texte + PDF)
│   ├── exemple.txt
│   └── sample.pdf
└── dell1660w/              ← paquet Python (stdlib uniquement)
    ├── __init__.py         ← version
    ├── __main__.py         ← `python3 -m dell1660w`
    ├── cli.py              ← commandes (argparse) + dispatch
    ├── common.py           ← run(), journalisation, couleurs, sudo
    ├── drivers.py          ← stratégies de pilote + choix du modèle CUPS
    ├── probe.py            ← découverte réseau (ippfind + sonde TCP)
    ├── configure.py        ← lpadmin : ajouter / défaut / activer / supprimer
    ├── jobs.py             ← lp / lpstat / cancel + page de test PS générée
    └── vendor_driver.py    ← pilote Xerox 32 bits (téléchargement + install)
```
