# 🎬 Shorty AI — moteur hybride de création de Shorts
### Transcription locale, curation sémantique déléguée, rendu accéléré

Shorty AI transforme des vidéos longues (podcasts, interviews, conférences,
divertissement) en **Shorts / Reels / TikToks verticaux (9:16)**. Python prépare
et rend ; un sous-agent sémantique sélectionne les clips et leurs titres après
lecture du transcript complet. La qualité et la conformité des exports restent
à vérifier : aucun résultat viral ni hook optimal n'est garanti.

Agents : lire [AGENTS.md](AGENTS.md). Contrat complet et limites :
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## ⚡ Fonctionnement

- 🤖 **Pipeline hybride** : `analyze` et `auto` préparent une demande de curation, sans rendre. L'hôte délègue à `shortform-curator`, puis `batch` utilise un plan approuvé.
- 🚀 **Accélération Matérielle Détectée Automatiquement** : Prise en charge native d'**Intel QuickSync (`h264_qsv`)** et **Nvidia NVENC (`h264_nvenc`)** pour un encodage ultra-rapide sans surchauffer le processeur.
- 📐 **Modes de Cadrage Visuel** :
   1. `smart` (Tri-Zone Shorty) : Titre d'accroche en haut, vidéo 1:1 avec suivi de visage au centre, sous-titres dynamiques en bas.
  2. `full` (Plein écran 9:16) : Recadrage vertical complet centré sur le visage de l'orateur.
   3. `blur` (Fond flouté immersif) : Vidéo originale centrée sur un arrière-plan dynamique flouté.
   4. `split` (Split-Screen Podcast) : Hôte en haut, invité en bas avec ligne de séparation nette.
   5. `crop_card_1to1` / `card` : Carte carrée arrondie dans un canevas vertical ; texte uniquement dans la carte, pas de split.
- 🎯 **Bornes approuvées conservées** : le batch ne replannifie ni ne snappe les clips. Le snapper historique sert à d'autres workflows ; il ne garantit pas une précision universelle à la milliseconde.
- ⚡ **Cache Automatique** : Évite de recalculer les transcriptions ou extractions déjà effectuées.
- 🎨 **Bibliothèque de Templates de Sous-Titres** : Karaoké Jaune Vif (style Hormozi / MrBeast), Vert Néon, Cyan, Littérature Georgia Instagram, Simple Clean Bold.
- 🧹 **Caches et essais séparés** : vérifier les artefacts de reprise avant nettoyage ; conserver sources et exports. [Inventaire des prototypes](docs/CLEANUP_INVENTORY.md).

---

## 📁 Architecture du Projet Restructuré

```text
shorty/
├── AGENTS.md                 <-- Contrat portable des agents
├── GEMINI.md / agent.md       <-- Renvois vers AGENTS.md
├── docs/ARCHITECTURE.md       <-- Workflow et contrat des plans
├── docs/agents/              <-- Fiches portables des sous-agents
├── styles/                   <-- Chartes JSON des templates de sous-titres complexes
│   ├── editorial.json        <-- Charte machine du template editorial
│   ├── kinetic.json          <-- Charte machine du template kinetic (empilement 2D cumulatif)
│   └── motion.json           <-- Charte machine du template motion (B-Roll Typography-in-Motion)
├── shorty.py                 <-- Point d'entrée CLI universel
├── config.py                 <-- Constantes, dimensions, dictionnaires multilingues
├── pyproject.toml            <-- Configuration du package Python standard
├── requirements.txt          <-- Dépendances requises
├── README.md                 <-- Guide complet et documentation
│
├── tools/                    <-- TOUS LES OUTILS MODULAIRES OFFICIELS
│   ├── __init__.py           <-- Export des outils
│   ├── cli.py                <-- Commandes CLI (auto, render, batch, analyze, etc.)
│   ├── boundary.py           <-- Ajustement acoustique hors batch approuvé
│   ├── detector.py           <-- Heuristiques historiques, pas de décision finale
│   ├── transcriber.py        <-- Transcription Whisper int8 avec cache
│   ├── reframer.py           <-- Recadrage visuel 9:16, suivi de visages YuNet
│   ├── subtitles.py          <-- Générateur ASS karaoké & clean
│   ├── editorial_subtitles.py<-- Rendu vectoriel editorial_hybrid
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
├── campaigns/curation/       <-- Demandes, transcripts et plans approuvés
├── experiments/previews/     <-- Essais et migration legacy uniquement
├── scratch/                  <-- Prototypes historiques, non officiels
└── temp/                     <-- Caches et artefacts temporaires/reprise
```

---

## 🚀 Guide d'Utilisation

### Prérequis et portabilité

Installer les dépendances Python du projet et FFmpeg selon votre environnement.
Vérifier les modèles, les encodeurs et les polices référencées dans les chartes.
Plusieurs polices/assets sont locaux et non suivis : un clone seul ne garantit
pas un rendu identique ni leur licence de redistribution.

L'hôte agent doit **réellement déléguer** aux rôles décrits dans
[docs/agents/](docs/agents/). Python ne lance pas arbitrairement un sous-agent
de votre hôte. Sans délégation disponible, conserver la demande et arrêter
avant production, sans fallback heuristique approuvé.

### 1. Diagnostic de votre machine
Affichez les accélérateurs matériels et encodeurs détectés :
```bash
python shorty.py info
```

### 2. Préparer une demande de curation
Depuis un fichier local ou une URL, préparer le transcript complet et la demande :
```bash
# Depuis un fichier local dans input/
python shorty.py auto "input/interview.mp4" --count 10

# Depuis un lien YouTube
python shorty.py auto "https://www.youtube.com/watch?v=XXXXXX" --count 10 --sub-template karaoke
```
Ces commandes créent `campaigns/curation/<stem>/request.json`, `transcript.json`
et `instructions.md`. **Aucun rendu automatique.** `--count 10` exprime une
demande maximale ; moins de clips peuvent être retenus.

