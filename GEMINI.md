# 🎬 SHORTY AI 2.0 - GUIDE OFFICIEL DE RÉFÉRENCE & RÈGLES AGENT

Ce fichier constitue la **constitution et référence absolue** de Shorty AI.
Tout agent travaillant sur ce projet DOIT impérativement lire et respecter les directives ci-dessous.

---

## ⚡ RÈGLES D'OR ABSOLUES POUR L'AGENT (NON NÉGOCIABLES)

> [!CAUTION]
> **RÈGLE N°1 : INTERDICTION STRICTE DE CRÉER DES SCRIPTS PYTHON AD HOC**
> Ne JAMAIS créer de script Python jetable ou sur-mesure (ex: `generate_for_xxx.py`, `clip_video.py`, `inspect_xxx.py`) pour traiter une vidéo spécifique.
> Toute opération de découpage, transcription, analyse ou rendu DOIT obligatoirement être réalisée via le point d'entrée officiel unique :  
> `python shorty.py <commande> [options]`

> [!IMPORTANT]
> **RÈGLE N°2 : RESPECTER LE FORMAT SOURCE & ÉVITER LE ROGNAGE DESTRUCTEUR**
> - Le mode par défaut officiel est **`--mode full`** (plein écran vertical 9:16 immersif avec speaker tracking).
> - Pour les formats nécessitant un bandeau de titre en haut et du flou en bas, le mode `--mode smart` (Tri-Zone) reste disponible.
> - Si la vidéo source est **déjà verticale (9:16, ex: 1080x1920)** : Shorty AI détecte automatiquement ce format. Ne JAMAIS lui imposer un recadrage carré 1:1.

> [!IMPORTANT]
> **RÈGLE N°3 : VÉRIFIER LES SOUS-TITRES ET LES TITRES EXISTANTS**
> - Shorty Vision détecte automatiquement les sous-titres incrustés et active `--no-subs` sans intervention manuelle (outrepassable avec `--force-subs`).
> - Pour tester manuellement une vidéo : `python shorty.py detect-subs "input/video.mp4"`.
> - Si la vidéo est une fiction ou un drama où un titre en haut masquerait le visage des acteurs : Toujours passer le drapeau `--no-title` ou utiliser un badge d'intro temporaire (`--title-duration 3.0`).

