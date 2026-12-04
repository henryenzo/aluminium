# Notice pour Claude Code — projet Aluminium

Ce dépôt sert à répéter un album de reprises. Tu peux avoir à :

1. **installer** l'outillage sur la machine (Windows ou macOS) ;
2. **reconstituer l'audio** des chansons déjà décrites dans `chansons/` ;
3. **ajouter une chanson** de A à Z : version studio, pistes séparées, tonalité, BPM, accords et paroles.

Parle en français à l'utilisateur. Le `README.md` est le guide pour les humains ; ce fichier-ci détaille la procédure et ses pièges.

## Règles

- **Jamais d'audio ni de paroles dans git.** C'est déjà couvert par le `.gitignore` (`original.*`, `stems/`, `paroles.lrc`, `*.mp3`…), mais vérifie `git status` avant chaque commit.
  Seuls `infos.json` et `accords.json` sont versionnés pour chaque chanson.
- **N'affiche pas les paroles** dans la conversation, même pour vérifier : regarde seulement la durée et le nombre de lignes.
- **N'ajoute pas** au dépôt de grilles d'accords ou de tablatures copiées depuis des sites (La Boîte à chansons, Ultimate Guitar…). L'interface a un onglet « Ma partition » où chacun colle sa propre grille.
- **Téléchargement YouTube** : seulement via `outils/aluminium.py`, qui utilise yt-dlp sans cookies ni compte.
  Si YouTube demande une connexion ou une vérification anti-robot, **ne cherche pas à la contourner**. Propose plutôt d'utiliser le fichier du CD de l'utilisateur (`--fichier`).
- Ne committe et ne pousse que si l'utilisateur le demande.

## 1. Installation

Le seul prérequis est **uv** (et Git, déjà là si le dépôt est cloné).
Python, ffmpeg, demucs, PyTorch, yt-dlp et Deno sont déclarés en tête de `outils/aluminium.py` (métadonnées PEP 723).
`uv run` les installe dans un environnement mis en cache **hors du dépôt**. Il ne faut **pas** créer de `.venv` dans le dépôt : l'interface lit le dossier entier, et des milliers de fichiers Python la ralentiraient.

ffmpeg et demucs **n'ont pas besoin d'être installés sur la machine** :

- ffmpeg vient du paquet `imageio-ffmpeg` ;
- demucs est appelé en Python, pas en ligne de commande.

S'ils sont déjà installés, ils ne gênent pas.

Étapes :

1. Vérifie : `uv --version`.
2. Si uv est absent :
   - Windows : `winget install --id astral-sh.uv -e`.
     Sans winget : `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`.
   - macOS : `brew install uv`, ou `curl -LsSf https://astral.sh/uv/install.sh | sh`.
3. Sous Windows, le PATH n'est mis à jour que pour les **nouveaux** terminaux. Si `uv` reste introuvable dans ta session, appelle-le par son chemin complet :
   - `"$LOCALAPPDATA/Microsoft/WinGet/Links/uv.exe"` (installation par winget) ;
   - `"$USERPROFILE/.local/bin/uv.exe"` (installation par le script).

   Tu peux aussi demander à l'utilisateur de relancer Claude Code.
4. Premier lancement, qui installe tout (1 à 3 min, ~1,5 Go) :

   ```bash
   uv run outils/aluminium.py etat
   ```

   uv télécharge lui-même un Python 3.12 ou 3.13 si la machine n'en a pas.

