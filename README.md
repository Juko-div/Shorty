# 🎬 Shorty AI 2.0 - Générateur Universel de Shorts Haute Rétention
### 100% Local, Autonome, Indépendant & Accéléré Matériellement (Intel QSV / Nvidia NVENC)

Shorty AI est un moteur local et plugin Antigravity conçu pour transformer automatiquement n'importe quelle vidéo longue (podcasts, interviews, conférences, vlogs, vidéos YouTube) en **Shorts / Reels / TikToks verticaux (9:16)** viraux prêts à poster.

---

## ⚡ Nouveautés de la Version 2.0

- 🤖 **Pipeline 100% Autonome (`shorty auto`)** : Télécharge, transcrit, repère les hooks viraux (0-5s), calibre les coupures et exporte toute la collection en une seule commande.
- 🚀 **Accélération Matérielle Détectée Automatiquement** : Prise en charge native d'**Intel QuickSync (`h264_qsv`)** et **Nvidia NVENC (`h264_nvenc`)** pour un encodage ultra-rapide sans surchauffer le processeur.
- 📐 **4 Modes de Cadrage Visuel** :
  1. `smart` (Tri-Zone Shorty) : Titre d'accroche viral en haut, vidéo 1:1 intelligente avec suivi de visage au centre, sous-titres dynamiques en bas.
  2. `full` (Plein écran 9:16) : Recadrage vertical complet centré sur le visage de l'orateur.
  3. `blur` (Fond flouté immersif) : Vidéo originale centrée sur un arrière-plan dynamique flouté.
  4. `split` (Split-Screen Podcast) : Hôte en haut, invité en bas avec ligne de séparation nette.
- 🎯 **Boundary Snapper Multilingue** : Calibrage au millième de seconde pour Français, Anglais, Espagnol et Allemand (**zéro mot coupé** au début et à la fin, rejet des conjonctions orphelines).
- ⚡ **Cache Automatique** : Évite de recalculer les transcriptions ou extractions déjà effectuées.
- 🎨 **Bibliothèque de Templates de Sous-Titres** : Karaoké Jaune Vif (style Hormozi / MrBeast), Vert Néon, Cyan, Littérature Georgia Instagram, Simple Clean Bold.
- 🧹 **Nettoyage Automatique Inter-Vidéos & Intermédiaires** : Détecte automatiquement les changements de vidéo et purge les fichiers temporaires précédents (`.png`, `.ass`, `.wav`, previews) pour conserver un disque propre et léger.

---

## 📁 Architecture du Projet Restructuré

```text
shorty/
├── GEMINI.md                 <-- Constitution et référence absolue
├── shorty.py                 <-- Point d'entrée CLI universel
├── config.py                 <-- Constantes, dimensions, dictionnaires multilingues
├── pyproject.toml            <-- Configuration du package Python standard
├── requirements.txt          <-- Dépendances requises
├── README.md                 <-- Guide complet et documentation
│
├── tools/                    <-- TOUS LES OUTILS MODULAIRES OFFICIELS
│   ├── __init__.py           <-- Export des outils
│   ├── cli.py                <-- Commandes CLI (auto, render, batch, analyze, etc.)
│   ├── boundary.py           <-- Snapper acoustique multilingue (zéro mot coupé)
│   ├── detector.py           <-- Analyseur de viralité & hooks de rétention
│   ├── transcriber.py        <-- Transcription Whisper int8 avec cache
│   ├── reframer.py           <-- Recadrage visuel 9:16, suivi de visages YuNet
│   ├── subtitles.py          <-- Générateur ASS karaoké & clean
│   ├── title.py              <-- Overlay de titre Pillow multiplateforme
│   ├── captions.py           <-- Générateur de légendes et hashtags
│   ├── cutter.py             <-- Moteur d'assemblage & encodage vidéo
│   ├── ffmpeg.py             <-- Détection encodeurs matériels & métadonnées PyAV
│   ├── downloader.py         <-- Téléchargeur YouTube MP4 1080p via yt-dlp
│   └── cleanup.py            <-- Purge automatique inter-sessions
│
├── models/                   <-- Modèles IA locaux (face_detection_yunet)
├── tests/                    <-- Suite de tests unitaires automatisés
├── input/                    <-- Dossier des vidéos sources
├── output/                   <-- Dossier des Shorts 1080x1920 générés
└── temp/                     <-- Cache technique Whisper uniquement (transcripts)
```

---

