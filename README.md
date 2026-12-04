# Aluminium — album de reprises

Dossier de travail pour un album de reprises (piano + guitare + batterie + voix), avec :

- **un pupitre de répétition** (`interface/index.html`) : lecture avec tonalité et tempo indépendants, pistes séparées (voix, batterie, basse, guitare, piano, reste), paroles synchronisées avec les accords au-dessus, boucle A–B, presets ;
- **un outil de préparation** (`outils/aluminium.py`) : télécharge la version studio, sépare les instruments (demucs), détecte tonalité / BPM / accords et récupère les paroles.

Fonctionne sous **Windows** et **macOS** (Mac Apple Silicon).

> Le dépôt ne contient **ni audio ni paroles** (droits d'auteur) : seulement les réglages (`infos.json`) et les accords détectés (`accords.json`).
> Chacun reconstitue l'audio chez soi avec une commande (voir plus bas). Usage privé : ne redistribuez pas les fichiers audio ni les paroles.

---

## Installation

Il faut seulement **Git** et **uv**. Python, ffmpeg, demucs, PyTorch, yt-dlp, etc. sont installés automatiquement par `uv` au premier lancement, dans un environnement à part qui ne touche pas au reste de la machine.

> **Avec Claude Code** : ouvre Claude Code dans le dossier cloné et dis-lui
> « Lis CLAUDE.md et installe tout comme prévu ». Il suit la notice et fait les étapes ci-dessous.

### Windows (PowerShell)

1. Git (déjà présent si Claude Code est installé) :

   ```powershell
   winget install --id Git.Git -e
   ```

2. uv :

   ```powershell
   winget install --id astral-sh.uv -e
   ```

   Ferme puis rouvre le terminal pour que la commande `uv` soit reconnue.

3. Récupère le dépôt (une fenêtre de connexion GitHub s'ouvre la première fois, le dépôt étant privé) :

   ```powershell
   git clone https://github.com/henryenzo/aluminium.git
   cd aluminium
   ```

### macOS

```bash
brew install uv
git clone https://github.com/henryenzo/aluminium.git
cd aluminium
```

(Sans Homebrew : `curl -LsSf https://astral.sh/uv/install.sh | sh`.)

### Reconstituer les chansons

Depuis le dossier `aluminium` :

```bash
uv run outils/aluminium.py preparer
```

Pour chaque chanson, cela télécharge la version studio, sépare les 6 pistes et récupère les paroles. Les accords et les tonalités sont déjà dans le dépôt, donc ils ne sont pas recalculés.

- Le premier lancement télécharge l'environnement (~1,5 Go, PyTorch compris) et le modèle demucs (~80 Mo).
- Compte environ 4 min par morceau sur un Mac Apple Silicon (téléchargement compris). Sur un PC sans carte graphique NVIDIA configurée, la séparation tourne sur le processeur et prend probablement plus longtemps : prévois une soirée pour les 9 titres.
- Au total, environ 460 Mo pour les 9 titres.

Pour voir où on en est :

```bash
uv run outils/aluminium.py etat
```

---

## Le pupitre (interface)

Deux façons de l'ouvrir :

- **en ligne** (presets partagés entre nous) : https://claude.ai/artifact/GdNjuSiEFCkhr9MJSsuJug. Le propriétaire doit te l'avoir partagé, avec un accès « Contributeur » pour enregistrer des presets ;
- **en local** : ouvre `interface/index.html` dans Chrome ou Edge. Les presets restent alors sur cet ordinateur. Exporte-les et importe-les via « Plus ▾ » pour les échanger.
  Si le changement de tonalité ne se charge pas en ouvrant le fichier directement, sers le dossier avec `uv run --no-project python -m http.server 8765 --bind 127.0.0.1`, puis ouvre http://127.0.0.1:8765/interface/index.html.

Clique **Choisir le dossier Aluminium** et sélectionne le dossier du dépôt (ou son sous-dossier `chansons`), ou glisse-dépose-le sur la page.
Le navigateur dit « importer », mais rien n'est envoyé : tout est lu localement. Il faut rechoisir le dossier à chaque ouverture.

- **Tonalité** : grille des 12 tonalités, ou curseur au demi-ton (ou au cent) près, indépendant du tempo.
  Certains disques ne sont pas accordés à 440 Hz (Sultans of Swing +13 ¢, Karma Police +10 ¢) : « caler sur 440 Hz » corrige l'écart.
- **Tempo** : BPM visés, curseur de 50 à 150 %, raccourcis (75 %, 85 %…). La hauteur ne bouge pas.
- **Reset** revient à l'original, **Save** enregistre les réglages comme preset et **Preset** les rappelle.
  Le menu « Plus ▾ » permet d'exporter ou d'importer `presets.json`, et d'exporter le mix courant en MP3 (avec la tonalité, le tempo et les pistes appliqués ; seulement la boucle si elle est active).
- **Pistes** : morceau complet, sans la voix, voix seule, ou à la carte (case, volume et solo pour chaque instrument).
- **Boucle A–B** : glisse sur la forme d'onde, ou utilise les touches A, B et L.
- **Pupitre (à droite)** :
  - les paroles défilent avec les accords au-dessus, transposés ;
  - la grille est affichée mesure par mesure ;
  - « Ma partition » permet de coller ta propre grille accords/paroles, qui est transposée automatiquement.

Les accords sont **détectés depuis l'audio** (pistes sans voix ni batterie). Ils sont fiables sur les enchaînements simples ; ailleurs, vérifie à l'oreille.

---

## Ajouter une chanson

```bash
uv run outils/aluminium.py chercher "Artiste - Titre"     # vérifier la bonne version (album, année, durée)
uv run outils/aluminium.py ajouter  "Artiste - Titre"     # télécharge + sépare + analyse + paroles
```

- Pour imposer une version précise : `--youtube VIDEO_ID`.
- Pour partir de ton propre fichier (rip de CD) : `--fichier "chemin/vers/le/fichier.flac"`.

Vérifie ensuite `chansons/<nom>/infos.json` : les valeurs automatiques de tonalité et de BPM peuvent se tromper (relatif majeur/mineur, tempo doublé ou divisé par deux).
Corrige-les, puis relance `uv run outils/aluminium.py analyser <nom>` : la détection d'accords s'appuie sur la tonalité et le BPM retenus.
La procédure complète, pensée pour Claude Code, est dans [CLAUDE.md](CLAUDE.md).

Autres commandes : `telecharger`, `separer [--force]`, `analyser`, `paroles`, `tout`. Elles prennent un ou plusieurs noms de dossier, ou rien pour traiter toutes les chansons.

---

## Organisation

```
aluminium/
├── chansons/                un dossier par morceau
│   └── castle-of-glass/
│       ├── infos.json       titre, artiste, tonalité, BPM, mesure, id YouTube   (dans git)
│       ├── accords.json     accords détectés, horodatés                          (dans git)
│       ├── original.m4a     version studio                                       (local)
│       ├── stems/           vocals, drums, bass, guitar, piano, other (.mp3)     (local)
│       └── paroles.lrc      paroles synchronisées (lrclib.net)                   (local)
├── interface/index.html     le pupitre (même page que l'artifact en ligne)
├── outils/aluminium.py      préparation des morceaux
├── enregistrements/         vos prises   (non versionné)
├── mix/                     vos mixages  (non versionné)
├── partitions/              grilles, tablatures, notes
└── CLAUDE.md                notice pour Claude Code
```

## Tonalités et tempos retenus

| Morceau | Tonalité | BPM | Remarque |
|---|---|---|---|
| Sovereign Light Café — Keane | B | 123 | |
| With Me — Sum 41 | E | 58 | 6/8 (≈117 en croches) |
| Sultans of Swing — Dire Straits | Dm | 148 | disque à +13 ¢ |
| CASTLE OF GLASS — Linkin Park | C#m | 108 | |
| BURN IT DOWN — Linkin Park | Am | 110 | |
| Boulevard of Broken Dreams — Green Day | Fm | 83,5 | souvent noté 84 |
| Karma Police — Radiohead | G | 75 | couplets autour de Am–D–G ; disque à +10 ¢ |
| Foreign Language — Nothing But Thieves | Am | 164 | |
| Complicated — Avril Lavigne | F | 78 | |