Sous Windows, ton outil Bash est Git Bash : les commandes de ce fichier s'y tapent telles quelles. Utilise des `/` dans les chemins.
Machines non prises en charge : les Mac Intel (PyTorch récent n'y existe plus) et Windows sur ARM (pas de PyTorch sur PyPI).

## 2. Reconstituer les chansons après un clone

```bash
uv run outils/aluminium.py preparer          # toutes les chansons
uv run outils/aluminium.py preparer with-me  # ou seulement certaines
```

`preparer` complète ce qui manque sans rien refaire :

- l'original, téléchargé d'après le champ `youtube` de `infos.json` ;
- les pistes demucs ;
- les paroles (lrclib.net) ;
- les accords, seulement si `accords.json` est absent.

La commande est idempotente : relance-la après une coupure.
Lance-la **en arrière-plan** : elle prend environ 4 min par morceau sur un Mac Apple Silicon (MPS, téléchargement compris), et sans doute plus sur le processeur d'un PC.
Vérifie ensuite avec `uv run outils/aluminium.py etat` : tout doit être à « oui » et les pistes à 6/6.

## 3. Ajouter une chanson (procédure complète)

### a. Trouver la bonne version

```bash
uv run outils/aluminium.py chercher "Artiste - Titre"
```

Cette commande liste les résultats « Titres » de YouTube Music : id, titre, artiste, album, année, durée.
Ce sont des pistes « Provided to YouTube », c'est-à-dire l'audio du disque.

Choisis la **version studio de l'album original** :

- pas un live, un remix, une démo, un « Radio Edit » ni une réédition « Remastered 20xx », sauf si l'utilisateur le demande ;
- en cas de doute, compare l'album et l'année avec la discographie (recherche web), et la durée avec la version connue.

### b. Télécharger et tout préparer

```bash
uv run outils/aluminium.py ajouter "Artiste - Titre" --youtube VIDEO_ID
```

Sans `--youtube`, le premier résultat de la recherche est pris.
Si l'utilisateur a son propre fichier (rip de CD, conseillé quand il l'a) : `--fichier "chemin/vers/fichier.flac"` au lieu de `--youtube`.
Le dossier `chansons/<slug>/` reçoit `original.*`, puis `stems/*.mp3`, `infos.json`, `accords.json` et `paroles.lrc`. Le slug est tiré du titre, et `--slug` permet de le choisir.

### c. Vérifier tonalité, BPM et mesure

C'est l'étape qui demande du jugement. Les valeurs automatiques sont dans `infos.json → analyse_auto` :

- `tonalite`, avec `confiance` et `alternatives` ;
- `bpm` ;
- `accordage_cents`.

Confronte-les à **au moins deux sources web** de tonalité et de tempo pour ce titre (bases de BPM et de tonalité, partitions éditées, tablatures). Puis tranche :

- **Tonalité** : l'erreur la plus fréquente est le relatif (C ↔ Am, Ab ↔ Fm). Tranche avec l'accord de résolution du refrain et l'accord final.
  Notation : `C`, `C#m`, `Bb`, `Fm`… Utilise les dièses ou les bémols selon l'usage de la tonalité (Bb plutôt que A#, F# plutôt que Gb, C#m, Ebm…).
- **BPM** : le tempo automatique est souvent doublé ou divisé par deux. Retiens le tempo de la noire tel que les musiciens le comptent.
- **Mesure** : `"4/4"` par défaut. Pour un ternaire en 6/8 ou 12/8, mets `"mesure": "6/8"` et un BPM à la noire pointée. C'est le cas de With Me (58) : l'analyse suit alors automatiquement la croche, à 2 × BPM.
- **Accordage** : si `accordage_cents` dépasse ±8 ¢, le disque n'est pas à 440 Hz. Il n'y a rien à corriger : le bouton « caler sur 440 Hz » de l'interface s'en sert.

Écris les valeurs retenues à la racine de `infos.json` (`"tonalite"`, `"bpm"`, `"mesure"`), puis **relance l'analyse**, car la détection d'accords s'appuie sur la tonalité et le BPM retenus :

```bash
uv run outils/aluminium.py analyser <slug>
```

Contrôle la ligne « vocabulaire » affichée :

- les accords doivent être plausibles pour la tonalité (diatoniques, plus quelques emprunts) ;
- un vocabulaire touffu (plus de 10 accords) ou des accords hors tonalité partout signalent une mauvaise tonalité ou un mauvais BPM.

Tu peux aussi passer `--tonalite` et `--bpm` directement à `ajouter` si tu les as vérifiés avant.

### d. Paroles

Les paroles viennent de lrclib.net : base libre, paroles synchronisées au format LRC.
Vérifie dans `infos.json → paroles_source` que `duree` est proche de `duree` de la chanson (à ±3 s). Sinon, le minutage sera décalé. L'utilisateur peut aussi régler le décalage dans l'interface (boutons ±).

- `aucune parole trouvée` : ce n'est pas bloquant, l'interface affiche alors la grille seule.
- Pour réessayer : `uv run outils/aluminium.py paroles <slug>`.

### e. Ranger

