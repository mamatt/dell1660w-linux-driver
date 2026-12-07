# AGENTS.md — dell1660w-linux-driver

Contexte court pour qu'un agent IA ne refasse pas les erreurs déjà réglées.
Le README.md contient la doc complète ; ici, seulement les pièges et les faits
contraints.

## Fait central (ne pas se tromper)
- La **Dell C1660w** est un rebranding de la **Xerox Phaser 6000B** (ZjStream,
  laser couleur). **Ce n'est PAS une HP** (le HP M276nw est un faux ami).
- **Le PDL de la C1660w est le HBPL v1.0** (page language Xerox/Dell — même
  famille que Dell 1250c/C1760w, Epson AcuLaser C1700, Xerox CP105b).
  **Vérifié empiriquement (2026-11-01) : elle N'accepte PAS de PostScript ni
  de PCL bruts sur le port 9100** — les flux sont jetés silencieusement
  (aucun job, aucune page), alors que CUPS affiche quand même
  « job-completed-successfully » (trompeur : ça ne prouve que l'envoi des
  octets, pas l'acceptation).
- Le pilote 64 bits correct = **foo2hbpl1** (Dave Coffin, paquet Ubuntu
  `printer-driver-foo2zjs`) + `foomatic-rip` + PPD « Dell C1660
  Foomatic/foo2hbpl1 » (token `Dell-C1660.ppd.gz`). Chaîne :
  PS → ghostscript (pamcmyk32) → foo2hbpl1 → HBPL → socket://IP:9100.
  **Vérifié : imprime en couleur.**
- Serveur web **CentreWare IS** (`EWS-NIC5`, port **80**) ; port IPP **631
  fermé** ici. File jobs de l'imprimante : `http://IP/job/queue.htm` ;
  info : `http://IP/status/infomation.htm` (faute d'orthographe d'origine).
- Variantes du pilote (si besoin de plus de features) :
  `github.com/macos2/HBPLv1.0_Plus-Printer-driver` (rewrite, 300/600/1200 dpi,
  duplex manuel, draft, wake from sleep ; dépend gcc+make+liblcms2-utils).

## Contrainte utilisateur (à respecter)
- **Ne pas** imposer le pilote Xerox 32 bits (`.deb i386`) : il est rejeté,
  fragile sur Linux 64 bits récent, et son lien officiel est mort.
- Stratégie **par défaut** = `--driver hbpl` (foo2hbpl1, 64 bits natif) via
  `socket://IP:9100`. Le pilote Xerox 32 bits n'est qu'un **dernier recours**
  (`--driver xerox32`). Ne PAS proposer `--driver ps` / `--driver pcl` :
  testés, non imprimés.

## Le code
- Paquet Python **stdlib uniquement** (aucune dépendance pip). Ne pas
  introduire de dépendance externe.
- Entrée : `python3 -m dell1660w <cmd>` (ou `./bin/dell1660w <cmd>`).
- Toute commande système passe par `common.run()` ; les commandes
  « à afficher » utilisent `capture=False`, celles à parser `capture=True`.

## CUPS — pièges concrets (vérifiés sur cette machine)
- `lpadmin` est dans `/usr/sbin`. Les commandes d'état sont **`cupsenable` /
  `cupsaccept`** (PAS `enable` / `accept`, absents ici ; `enable` existe mais
  est le binaire systemd — piège).
- **`lpadmin`, `cupsaccept`, `cupsenable` fonctionnent SANS sudo** ici
  (groupe `lpadmin` + politique CUPS 2.4) — `add`/`remove` se testent en
  non-interactif. Seul `cupsctl` (réglages serveur) peut exiger root → le
  code le fait en best-effort (`admin_run` tente l'utilisateur d'abord).
  `sudo -n` prompte (interaction obligatoire) : ne jamais en dépendre.
- **`lpadmin -m <fichier>` refuse les `.ppd.gz`** (« cups-driverd failed to
  get PPD file ») → utiliser le **token foomatic** (`Dell-C1660.ppd.gz`),
  qui résout bien.
- Description d'une imprimante : flag **`-D`** de `lpadmin` (PAS `-u`, qui
  est un access-control legacy — échec « Unknown allow/deny option »).