### 3. Déléguer la sélection et les titres
`analyze` prépare également la demande, sans rendre :
```bash
python shorty.py analyze "input/interview.mp4" --count 15
```

L'hôte transmet le **transcript complet** et le brief au sous-agent
[shortform-curator](docs/agents/shortform-curator.md). Celui-ci choisit les
bornes et titres, et livre `plan.json` au format `shorty.curation/v1`,
`status=approved`, avec identité du reviewer, source absolue, chemin/hash du
transcript et justifications par clip. Une ancienne liste de clips ne suffit pas.

Chaque clip doit être autonome et se terminer sur un payoff **local** satisfaisant.
Une résolution `partial_local` est acceptée ; ne pas tronquer une réponse requise.
Les durées de campagne sont strictes, même si moins de clips sont possibles.
Pour `editorial_hybrid`, le
[directeur éditorial](docs/agents/shorty-editorial-director.md) fournit les plans
de captions référencés par `editorial_plan`, relatif au plan de curation.

### 4. Rendu sur mesure / essai technique
Pour un essai explicitement demandé, découpez un instant précis. Cette commande
ne remplace pas l'approbation sémantique d'une campagne :
```bash
python shorty.py render "input/interview.mp4" \
  --start 58.9 --end 102.5 \
  --title "Le vrai coût du choix" \
  --mode smart \
  --sub-template literature \
  --output "experiments/previews/mon_short.mp4"
```

### 5. Valider puis rendre le plan approuvé
```bash
python shorty.py curate-check "campaigns/curation/interview/plan.json" --video "input/interview.mp4"
python shorty.py batch "input/interview.mp4" --clips "campaigns/curation/interview/plan.json"
```

Le batch utilise bornes, titres et plans fournis **sans replanning ni snap**.
`--skip-existing` est désactivé faute de manifeste de rendu fiable. Le statut
JSON est une attestation, pas une preuve cryptographique de délégation.
Écouter les débuts/fins et vérifier cadrage, captions et contraintes campagne
avant publication.

Anciennes listes : uniquement pour migration avec `--preview-legacy` et sortie
dans `experiments/previews/`, jamais comme production approuvée :

```bash
python shorty.py batch "input/interview.mp4" --clips "campaigns/old_plan.json" --preview-legacy --out-dir "experiments/previews/interview_migration"
```

### 6. Génération Automatique des Légendes & Hashtags
Les légendes de publication et hashtags (`captions_ready_to_post.json`) sont
distincts des captions visuelles et du `hook_title` approuvé. Vérifier leurs
mentions et contraintes avant publication ; leur génération ne vaut pas curation.
`auto` et `analyze` ne produisent pas d'exports prêts à publier.
Pour (re)générer ou actualiser les légendes d'une vidéo ou d'un dossier sans refaire le rendu :
```bash
python shorty.py captions LIB_1101_SCREENER
```

### 7. Nettoyer les Fichiers Temporaires
Après vérification des caches et plans de reprise utiles :
```bash
# Nettoyage standard (conserve les transcripts en cache)
python shorty.py clean
```

`clean --all` inclut les transcripts : ne pas l'utiliser sans avoir identifié
et préservé les artefacts nécessaires. Ce ménage documentaire ne purge rien.

### 8. Consulter les Styles de Sous-Titres
```bash
python shorty.py templates
```
- `editorial` (alias `editorial_hybrid`, `editorial_cinema`) : captions vectorielles alternant hook Zig-Zag, corps SF Pro
  et accents/chutes. Valeurs canoniques dans `styles/editorial.json` ; prompt
  et renderer partagent cette source. SF Pro corps 85 px, grands héros 125/95 px
  stretch 1.15, tracking exact -5 % de la taille effective après réduction,
  accent `#FFE45E` sans ombre. Hook Helvetica 180/135 inchangé ; STIX 56/42,
  Relationship 175/135, Du Bellay 92/70. Flicker facultatif : viser 0–1, maximum
  2 par clip sur mot fort avec pause ≥ 0.22 s ; usages excessifs ou sans pause
  normalisés en `side_slide`. Aucun strobe cyclique imposé ni `spring_pop`.
- `kinetic` (alias `kinetic_stack`, `belmar_stack`) : empilement typographique 2D cumulatif (style Luke Belmar) avec SF Pro Display Bold + Yellowtail Script calligraphique sans brillance (`styles/kinetic.json`, `tools/kinetic_subtitles.py`).
- `motion` (alias `motion_broll`, `broll`, `typo_broll`) : B-Roll de Typography-in-Motion et lockups hiérarchiques utilisant la palette `editorial` (`#D62828`, `#00998A`, `#FFC300`, `#FFFFFF`, `#EAE6E8`), avec ombres de fenêtre projetées, ponctuation géante (`!` / `?`), barres de chargement 4 segments (`▪▪▪▪`), inversions instantanées et fenêtre vidéo centrale miniature (`styles/motion.json`, `tools/motion_subtitles.py`).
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
| `crop_card_1to1` / `card` | **Carte 1:1 dans 9:16** | Carte 1000×1000, coins 56 px, texte limité à 900 px dans la carte ; bandes noires vierges et split incompatible. |

Vérifier les invariants dans [formats_spec.json](formats_spec.json) ou
`python shorty.py formats <mode>`. Préserver une source déjà verticale et vérifier
les captions incrustées (`detect-subs`) avant de superposer du texte.

---

## 🧪 Tests Unitaires

Pour lancer l'ensemble de la suite de tests unitaires :
```bash
python -m unittest discover tests
```