> [!CAUTION]
> **RÈGLE N°4 : AUDIT DE CONFORMITÉ PRÉ-VOL POUR TOUTE CAMPAGNE SPONSOR / WHOP**
> Pour toute vidéo liée à une campagne (Whop Content Rewards, LADbible, sponsors) :
> L'agent DOIT impérativement lister et vérifier 100% des critères éliminatoires AVANT de lancer le moindre rendu :
> 1. Présence du Watermark (emplacement exact, pas de superposition avec l'UI TikTok/Reels).
> 2. Présence obligatoire du nom des invités / participants dès la première seconde (`--title-duration 3.0` + `--guest-name`).
> 3. Fenêtre de durée minimale/maximale (ex: 15s min, pas de vidéo de 14s).
> 4. Structure obligatoire des légendes (mentions `@...`, hashtags imposés, alternance anti-duplicate).
> Si une règle manque dans les arguments ou le profil JSON, l'agent DOIT la corriger avant l'export.

> [!IMPORTANT]
> **RÈGLE N°5 : RESPECT STRICT DE LA ROADMAP TECHNIQUE (`ROADMAP.md`)**
> Ne JAMAIS improviser ou substituer de nouveaux chantiers techniques lors des sessions de développement.
> L'agent doit obligatoirement se référer au fichier `ROADMAP.md` à la racine pour suivre l'ordre des priorités validées avec l'utilisateur.

> [!IMPORTANT]
> **RÈGLE N°6 : LE SHORTY LAB & ISOLATION DES EXPÉRIMENTATIONS DANS `experiments/`**
> Toutes les expérimentations, analyses de vidéos modèles et prototypages techniques sont isolés dans `experiments/` :
> - `experiments/inputs/` : Dépôt des vidéos / reels d'inspiration ou de référence à analyser.
> - `experiments/previews/` : Destination obligatoire de tous les rendus vidéo de test et prototypes (ex: `--output "experiments/previews/mon_test.mp4"` ou `-o experiments/previews/...`).
> Le dossier de production finale `output/` ne doit JAMAIS contenir de tests ni d'essais.

> [!IMPORTANT]
> **RÈGLE N°7 : CONSULTATION SYSTÉMATIQUE DU REGISTRE DES SOLUTIONS (`TROUBLESHOOTING.md`)**
> À chaque fois qu'un problème, bug, plantage, erreur FFmpeg ou comportement inattendu se produit (ou lors de toute phase de diagnostic/débogage) :
> 1. **Réflexe N°1 Obligatoire** : L'agent DOIT impérativement vérifier dans `TROUBLESHOOTING.md` si le problème y est déjà recensé et appliquer directement la **solution validée**.
> 2. **Enrichissement systématique** : Dès qu'un nouveau problème survient et qu'une solution viable est validée avec succès, l'agent DOIT immédiatement consigner le cas dans `TROUBLESHOOTING.md` selon le gabarit officiel (Cause racine, Solution validée, Fichiers, Vérification).

> [!IMPORTANT]
> **RÈGLE N°8 : RESPECT STRICT DES INVARIANTS DE FORMATS (`formats_spec.json`)**
> Avant d'appliquer, modifier ou tester un format de cadrage (`--mode`) ou un élément visuel (titre, sous-titres, duo-mode, watermark) :
> L'agent DOIT obligatoirement se conformer aux spécifications et invariants définis dans `formats_spec.json` :
> - **Format `full` (Plein écran 9:16)** : Supporte le tracking IA et le Split-Screen Duo haut/bas dynamique (`--duo-mode split`). Titre permanent interdit (badge d'intro temporaire 3.0s max). Règle de rétention podcast : si une personne parle en solo pendant plus de 10s consécutives, une respiration en mode Split (2.5s-3.0s) est automatiquement insérée pour relancer l'attention visuelle, avant de revenir en Full 9:16 sur le locuteur actif (ou sur le nouveau locuteur s'il a changé).
> - **Format `card` (1:1 Rounded Card)** : Carte 1000x1000 aux coins arrondis (56px) sur fond noir. Split-screen STRICTEMENT INCOMPATIBLE. Sous-titres impérativement centrés au milieu de l'écran (`alignment=5`).
> - **Format `smart` (Tri-Zone)** : Carré 1080x1080 avec bandeau supérieur dédié au titre et bandeau inférieur aux sous-titres. Pas de split-screen.
> - **Format `blur` (Fit 16:9)** : Vidéo d'origine entière sur fond flou. Pas de split-screen.
> - Pour inspecter un format en CLI : `python shorty.py formats <mode>`.

> [!CAUTION]
> **RÈGLE N°9 : FRAMEWORK KANE KALLAWAY & RÉTENTION VIRALE (TRIPLE-LOCK, HOOK $\le 2s$, 1 CLIP = 1 IDÉE)**
> Tout clip court produit par Shorty AI doit respecter sans compromis les 4 piliers de rétention Kane Kallaway :
> 1. **Hook immédiat $\le 2.0s$** : Démarrage direct à $t=0.00s$ sur le premier mot fort. Zéro bavardage, zéro throat-clearing (*"So yeah, well..."*).
> 2. **1 Clip = 1 Seule Idée Atomique avec Résolution** : Ne JAMAIS mixer deux idées distinctes. Ne JAMAIS couper sur une question sans donner la réponse. Dès que la punchline tombe, le clip se termine.
> 3. **Amortissement Acoustique & Persistance Visuelle** : Respecter le buffer de 180ms à 350ms (`Boundary Snapper`) pour que la voix s'éteigne naturellement, et maintenir le dernier mot à l'écran jusqu'à la dernière frame (`subtitles.py`).
> 4. **Adaptation Stricte de Durée** : En campagne Whop/Sponsor (règle $\ge 20s$), calibrer des récits complets entre **20.5s et 28s** (marge de sécurité payout). En organique, viser la concision chirurgicale (**12s à 18s**).
> 5. **Titres d'Accroche Concis (2 Lignes Maximum, 4 à 6 mots, Taille Plafonnée)** : Les titres d'accroche (`hook_title`) doivent impérativement faire entre **4 et 6 mots maximum** (max 40 caractères) pour tenir sur **STRICTEMENT 2 lignes maximum**. La taille de police est plafonnée à sa valeur initiale maximale (**52px max**), s'ajustant dynamiquement vers le bas (**52px, 48px, 44px, 40px, 36px**) pour les textes plus denses sans jamais dépasser 2 lignes ni déborder.

> [!IMPORTANT]
> **RÈGLE N°10 : WORKFLOW AGENT CURATOR & SOUS-AGENTS (`shortform-curator`)**
> Ne JAMAIS déléguer la sélection finale des clips à un script de détection heuristique aveugle.
> 1. **Transcription** : Exécutée en local par Faster-Whisper (`python shorty.py transcribe "video.mp4"`).
> 2. **Curation éditoriale & Adaptation au Genre** : Assurée par l'Agent ou le subagent dédié `shortform-curator` qui analyse le transcript Whisper complet, applique le skill `kallaway-shortform` et adapte ses critères selon le format source :
>    - **Format Podcast / Interview (actuel)** : Focus sur l'insight contre-intuitif, les anecdotes chiffrées, la psychologie et la résolution complète d'un problème.
>    - **Format Émission Télé / Talk-show / Divertissement (en cours d'extension - Chantier 08)** : Focus sur les joutes verbales/punchlines directes, les gaffes, les malaises/fous rires contagieux, les défis/jeux sous tension (ex: Snack Wars, Hot Ones, jeux télé) et les réactions spontanées des animateurs/invités.
>    - Génération du plan JSON (`campaigns/plan.json` ou `temp/plan.json`).
> 3. **Rendu Batch** : Exécuté via la commande officielle `python shorty.py batch "video.mp4" --clips "campaigns/plan.json"`.

---

## 🌳 ARBRE DE DÉCISION : QUEL OUTIL UTILISER SELON LA SITUATION ?

### 📌 Cas A : Podcast / Interview YouTube classique (Horizontal 16:9)
*Objectif : Transformer une vidéo longue horizontale en 10 Shorts verticaux avec recadrage IA et sous-titres karaoké.*
```bash
python shorty.py auto "input/interview.mp4" --count 10 --sub-template karaoke
```

### 📌 Cas A2 : Émission Duo / Talk-show / Snack Wars (Horizontal 16:9 avec 2 personnes)
*Objectif : Cadrer en plein écran 9:16 solo lors des gros plans et basculer automatiquement en Split-Screen Haut/Bas lors des plans d'ensemble à deux pour ne jamais filmer le vide central.*
```bash
python shorty.py auto "input/snack_wars.mp4" --count 10 --mode full --duo-mode split --sub-template difference_inter --no-title
```

### 📌 Cas B : Vidéo Clipper / Drama / Fiction (Déjà 9:16 vertical et déjà sous-titrée)
*Objectif : Extraire les meilleurs moments dramatiques/chocs sans superposer de nouveaux sous-titres ni masquer les visages.*
```bash
python shorty.py auto "input/for clippers.mp4" --count 10 --no-subs --no-title
```

### 📌 Cas C : Vidéo 9:16 verticale brute (Sans sous-titres)
*Objectif : Extraire les extraits en plein écran natif en y ajoutant un style de sous-titres moderne.*
```bash
python shorty.py auto "input/raw_vertical.mp4" --count 10 --mode full --sub-template difference --no-title
```

### 📌 Cas D : Découpage d'un Instant Précis sur Mesure (Start / End précis)
*Objectif : Rendre un seul extrait déterminé à la seconde près.*
```bash
python shorty.py render "input/video.mp4" \
  --start 45.2 --end 88.5 \
  --title "TITRE D'ACCROCHE VIRAL" \
  --mode smart \
  --sub-template karaoke \
  --output "output/mon_dossier/mon_short_01.mp4"
```
*(Ajouter `--no-subs` et/ou `--no-title` si nécessaire).*

### 📌 Cas E : Analyser les Hooks sans Rendre (Mode Éclaireur)
*Objectif : Voir la liste des moments à haute rétention détectés et leurs scores sans consommer de temps d'encodage vidéo.*
```bash
python shorty.py analyze "input/video.mp4" --count 15
```

### 📌 Cas F : Rendu par Lot depuis un Plan JSON
*Objectif : Rendre une liste précise de clips définie dans un fichier JSON.*
```bash
python shorty.py batch "input/video.mp4" --clips "temp/plan.json" --skip-existing
```

### 📌 Cas G : Campagne Whop Content Rewards / Sponsor (Watermark, Payout & Hashtags)
*Objectif : Automatiser le rendu 100% conforme aux consignes du brief (durée éligible, logo/watermark transparent en coin safe, hashtags imposés, alternance de légendes pour éviter les duplicatas).*
```bash
python shorty.py auto "input/video.mp4" --campaign ladbible_snack_wars
```
*(Ou en mode render individuel : `python shorty.py render "input/video.mp4" -s 182 -e 220 --campaign ladbible_snack_wars -o output/mon_clip.mp4`)*

### 📌 Cas H : Contenu Family-Friendly & Censure Automatique des Grossièretés (Bleeping)
*Objectif : Bleeper automatiquement les jurons (pouic unique de canard de bain en caoutchouc par défaut, ou bip 1000Hz + voix coupée) et masquer le texte dans les sous-titres (`f***`, `p*****`).*
```bash
python shorty.py auto "input/video.mp4" --bleep
```
*(Optionnel : `--bleep-sound duck` (pouic 🦆 par défaut), `--bleep-sound coin` ou `--bleep-sound cling` (son de l'argent / cash 🪙), `--bleep-sound bell` (cloche ding 🛎️), ou `--bleep-sound sine` (bip 1000Hz 🔇). Pour auditer les jurons et voir les bruitages : `python shorty.py bleep "input/video.mp4"`)*

### 📌 Cas I : Sound Design & Accentuation Automatique des Chiffres / Montants d'Argent
*Objectif : Détecter automatiquement dans la parole toutes les sommes financières (ex: `$100,000`, `50k`, `10M`, `100 euros`) et insérer le son culte de la caisse enregistreuse mécanique ("Cha-Ching !" 🎰💰) par-dessus la voix sans couper ni altérer la parole.*
```bash
python shorty.py render "input/video.mp4" -s 1068.3 -e 1085.0 --money-sfx
```
*(Ou en mode auto / batch : ajouter le drapeau `--money-sfx`).*

---

## 📁 ARCHITECTURE OFFICIELLE DU PROJET

```text
shorty/
├── GEMINI.md                 <-- Constitution et référence absolue (CE FICHIER)
├── TROUBLESHOOTING.md        <-- Registre des problèmes & solutions validées (À consulter en priorité)
├── ROADMAP.md                <-- Source unique de vérité des chantiers techniques
├── formats_spec.json         <-- Matrice officielle des formats & invariants vidéo (Référence absolue)
├── shorty.py                 <-- Point d'entrée CLI unique et universel
├── config.py                 <-- Configuration centrale, templates ASS, constantes
├── pyproject.toml            <-- Configuration du package Python
├── requirements.txt          <-- Dépendances requises
│
├── tools/                    <-- TOUS LES OUTILS MODULAIRES OFFICIELS
│   ├── __init__.py           <-- Export des outils officiels
│   ├── cli.py                <-- Commandes CLI (auto, render, batch, analyze, etc.)
│   ├── layout_specs.py       <-- Validateur & chargeur des invariants formats_spec.json
│   ├── boundary.py           <-- Snapper acoustique multilingue (zéro mot coupé)
│   ├── detector.py           <-- Analyseur de viralité & hooks de rétention
│   ├── transcriber.py        <-- Transcription Whisper int8 avec cache
│   ├── reframer.py           <-- Recadrage visuel (1:1, full 9:16, passthrough natif)
│   ├── subtitles.py          <-- Moteur de sous-titres ASS (karaoké, difference, simple)
│   ├── subtitles_detector.py <-- Détecteur visuel de sous-titres incrustés (Shorty Vision)
│   ├── bleeper.py            <-- Censure audio (pouic canard / bip 1000Hz) & masquage f*** des grossièretés
│   ├── title.py              <-- Overlay de titre Pillow multiplateforme
│   ├── captions.py           <-- Générateur de légendes et hashtags TikTok / Reels
│   ├── cutter.py             <-- Moteur d'assemblage & encodage FFmpeg
│   ├── ffmpeg.py             <-- Détection encodeurs matériels (QSV, NVENC, CPU)
│   ├── downloader.py         <-- Téléchargement YouTube 1080p (yt-dlp)
│   └── cleanup.py            <-- Purge automatique inter-sessions
│
├── models/                   <-- Modèles IA locaux (YuNet face detection)
├── tests/                    <-- Suite de tests unitaires automatisés
├── input/                    <-- Dossier des vidéos sources principales (vidéos longues de production)
├── output/                   <-- Dossier des Shorts 1080x1920 définitifs générés (production)
├── experiments/              <-- Le Shorty Lab (expérimentations & prototypages)
│   ├── inputs/               <-- Vidéos / reels modèles d'inspiration à analyser
│   └── previews/             <-- Rendus d'essais, tests de presets et validations
└── temp/                     <-- Cache technique Whisper uniquement (zéro script)
```

---

## 🚀 SPÉCIFICATIONS TECHNIQUES SUR CETTE MACHINE

- **Accélération matérielle** : **Intel QuickSync (`h264_qsv`)** est active et validée.
  - Vitesse d'encodage : ~15 secondes pour un clip de 40s (5x plus rapide que CPU).
  - Shorty AI sélectionne automatiquement `h264_qsv` avec fallback sur `libx264`.
- **Dimensions cibles** : 1080x1920 (Ratio vertical 9:16 standard TikTok, Reels, Shorts).
- **Zéro mot coupé** : Le `Boundary Snapper` calibre automatiquement le début et la fin de chaque extrait sur les respirations et fins de phrases naturelles.
- **Rapport de publication automatique** : Chaque commande de rendu génère automatiquement `captions_ready_to_post.json` contenant les titres, descriptions, accroches et hashtags prêts à copier-coller.

---

## 🛠️ COMMANDES UTILES DU MOTEUR

| Action | Commande |
|---|---|
| Diagnostic système & encodeurs | `python shorty.py info` |
| Lister vidéos d'entrée et shorts sortis | `python shorty.py list` |
| Consulter les formats et invariants | `python shorty.py formats [mode]` |
| Consulter les styles de sous-titres | `python shorty.py templates` |
| Télécharger une vidéo YouTube | `python shorty.py download "URL" --transcribe` |
| Transcrire uniquement avec Whisper | `python shorty.py transcribe "input/video.mp4"` |
| Auditer les jurons et grossièretés | `python shorty.py bleep "input/video.mp4"` |
| Tester les sous-titres incrustés | `python shorty.py detect-subs "input/video.mp4"` |
| Lister les profils de campagnes Whop | `python shorty.py campaign list` |
| Consulter les règles d'une campagne | `python shorty.py campaign show <nom>` |
| Nettoyer le cache temporaire | `python shorty.py clean` |
| Exécuter tous les tests unitaires | `python -m unittest discover -s tests` |