## 🚀 Guide d'Utilisation

### 1. Diagnostic de votre machine
Affichez les accélérateurs matériels et encodeurs détectés :
```bash
python shorty.py info
```

### 2. Mode 100% Autonome (Recommandé)
Extrayez les 10 meilleurs clips viraux d'une vidéo (locale ou lien YouTube) en une seule étape :
```bash
# Depuis un fichier local dans input/
python shorty.py auto "input/interview.mp4" --count 10

# Depuis un lien YouTube
python shorty.py auto "https://www.youtube.com/watch?v=XXXXXX" --count 10 --sub-template karaoke
```
*Le système génère automatiquement les vidéos dans `output/<nom_video>/` et crée un fichier `captions_ready_to_post.json` contenant les titres, descriptions et hashtags pour chaque clip.*

### 3. Analyser sans Rendre (Mode Éclaireur)
Pour explorer les moments forts et scores d'accroche avant de lancer les rendus vidéo :
```bash
python shorty.py analyze "input/interview.mp4" --count 15
```

### 4. Rendu sur Mesure d'un Short Unique
Découpez un instant précis avec les options visuelles de votre choix :
```bash
python shorty.py render "input/interview.mp4" \
  --start 58.9 --end 102.5 \
  --title "COMMENT IL A PERDU 1 MILLION ?!" \
  --mode smart \
  --sub-template literature \
  --output "output/mon_short.mp4"
```

### 5. Rendu par Lot depuis un Fichier JSON
```bash
python shorty.py batch "input/interview.mp4" --clips "temp/plan.json" --skip-existing
```

### 6. Génération Automatique des Légendes & Hashtags
Les descriptions prêtes à publier (`captions_ready_to_post.json`) sont **générées automatiquement systématiquement** lors de chaque rendu (`auto`, `render`, `batch`).
Pour (re)générer ou actualiser les légendes d'une vidéo ou d'un dossier sans refaire le rendu :
```bash
python shorty.py captions LIB_1101_SCREENER
```

### 7. Nettoyer les Fichiers Temporaires
Purge automatique lors d'un changement de vidéo, ou manuelle à tout moment :
```bash
# Nettoyage standard (conserve les transcripts en cache)
python shorty.py clean

# Nettoyage intégral de tout le dossier temp/
python shorty.py clean --all
```

### 8. Consulter les Styles de Sous-Titres
```bash
python shorty.py templates
```
- `almonade_pop` (ou `almonade_mix`) : **Nouveau style hybride viral TikTok / Reels** : corps en Inter Bold blanc épuré, avec mots-clés, chiffres et fins de phrases mis en valeur en police Almonade jaune vif (cadence adaptative 1 à 3 mots).
- `almonade_googlesans` : Style hybride cinématique Google Sans Bold blanc avec mots-clés et chutes en Almonade jaune vif.
- `karaoke` : Mot actif surligné en jaune vif (style signature Alex Hormozi / MrBeast).
- `inter_yellow` (ou `inter`) : Inter Bold jaune vif sans bordure avec espacement ultra-serré (-14px), centré à 50% de hauteur et cadence adaptative (1 à 3 mots).
- `montserrat_yellow` (ou `montserrat`) : Montserrat ExtraBold jaune vif à 50% de hauteur avec cadence adaptative (1 à 3 mots).
- `google_sans` : Style cinématique épuré Reels / Shorts en police Google Sans (minuscules, ombre portée douce).
- `literature` : Style Instagram soigné en police Georgia Serif jaune.
- `simple` : Clean Bold moderne blanc pur avec contour noir.

---

## 🛠️ Modes de Recadrage (`--mode`)

| Mode | Aspect | Description |
| :--- | :--- | :--- |
| `smart` | **Tri-Zone 9:16** | Signature Shorty : Bandeau titre en haut, vidéo 1:1 intelligente avec suivi de caméra au centre, sous-titres en bas. |
| `full` | **Plein écran 9:16** | Recadre en plein écran vertical en suivant le visage du locuteur actif. |
| `blur` | **Fond Flouté** | Place la vidéo 16:9 au centre sur un arrière-plan vidéo flouté et dynamique. |
| `split` | **Split-Screen** | Idéal pour podcasts : Hôte en haut, invité en bas avec ligne blanche de séparation. |

---

## 🧪 Tests Unitaires

Pour lancer l'ensemble de la suite de tests unitaires :
```bash
python -m unittest discover tests
```
