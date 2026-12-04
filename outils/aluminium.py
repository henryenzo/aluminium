#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = [
#   "yt-dlp[default]>=2026.11.23",  # téléchargement YouTube (+ yt-dlp-ejs)
#   "deno>=2.5",                     # moteur JavaScript exigé par yt-dlp pour YouTube
#   "imageio-ffmpeg>=0.6",           # ffmpeg embarqué : rien à installer sur la machine
#   "demucs>=4.1",                   # séparation des pistes (htdemucs_6s)
#   "torch>=2.5",
#   "librosa>=0.11",                 # tonalité, BPM, accords
#   "numpy>=2.1",
# ]
#
# [tool.uv]
# # Versions figées à cette date (celles testées). Si YouTube casse le téléchargement,
# # avancer la date à aujourd'hui pour récupérer un yt-dlp récent (voir CLAUDE.md).
# exclude-newer = "2026-12-05T00:00:00Z"
# ///
"""
Aluminium — préparation des chansons pour le pupitre de répétition.

Toutes les commandes se lancent depuis la racine du dépôt, identiques sur macOS et Windows :

  uv run outils/aluminium.py etat                                   # ce qui est prêt / ce qui manque
  uv run outils/aluminium.py preparer                               # complète tout ce qui manque
  uv run outils/aluminium.py chercher "Keane - Sovereign Light Café" # résultats YouTube Music (id, album, année)
  uv run outils/aluminium.py ajouter "Keane - Sovereign Light Café" # nouvelle chanson, de A à Z
  uv run outils/aluminium.py ajouter "Artiste - Titre" --youtube VIDEO_ID
  uv run outils/aluminium.py ajouter "Artiste - Titre" --fichier "C:/chemin/rip-du-cd.flac"
  uv run outils/aluminium.py telecharger [slug ...]                 # original manquant (via infos.json)
  uv run outils/aluminium.py separer     [slug ...] [--force]       # pistes demucs
  uv run outils/aluminium.py analyser    [slug ...]                 # BPM, tonalité, accords (réécrit)
  uv run outils/aluminium.py paroles     [slug ...]                 # paroles synchronisées (lrclib.net)
  uv run outils/aluminium.py tout        [slug ...]                 # separer + analyser + paroles

Chaque chanson vit dans chansons/<slug>/ :
  original.m4a|mp3…  le morceau complet                 (personnel, jamais dans git)
  stems/*.mp3        pistes séparées par demucs          (personnel, jamais dans git)
  paroles.lrc        paroles synchronisées               (personnel, jamais dans git)
  infos.json         titre, artiste, BPM, tonalité…      (dans git, modifiable à la main)
  accords.json       accords détectés, horodatés         (dans git)
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SONGS = ROOT / "chansons"
AUDIO_EXT = (".m4a", ".mp3", ".wav", ".flac", ".ogg", ".aac", ".opus", ".webm")
STEMS = ["vocals", "drums", "bass", "guitar", "piano", "other"]
MODEL = "htdemucs_6s"
NOTES_SHARP = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
NOTES_FLAT = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
# Tonalités habituellement écrites en bémols
FLAT_MAJOR = {"F", "Bb", "Eb", "Ab", "Db", "Gb"}
FLAT_MINOR = {"D", "G", "C", "F", "Bb", "Eb"}


# ----------------------------------------------------------------- utilitaires
def slugify(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def load_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def original_file(folder):
    for ext in AUDIO_EXT:
        p = folder / f"original{ext}"
        if p.exists():
            return p
    if not folder.exists():
        return None
    for p in sorted(folder.iterdir()):
        if p.is_file() and p.suffix.lower() in AUDIO_EXT:
            return p
    return None


def has_stems(folder):
    return all((folder / "stems" / f"{s}.mp3").exists() for s in STEMS)


def has_lyrics(folder):
    return (folder / "paroles.lrc").exists() or (folder / "paroles.txt").exists()


def song_folders(slugs):
    if slugs:
        missing = [s for s in slugs if not (SONGS / s).is_dir()]
        if missing:
            sys.exit("Dossier(s) introuvable(s) dans chansons/ : " + ", ".join(missing))
        return [SONGS / s for s in slugs]
    return sorted(p for p in SONGS.iterdir() if p.is_dir() and not p.name.startswith(("_", ".")))


def ffmpeg():
    """ffmpeg embarqué (imageio-ffmpeg), sinon celui du système."""
    exe = os.environ.get("ALUMINIUM_FFMPEG")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        exe = shutil.which("ffmpeg")
        if exe:
            return exe
    sys.exit("ffmpeg introuvable : lance le script avec « uv run outils/aluminium.py … » (il l'installe tout seul).")


def child_env():
    """Environnement des sous-processus : UTF-8 partout, et les exécutables de l'environnement
    (deno pour yt-dlp) en tête du PATH, sur macOS comme sur Windows."""
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    return env


def ytdlp(*args, capture=True, check=False):
    cmd = [sys.executable, "-m", "yt_dlp", "--ffmpeg-location", ffmpeg(), *args]
    return subprocess.run(cmd, env=child_env(), check=check, capture_output=capture,
                          text=True, encoding="utf-8", errors="replace")


# ----------------------------------------------------------------- téléchargement
def watch_url(video_id):
    return f"https://www.youtube.com/watch?v={video_id}"


def search_youtube(query, n=1):
    """Identifiants des premiers résultats « Titres » de YouTube Music (versions album, « Provided to YouTube »)."""
    url = "https://music.youtube.com/search?q=" + urllib.parse.quote_plus(query) + "#songs"
    r = ytdlp("--flat-playlist", "--playlist-end", str(n), "--print", "id", url)
    out = r.stdout.split()
    if not out and r.stderr.strip():
        print(r.stderr.strip()[-800:])
    return out


def find_youtube(query):
    out = search_youtube(query, 1)
    return out[0] if out else None


def video_info(video_id):
    meta = ytdlp("--skip-download", "--no-warnings", "-J", watch_url(video_id))
    try:
        return json.loads(meta.stdout) if meta.returncode == 0 and meta.stdout.strip() else {}
    except json.JSONDecodeError:
        return {}


def download(folder, video_id):
    folder.mkdir(parents=True, exist_ok=True)
    info = video_info(video_id)
    print(f"  téléchargement YouTube {video_id}…")
    r = ytdlp("-q", "--no-warnings", "--no-playlist", "-f", "bestaudio[ext=m4a]/bestaudio",
              "-o", str(folder / "original.%(ext)s"), watch_url(video_id))
    if r.returncode != 0 or not original_file(folder):
        print(r.stderr.strip()[-1500:])
        sys.exit("Échec du téléchargement (voir CLAUDE.md, section « Si ça coince »).")
    return info


def fetch_original(folder):
    """Télécharge l'original d'une chanson déjà décrite (infos.json → youtube)."""
    if original_file(folder):
        return False
    vid = (load_json(folder / "infos.json", {}) or {}).get("youtube")
    if not vid:
        print("  pas d'original et pas d'identifiant YouTube dans infos.json : ajoute le fichier à la main")
        return False
    download(folder, vid)
    return True


# ----------------------------------------------------------------- séparation
def _decode_stereo(path, sr=44100):
    """Décode n'importe quel fichier audio en float32 stéréo (2, n) via ffmpeg."""
    import numpy as np
    raw = subprocess.run([ffmpeg(), "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "2",
                          "-ar", str(sr), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).T.copy()


def pick_device():
    import torch
    if torch.cuda.is_available():
        return "cuda"
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def separate(folder, force=False):
    """demucs htdemucs_6s → stems/{vocals,drums,bass,guitar,piano,other}.mp3 (256 kb/s).
    Mêmes réglages que « demucs -n htdemucs_6s --mp3 --mp3-bitrate 256 » (shifts 1, overlap 0.25)."""
    if has_stems(folder) and not force:
        print("  pistes déjà séparées")
        return
    src = original_file(folder)
    if not src:
        print("  pas de fichier original : rien à séparer")
        return
    import torch
    from demucs.api import Separator
    from demucs.audio import save_audio
    device = os.environ.get("ALUMINIUM_DEVICE") or pick_device()
    print(f"  demucs {MODEL} sur {device}…")
    wav = torch.from_numpy(_decode_stereo(src))
    try:
        sep = Separator(model=MODEL, device=device, progress=True)
        _, stems = sep.separate_tensor(wav, 44100)
    except RuntimeError as e:  # GPU indisponible ou mémoire insuffisante : on repasse sur CPU
        if device == "cpu":
            raise
        print(f"  {device} a échoué ({str(e).splitlines()[0][:120]}) : nouvel essai sur CPU")
        sep = Separator(model=MODEL, device="cpu", progress=True)
        _, stems = sep.separate_tensor(wav, 44100)
    out = folder / "stems"
    out.mkdir(exist_ok=True)
    for name, source in stems.items():
        save_audio(source.cpu(), str(out / f"{name}.mp3"), samplerate=sep.samplerate,
                   bitrate=256, clip="rescale", preset=2)
    infos = load_json(folder / "infos.json", {})
    if infos:
        infos["fichiers"] = files_of(folder)
        save_json(folder / "infos.json", infos)
    print("  pistes : " + ", ".join(sorted(stems)))


# ----------------------------------------------------------------- analyse audio
def _load(path, sr):
    """Décode n'importe quel fichier audio en mono float32 via ffmpeg."""
    import numpy as np
    raw = subprocess.run([ffmpeg(), "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1",
                          "-ar", str(sr), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


KS_MAJOR = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
KS_MINOR = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]


def key_name(tonic, mode):
    flats = (NOTES_FLAT[tonic] in FLAT_MAJOR) if mode == "major" else (NOTES_FLAT[tonic] in FLAT_MINOR)
    name = (NOTES_FLAT if flats else NOTES_SHARP)[tonic]
    return name + ("m" if mode == "minor" else "")


def estimate_key(chroma_mean):
    import numpy as np
    best = []
    for mode, prof in (("major", KS_MAJOR), ("minor", KS_MINOR)):
        for t in range(12):
            r = np.corrcoef(chroma_mean, np.roll(prof, t))[0, 1]
            best.append((r, t, mode))
    best.sort(reverse=True)
    return best


def chord_templates():
    """24 accords majeurs/mineurs, pondérés (fondamentale > quinte > tierce)."""
    import numpy as np
    names, mats, roots, quals = [], [], [], []
    shapes = {"": [0, 4, 7], "m": [0, 3, 7]}
    for q, ivs in shapes.items():
        for r in range(12):
            v = np.zeros(12)
            for i, iv in enumerate(ivs):
                v[(r + iv) % 12] = [1.0, 0.8, 0.9][i]
            names.append((r, q))
            mats.append(v / np.linalg.norm(v))
            roots.append(r)
            quals.append(q)
    return names, np.array(mats), np.array(roots), quals


def detect_chords(folder, tonic, mode, sr=22050, hop=2048, bpm=None):
    import librosa
    import numpy as np
    stems = folder / "stems"
    harm_files = [stems / f"{s}.mp3" for s in ("guitar", "piano", "other", "bass")]
    if all(p.exists() for p in harm_files):
        y = sum(_load(p, sr) for p in harm_files[:3])
        yb = _load(harm_files[3], sr)
        n = min(len(y), len(yb))
        y, yb = y[:n], yb[:n]
        y_full = y + yb
        drums = _load(stems / "drums.mp3", sr)[:n] if (stems / "drums.mp3").exists() else y_full
    else:
        y_full = _load(original_file(folder), sr)
        y = librosa.effects.harmonic(y_full)
        yb = y
        drums = y_full

    tuning = librosa.estimate_tuning(y=y_full, sr=sr)
    chroma = librosa.feature.chroma_cqt(y=y_full, sr=sr, hop_length=hop, tuning=tuning, n_octaves=6,
                                        fmin=librosa.note_to_hz("C2"))
    bass = librosa.feature.chroma_cqt(y=yb, sr=sr, hop_length=hop, tuning=tuning, n_octaves=2,
                                      fmin=librosa.note_to_hz("C1"))
    rms = librosa.feature.rms(y=y_full, frame_length=hop * 2, hop_length=hop)[0]

    onset = librosa.onset.onset_strength(y=drums + 0.3 * y_full, sr=sr, hop_length=512)
    # le BPM connu (infos.json) guide le suivi de temps : évite les tempos à 2/3 ou 3/2
    tempo, beats = librosa.beat.beat_track(onset_envelope=onset, sr=sr, hop_length=512,
                                           start_bpm=float(bpm) if bpm else 120.0, tightness=200 if bpm else 100)
    beat_times = librosa.frames_to_time(beats, sr=sr, hop_length=512)
    beat_frames = librosa.time_to_frames(beat_times, sr=sr, hop_length=hop)
    beat_frames = np.unique(np.clip(beat_frames, 0, chroma.shape[1] - 1))

    C = librosa.util.sync(chroma, beat_frames, aggregate=np.median)
    B = librosa.util.sync(bass, beat_frames, aggregate=np.median)
    E = librosa.util.sync(rms[None, :], beat_frames, aggregate=np.mean)[0]
    seg_times = librosa.frames_to_time(np.concatenate([[0], beat_frames, [chroma.shape[1]]]), sr=sr, hop_length=hop)
    seg_times = seg_times[: C.shape[1] + 1]

    names, T, roots, quals = chord_templates()
    Cn = C / (np.linalg.norm(C, axis=0, keepdims=True) + 1e-9)
    Bn = B / (B.max(axis=0, keepdims=True) + 1e-9)
    score = T @ Cn                                   # (24, n)
    score += 0.25 * Bn[roots, :]                     # la basse joue souvent la fondamentale

    # a priori tonal : accords diatoniques favorisés (+ emprunts fréquents en rock)
    major_scale = [0, 2, 4, 5, 7, 9, 11]
    rel = tonic if mode == "major" else (tonic + 3) % 12
    diatonic = {((rel + d) % 12, q) for d, q in zip(major_scale, ["", "m", "m", "", "", "m", "dim"])}
    borrowed = {((rel + 10) % 12, ""), ((rel + 5) % 12, "m"), ((rel + 3) % 12, ""), ((rel + 8) % 12, "")}
    if mode == "minor":
        # en rock, IV et V majeurs sont aussi courants que iv et v (et les power chords n'ont pas de tierce)
        diatonic |= {((tonic + 7) % 12, ""), ((tonic + 5) % 12, "")}
    prior = np.array([0.08 if (r, q) in diatonic else (0.03 if (r, q) in borrowed else -0.06)
                      for r, q in names])
    score += prior[:, None]

    # Viterbi : un accord tient en général plusieurs temps
    n_states, n = score.shape
    stay, beta = 0.0, 12.0
    log_e = beta * score
    trans = np.full((n_states, n_states), -2.2)
    np.fill_diagonal(trans, stay)
    dp = log_e[:, 0].copy()
    back = np.zeros((n_states, n), dtype=int)
    for t in range(1, n):
        cand = dp[:, None] + trans
        back[:, t] = cand.argmax(axis=0)
        dp = cand.max(axis=0) + log_e[:, t]
    path = [int(dp.argmax())]
    for t in range(n - 1, 0, -1):
        path.append(back[path[-1], t])
    path = path[::-1]

    silent = E < 0.08 * np.median(E)
    flats = key_name(tonic, mode).rstrip("m") in (FLAT_MAJOR | FLAT_MINOR) and "#" not in key_name(tonic, mode)
    segments = []
    for i, s in enumerate(path):
        r, q = names[s]
        label = "N" if silent[i] else (NOTES_FLAT if flats else NOTES_SHARP)[r] + q
        start, end = float(seg_times[i]), float(seg_times[i + 1]) if i + 1 < len(seg_times) else float(seg_times[i])
        if segments and segments[-1][2] == label:
            segments[-1][1] = end
        else:
            segments.append([start, end, label])
    # fusionne les accords isolés d'un seul temps dans leur voisin
    beat_len = float(np.median(np.diff(seg_times))) if len(seg_times) > 2 else 0.5
    cleaned = []
    for seg in segments:
        if cleaned and seg[1] - seg[0] < beat_len * 0.9:
            cleaned[-1][1] = seg[1]
            continue
        if cleaned and cleaned[-1][2] == seg[2]:
            cleaned[-1][1] = seg[1]
        else:
            cleaned.append(seg)
    return {
        "methode": "auto (chroma + HMM sur les pistes sans voix ni batterie) — à vérifier à l'oreille",
        "accordage_cents": round(float(tuning) * 100, 1),
        "tempo_detecte": round(float(np.atleast_1d(tempo)[0]), 1),
        "temps": [round(float(t), 3) for t in beat_times],
        "accords": [{"debut": round(a, 3), "fin": round(b, 3), "accord": c} for a, b, c in cleaned],
    }


def analyse(folder):
    import librosa
    import numpy as np
    infos = load_json(folder / "infos.json", {})
    src = original_file(folder)
    if not src:
        print("  pas de fichier original : rien à analyser")
        return
    sr = 22050
    y = _load(src, sr)
    infos["duree"] = round(len(y) / sr, 2)
    tuning = librosa.estimate_tuning(y=y, sr=sr)
    chroma = librosa.feature.chroma_cqt(y=librosa.effects.harmonic(y), sr=sr, tuning=tuning)
    ranking = estimate_key(chroma.mean(axis=1))
    r, t, m = ranking[0]
    auto = {"tonalite": key_name(t, m), "confiance": round(float(r), 3),
            "alternatives": [key_name(tt, mm) for _, tt, mm in ranking[1:3]],
            "accordage_cents": round(float(tuning) * 100, 1)}
    tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
    auto["bpm"] = round(float(np.atleast_1d(tempo)[0]), 1)
    infos["analyse_auto"] = auto
    infos.setdefault("bpm", auto["bpm"])
    infos.setdefault("tonalite", auto["tonalite"])
    print(f"  auto : {auto['tonalite']} ({auto['confiance']}) · {auto['bpm']} BPM · accordage {auto['accordage_cents']} cents"
          f" | retenu : {infos['tonalite']} · {infos['bpm']} BPM")

    tonic_name = infos["tonalite"].rstrip("m")
    tonic = (NOTES_SHARP.index(tonic_name) if tonic_name in NOTES_SHARP else NOTES_FLAT.index(tonic_name))
    mode = "minor" if infos["tonalite"].endswith("m") else "major"
    bpm = infos.get("bpm")
    if bpm and str(infos.get("mesure", "")).endswith("/8"):
        bpm = bpm * 2  # mesure composée (6/8…) : on suit une pulsation deux fois plus rapide que la noire pointée
    chords = detect_chords(folder, tonic, mode, bpm=bpm)
    save_json(folder / "accords.json", chords)
    distinct = sorted({c["accord"] for c in chords["accords"]} - {"N"})
    print(f"  {len(chords['accords'])} accords détectés · vocabulaire : {' '.join(distinct)}")
    infos["fichiers"] = files_of(folder)
    save_json(folder / "infos.json", infos)


def files_of(folder):
    src = original_file(folder)
    stems = sorted(p.stem for p in (folder / "stems").glob("*.mp3")) if (folder / "stems").exists() else []
    return {
        "original": src.name if src else None,
        "pistes": stems,
        "paroles": next((p.name for p in (folder / "paroles.lrc", folder / "paroles.txt") if p.exists()), None),
        "accords": "accords.json" if (folder / "accords.json").exists() else None,
    }


# ----------------------------------------------------------------- paroles
def lyrics(folder):
    """Récupère les paroles synchronisées depuis lrclib.net (base libre et gratuite)."""
    infos = load_json(folder / "infos.json", {})
    artist, title = infos.get("artiste"), infos.get("titre")
    if not artist or not title:
        print("  infos.json sans artiste/titre : ignoré")
        return
    album, duration = infos.get("album") or "", infos.get("duree")
    headers = {"User-Agent": "Aluminium-repetition/1.0"}

    def get(url):
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode("utf-8"))

    try:
        q = urllib.parse.urlencode({"track_name": title, "artist_name": artist})
        results = get("https://lrclib.net/api/search?" + q)
    except Exception as e:  # noqa: BLE001
        print("  lrclib injoignable :", e)
        return
    synced = [r for r in results if r.get("syncedLyrics")]
    pool = synced or [r for r in results if r.get("plainLyrics")]
    if not pool:
        print("  aucune parole trouvée")
        return

    def rank(r):
        d = abs((r.get("duration") or 0) - (duration or 0)) if duration else 0
        same_album = album and album.lower() in (r.get("albumName") or "").lower()
        return (d > 3, not same_album, d)

    best = sorted(pool, key=rank)[0]
    for old in ("paroles.lrc", "paroles.txt"):
        (folder / old).unlink(missing_ok=True)
    if best.get("syncedLyrics"):
        (folder / "paroles.lrc").write_text(best["syncedLyrics"], encoding="utf-8")
        kind = "synchronisées"
    else:
        (folder / "paroles.txt").write_text(best["plainLyrics"], encoding="utf-8")
        kind = "non synchronisées"
    infos["paroles_source"] = {"site": "lrclib.net", "id": best.get("id"), "album": best.get("albumName"),
                               "duree": best.get("duration")}
    infos["fichiers"] = files_of(folder)
    save_json(folder / "infos.json", infos)
    print(f"  paroles {kind} (lrclib #{best.get('id')}, durée {best.get('duration')} s)")


# ----------------------------------------------------------------- commandes
def next_order():
    orders = [(load_json(p / "infos.json", {}) or {}).get("ordre") for p in song_folders([])]
    return max([o for o in orders if isinstance(o, (int, float))], default=0) + 1


def cmd_ajouter(args):
    query = args.requete
    artist, _, title = query.partition(" - ")
    if not title:
        artist, title = "", query
    slug = args.slug or slugify(title)
    folder = SONGS / slug
    info, vid = {}, None
    if args.fichier:
        src = Path(args.fichier).expanduser()
        if not src.is_file():
            sys.exit(f"Fichier introuvable : {src}")
        folder.mkdir(parents=True, exist_ok=True)
        if not original_file(folder):
            shutil.copy2(src, folder / f"original{src.suffix.lower()}")
        print(f"[{slug}] fichier {src.name}")
    else:
        vid = args.youtube or (load_json(folder / "infos.json", {}) or {}).get("youtube") or find_youtube(query)
        if not vid:
            sys.exit("Rien trouvé sur YouTube Music pour : " + query)
        print(f"[{slug}] YouTube {vid}")
        if not original_file(folder):
            info = download(folder, vid)
    infos = load_json(folder / "infos.json", {}) or {}
    fresh = {
        "ordre": next_order() if "ordre" not in infos else None,
        "titre": title.strip() or info.get("track") or info.get("title"),
        "artiste": artist.strip() or (info.get("artist") or "").split(",")[0].strip() or None,
        "album": info.get("album"),
        "annee": info.get("release_year"),
        "youtube": vid,
        "mesure": "4/4",
    }
    infos.update({k: v for k, v in fresh.items() if v and k not in infos})
    if args.tonalite:
        infos["tonalite"] = args.tonalite
    if args.bpm:
        infos["bpm"] = int(args.bpm) if args.bpm.is_integer() else args.bpm
    save_json(folder / "infos.json", infos)
    separate(folder)
    analyse(folder)
    lyrics(folder)
    print(f"[{slug}] prêt. Vérifie tonalité et BPM dans chansons/{slug}/infos.json (voir CLAUDE.md).")


def cmd_chercher(args):
    """Affiche les premiers résultats YouTube Music avec artiste, album, année et durée, pour choisir la bonne version."""
    ids = search_youtube(args.requete, args.n)
    if not ids:
        sys.exit("Rien trouvé sur YouTube Music pour : " + args.requete)
    for vid in ids:
        i = video_info(vid)
        dur = i.get("duration")
        dur = f"{int(dur) // 60}:{int(dur) % 60:02d}" if dur else "?"
        print(f"{vid}  {i.get('track') or i.get('title') or '?'} — {i.get('artist') or i.get('channel') or '?'}"
              f" | album : {i.get('album') or '?'} | {i.get('release_year') or '?'} | {dur}")


def cmd_preparer(folders):
    """Complète ce qui manque, sans rien refaire : original, pistes, accords, paroles."""
    for f in folders:
        print(f"[{f.name}]")
        fetch_original(f)
        if not original_file(f):
            continue
        separate(f)
        if not (f / "accords.json").exists():
            analyse(f)
        if not has_lyrics(f):
            lyrics(f)


def cmd_etat(folders):
    rows = [("chanson", "original", "pistes", "accords", "paroles", "tonalité", "BPM")]
    for f in folders:
        infos = load_json(f / "infos.json", {}) or {}
        n = sum((f / "stems" / f"{s}.mp3").exists() for s in STEMS)
        rows.append((f.name, "oui" if original_file(f) else "—", f"{n}/6", "oui" if (f / "accords.json").exists() else "—",
                     "oui" if has_lyrics(f) else "—", str(infos.get("tonalite", "?")), str(infos.get("bpm", "?"))))
    w = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    for r in rows:
        print("  ".join(c.ljust(w[i]) for i, c in enumerate(r)))


def main():
    for stream in (sys.stdout, sys.stderr):  # console Windows : pas d'erreur sur « · », « ♭ », « → »
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    p = argparse.ArgumentParser(description="Prépare les chansons pour le pupitre Aluminium.")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("ajouter", help="nouvelle chanson : téléchargement (ou fichier) + pistes + analyse + paroles")
    a.add_argument("requete", help='"Artiste - Titre"')
    a.add_argument("--youtube", help="identifiant de vidéo YouTube à utiliser (sinon recherche YouTube Music)")
    a.add_argument("--fichier", help="fichier audio à utiliser (rip de CD…) au lieu de YouTube")
    a.add_argument("--slug", help="nom du dossier (par défaut : titre en minuscules-avec-tirets)")
    a.add_argument("--tonalite", help="tonalité vérifiée, ex. C#m ou Bb (guide la détection d'accords)")
    a.add_argument("--bpm", type=float, help="tempo vérifié (guide le suivi des temps)")
    c = sub.add_parser("chercher", help="liste les résultats YouTube Music (id, album, année, durée)")
    c.add_argument("requete", help='"Artiste - Titre"')
    c.add_argument("-n", type=int, default=5, help="nombre de résultats (5 par défaut)")
    for name, helptext in (("etat", "ce qui est prêt et ce qui manque"),
                           ("preparer", "complète tout ce qui manque (après un clone)"),
                           ("telecharger", "télécharge les originaux manquants (infos.json → youtube)"),
                           ("separer", "sépare les pistes avec demucs"),
                           ("analyser", "BPM, tonalité, accords (réécrit accords.json)"),
                           ("paroles", "paroles synchronisées depuis lrclib.net"),
                           ("tout", "separer + analyser + paroles")):
        s = sub.add_parser(name, help=helptext)
        s.add_argument("slugs", nargs="*", help="dossiers de chansons/ (par défaut : toutes)")
        if name in ("separer", "tout"):
            s.add_argument("--force", action="store_true", help="refait les pistes même si elles existent")
    args = p.parse_args()
    if args.cmd == "ajouter":
        return cmd_ajouter(args)
    if args.cmd == "chercher":
        return cmd_chercher(args)
    SONGS.mkdir(exist_ok=True)
    folders = song_folders(args.slugs)
    if args.cmd == "etat":
        return cmd_etat(folders)
    if args.cmd == "preparer":
        return cmd_preparer(folders)
    for f in folders:
        print(f"[{f.name}]")
        if args.cmd == "telecharger":
            if original_file(f):
                print("  original déjà présent")
            else:
                fetch_original(f)
        if args.cmd in ("separer", "tout"):
            separate(f, force=getattr(args, "force", False))
        if args.cmd in ("analyser", "tout"):
            analyse(f)
        if args.cmd in ("paroles", "tout"):
            lyrics(f)


if __name__ == "__main__":
    main()