Champs de `infos.json` :

| Champ | Contenu |
|---|---|
| `ordre` | place dans la liste (attribuée automatiquement) |
| `titre`, `artiste`, `album`, `annee` | identification du morceau |
| `youtube` | id de la version utilisée |
| `duree` | durée en secondes |
| `mesure`, `tonalite`, `bpm` | valeurs retenues |
| `analyse_auto` | valeurs brutes de l'analyse, à ne pas éditer |
| `paroles_source` | provenance des paroles |
| `fichiers` | inventaire des fichiers présents |

- Ajoute la ligne de la chanson au tableau « Tonalités et tempos retenus » du `README.md`.
- Si l'utilisateur veut partager : `git add chansons/<slug>/infos.json chansons/<slug>/accords.json README.md`, commit, push. Vérifie avant que `git status` ne liste aucun fichier audio ni de paroles.

## Autres commandes

| Commande | Effet |
|---|---|
| `etat` | tableau de ce qui est prêt et de ce qui manque |
| `telecharger [slug…]` | originaux manquants, d'après `infos.json` |
| `separer [slug…] [--force]` | pistes demucs (htdemucs_6s, MP3 256 kb/s) ; `--force` refait |
| `analyser [slug…]` | tonalité auto, BPM auto, accords ; réécrit `accords.json` |
| `paroles [slug…]` | paroles lrclib.net |
| `tout [slug…]` | separer + analyser + paroles |

Variables d'environnement utiles :

- `ALUMINIUM_DEVICE=cpu|cuda|mps` impose le processeur de calcul de demucs ;
- `ALUMINIUM_FFMPEG=/chemin/ffmpeg` impose un ffmpeg.

## L'interface

`interface/index.html` est la même page que l'artifact claude.ai (https://claude.ai/artifact/GdNjuSiEFCkhr9MJSsuJug), qui appartient au propriétaire du dépôt.

- Ouverte en local, elle lit le dossier choisi par l'utilisateur. Les presets sont alors stockés dans le navigateur.
- Pour la tester en local, sers le dépôt (`uv run --no-project python -m http.server 8765 --bind 127.0.0.1`) puis ouvre http://127.0.0.1:8765/interface/index.html.
- Si tu la modifies : committe `interface/index.html`. Seul le propriétaire peut republier l'artifact, préviens donc l'utilisateur.
- Dépendances chargées depuis des CDN : soundtouchjs (transposition) et lamejs (export MP3). Il faut une connexion internet.

## Si ça coince

- **Le téléchargement échoue** (yt-dlp périmé, erreur de signature ou « n challenge ») : YouTube change souvent. Avance la date `exclude-newer` en tête de `outils/aluminium.py` à aujourd'hui (format `AAAA-MM-JJT00:00:00Z`) puis relance : uv reconstruit l'environnement avec un yt-dlp récent.
  Si YouTube exige une connexion ou une vérification anti-robot : on s'arrête là et on passe par `--fichier`.
- **`ffmpeg introuvable`** : le script a été lancé hors de `uv run`. Relance-le avec `uv run outils/aluminium.py …`.
- **Séparation lente sur PC** : elle tourne sur le processeur, et c'est normal. Si la machine a une carte NVIDIA (`nvidia-smi` répond) et que l'utilisateur veut accélérer, on peut installer la version CUDA de PyTorch.
  Pour cela, ajoute au bloc `# /// script` une source `[tool.uv.sources]` pour `torch`, avec l'index `https://download.pytorch.org/whl/cu128` et le marqueur `sys_platform == 'win32'`.
  Cette option n'a **pas été testée** :
  - ne la committe pas ;
  - vérifie que `torch.cuda.is_available()` renvoie vrai ;
  - si uv refuse à cause de `exclude-newer`, retire cette ligne le temps de l'essai.
- **Mémoire insuffisante ou erreur GPU pendant demucs** : le script repasse tout seul sur CPU. Sinon, utilise `ALUMINIUM_DEVICE=cpu`.
- **Analyse incohérente** (vocabulaire d'accords absurde) : il y a presque toujours une erreur de tonalité, de BPM ou de mesure dans `infos.json`. Corrige-la, puis relance `analyser`.
- **Environnement corrompu** : `uv cache clean` puis relance. Tout se réinstalle.