- **Modèles CUPS qui résolvent** (`lpinfo -m`) :
  - **HBPL (le vrai)** : `Dell-C1660.ppd.gz` → « Dell C1660
    Foomatic/foo2hbpl1 (recommended) » — paquet `printer-driver-foo2zjs`.
  - PS : `drv:///sample.drv/generic.ppd` (résout, mais ne s'imprime PAS ici)
  - PCL : `foomatic-db-compressed-ppds:0/ppd/foomatic-ppd/Generic-PCL_5c_Printer-cljet5.ppd`
    (résout, mais ne s'imprime PAS ici)
  - Driverless : `everywhere` (port 631 fermé ici)

## Imprimantes déjà présentes (ne pas écraser)
- Cette machine a déjà une queue **`C1660w-Color-Printer`** (USB, désactivée).
  Le nom par défaut du projet est **`Dell-C1660w`** (distinct) pour ne pas
  toucher à la queue USB existante.

## Pièges de contenu
- La **page de test PostScript** (`jobs.py::TEST_PAGE_PS`) doit rester du PS
  valide. Toute procédure `{ ... }` **doit** se terminer par `def`. Valider
  avec : `gs -dNOPAUSE -dBATCH -sDEVICE=nullpage fichier.ps` (exit 0).
- Ne pas mettre d'accents dans les chaînes PS (encodage) ; rester ASCII.
- Le PPD `Dell-C1660.ppd.gz` dans `/usr/share/ppd/foo2zjs/` **est le PPD
  correct** (foo2hbpl1, couleur) — c'est LA stratégie par défaut.
  (Ancienne erreur de projet : il était qualifié de « leurre mono » ; faux.)

## Téléchargement du pilote Xerox 32 bits (si vraiment nécessaire)
- Le lien officiel Xerox est mort → utiliser **archive.org** :
  `https://web.archive.org/web/20201026135951id_/https://www.support.xerox.com/download/116065`
- SHA-256 attendu du `.zip` : `3cfe21f7186c3895e63f10d64e095cfdaeb2dda8cf6fd198b6be8e9236336d94`
- Vérifier toujours la SHA-256 avant `dpkg -i`.

## Imprimante non « Ready » (démarrage / veille) — piège vérifié (2026-11-15)
- Après mise sous tension, la machine met **~30-90 s** à être prête ; un job
  reçu avant est **ANNULE par l'imprimante** (Job Time-Out 30 s), alors que
  CUPS affiche « job-completed-successfully ». Vérifier le journal jobs de
  l'imprimante : `http://IP/job/log.htm` (colonne Result : Completed/Cancelled).
- Statut web fiable : `http://IP/status/events.htm` — la colonne **Details**
  (dernier `<font size=-1>…</font>` non vide) vaut **« Ready/Standby »**
  quand c'est bon, ou un message d'erreur/état sinon. Injoignable = éteinte.
- L'outil gère ça : `web_status()` / `wait_ready()` / `ip_from_uri()` dans
  `probe.py` ; commande `wake` ; `print`/`test`/`add --test` attendent
  « Ready » par défaut (90 s, `--no-wait` pour forcer).
- **Solution système : backend CUPS « hbpl »** (`cups/hbpl` →
  `/usr/lib/cups/backend/hbpl`, sudo pour installer). URI de queue :
  `hbpl://IP:9100` — le script attend « Ready » (web) puis `exec` le backend
  `socket`. Tous les clients (Chrome, GNOME, lp) en bénéficient. Env. de
  réglage : `HBPL_TIMEOUT` (90), `HBPL_INTERVAL` (5), `HBPL_DRYRUN=1`
  (affiche le statut sans envoyer). Imprimante éteinte = web injoignable →
  le backend attend le timeout puis délègue quand même (le job échouera,
  CUPS réessaie). `add` choisit `hbpl://` si le backend est installé,
  sinon `socket://` + avertissement.
- **Piège d'invocation CUPS (bug corrigé 2026-12-07)** : dans un backend,
  **`$1` = ID du job, PAS l'URI** — l'URI est dans l'env `DEVICE_URI`
  (et `$2` en copie). La v1 du script lisait `$1` → il sondait `http://<jobid>/`
  pendant les 90 s de timeout, puis « marchait » par hasard car le backend
  socket lit `DEVICE_URI` sans vérifier le schéma. Le script doit donc :
  lire `DEVICE_URI` (repli : chercher `*://*` dans `$@`), et à la délégation
  exporter `DEVICE_URI=socket://IP:port` ET remplacer `$2` s'il est `hbpl://`.
- **Logique 3 états du backend (2026-12-07)** : web vivant → attendre
  « Ready » ; web mort + 9100 ouvert → **veille** : envoi direct (les
  données sur 9100 réveillent la machine) ; web mort + 9100 fermé →
  éteinte/veille profonde : timeout puis délégation quand même.
- **Le « wake up » du pilote HBPLv1.0_Plus (macos2) n'est PAS un check de
  statut** (vérifié dans le code : aucun réseau/attente ; README qui l'avoue).
  Ne pas basculer sur ce pilote pour la fiabilité ; uniquement si besoin de
  1200 dpi / duplex / draft (gcc+make+psicc, non paqueté).

## Noir et blanc (vérifié 2026-12-07)
- Le N/B se pilote par l'option PPD **`ColorMode`** (foomatic) :
  `ColorMode=Monochrome` → `foo2hbpl1-wrapper` **sans** `-c` → gs
  `pgmraw` → noir pur. `ColorMode=Color` → `-c` + `pamcmyk32`.
  Vérifier dans le journal : `journalctl | grep foo2hbpl1-wrapper`
  (présence/absence de `-c`).
- L'attribut IPP **`print-color-mode=monochrome`** (nom exact, minuscules,
  avec tirets) est mappé automatiquement par CUPS/libppd vers
  `ColorMode=Monochrome` (présets auto depuis l'option `ColorMode` du PPD).
  **`PrintColorMode=...` (camelCase, vieux nom) est IGNORÉ** — c'est
  probablement ce que certains clients GUI envoient → N/B demandé mais
  imprimé en couleur.
- L'outil expose `--mono`/`--color` sur `print`/`test` (→ `ColorMode=…`).
- La queue a `ColorMode=Color` par défaut (PPD : Monochrome) ; ne pas
  changer sans demander.

## Style
- Commentaires/CLI en **français**. Garder les messages courts et actionnables.
- Préférer les fonctions pures testables (probe, drivers) ; séparer la lecture
  (sans sudo) de l'écriture (sudo).
