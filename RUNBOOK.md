# 🧠 RUNBOOK OPÉRATIONNEL — CERVEAU UNIQUE SHORTY AI

Ce document est le **cerveau opérationnel unique** pour tout agent IA (Antigravity, Codex, Claude Code, Cursor) qui pilote Shorty AI.
Les fichiers `AGENTS.md`, `GEMINI.md` et `agent.md` renvoient tous ici sans aucune règle concurrente.

---

## ⚡ 1. ARCHITECTURE & RÈGLES D'OR (ZÉRO API • DÉLÉGATION OBLIGATOIRE)

> [!IMPORTANT]
> **FONCTIONNEMENT 100 % LOCAL (ZÉRO CLÉ API) + SÉPARATION STRICTE DES RÔLES**
> 1. **Zéro API externe** : Shorty AI n'appelle aucune API LLM externe (`GEMINI_API_KEY` inutile). La transcription (`faster-whisper`), la géométrie et le rendu (`FFmpeg`/OpenCV/Pillow) tournent 100 % localement.
> 2. **Agent Principal = Orchestrateur** : Tu lances les commandes officielles `python shorty.py`, tu délègues les décisions créatives aux sous-agents dédiés, tu valides le score qualité et tu mènes **toujours** la mission jusqu'aux rendus finaux dans `output/` + audit `qa`.
> 3. **Délégation obligatoire au sous-agent `shortform-curator`** : À chaque vidéo, tu **délègues systématiquement** la sélection des clips, des bornes exactes et des titres au sous-agent **`shortform-curator`** en lui passant `curator_prompt.md` + `curation_view.md` (dans un contexte propre, isolé des logs terminal). Ne sélectionne jamais des clips à la va-vite dans le fil principal.
> 4. **Délégation obligatoire au sous-agent `shorty-editorial-director`** *(pour `editorial`, `kinetic`, `motion`)* : Quand un style de captions complexes est demandé, tu exécutes `prepare-captions` puis tu délègues la composition des scènes au sous-agent **`shorty-editorial-director`** avec `captions_handoff/director_prompt.md`.
> 5. **Zéro script jetable** : Utilise exclusivement les commandes `python shorty.py`.

---

## 🚀 2. LE GOLDEN PATH EN 6 ÉTAPES (WORKFLOW COMPLET)

```mermaid
flowchart TD
    A["1. Préparation & Transcription locale<br/><code>python shorty.py analyze VIDEO --campaign NOM</code>"] --> B["2. Délégation Sous-Agent Curateur<br/>Spawne <b>shortform-curator</b> avec<br/><code>curator_prompt.md</code> + <code>curation_view.md</code>"]
    B --> C["3. Auto-Fix & Guardrail Qualité<br/><code>python shorty.py curate-check PLAN --video VIDEO --campaign NOM --fix</code><br/>(Vérifier <code>plan_quality_score &gt;= 80</code>)"]
    C --> D{"4. Captions complexes ?<br/>(editorial / kinetic / motion)"}
    D -- "Oui" --> D1["<code>python shorty.py prepare-captions PLAN --style editorial</code><br/>Déléguer à <b>shorty-editorial-director</b><br/>puis re-vérifier <code>curate-check --require-editorial</code>"]
    D -- "Non (karaoke, manson, etc.)" --> E["5. Rendu Batch Broadcast<br/><code>python shorty.py batch VIDEO --clips PLAN --campaign NOM</code>"]
    D1 --> E
    E --> F["6. Contrôle Qualité Post-Rendu (QA)<br/><code>python shorty.py qa output/DOSSIER --campaign NOM</code>"]
```

---

### Étape 1 : Ingestion, Transcription locale & Pack de Délégation
Lance la préparation sur la vidéo source (fichier dans `input/` ou URL YouTube) :
```bash
python shorty.py analyze input/ma_video.mp4 --campaign <nom> --count 5 --json
```
*(Équivalent : `python shorty.py curate input/ma_video.mp4 --campaign <nom> --count 5 --json`.)*

**Options fréquentes :**
- `--campaign <nom>` : charge automatiquement durées min/max, règles sponsor, mentions, hashtags, watermark, format et `end_cta` (voir `python shorty.py campaign list`).
- `--genre <type>` : `auto`, `podcast`, `entertainment`, `tv_show`, `talk_show`.
- `--count <N>` : cible indicative de clips (la qualité prime toujours sur le quota).
- `--use-yt-subs` : réutilise un `.json3` YouTube si présent au lieu de Whisper.

**Pack généré automatiquement dans `campaigns/curation/<stem>/` :**
- `curator_prompt.md` : **Prompt clé-en-main** prêt à injecter dans le sous-agent `shortform-curator` (contraintes campagne, grille anti-aléatoire en 2 passes, schéma JSON strict).
- `curation_view.md` : **Vue complète chapitrée** (~3 min/chapitre sur vidéos longues) avec signaux éditoriaux (`⚡` débit rapide, `❓` hook/question, `🔢` chiffres/montants, `*[pause X.Xs]*`).
- `transcript.json` : Paroles complètes horodatées mot-à-mot (référence exacte des bornes).
- `request.json` : Contrat machine (`delegation_required: true`, `delegate_to: "shortform-curator"`).

---

### Étape 2 : Délégation au Sous-Agent `shortform-curator` (OBLIGATOIRE)
Lance un **sous-agent dédié `shortform-curator`** (contexte propre) et fournis-lui :
1. Le contenu de `campaigns/curation/<stem>/curator_prompt.md`
2. Le contenu complet de `campaigns/curation/<stem>/curation_view.md`
3. L'accès à `campaigns/curation/<stem>/transcript.json` pour caler les timestamps mot-à-mot

**Exigences éditoriales appliquées par `shortform-curator` (`.agents/skills/kallaway-shortform/SKILL.md`) :**
- **Zéro sélection algorithmique** : 100 % compréhension sémantique (aucune heuristique de mots-clés ni remplissage au quota).
- **Loi #1 — 1 Clip = 1 Seule Idée / 1 Seul Moment** : jamais deux sujets collés dans le même extrait.
- **Loi #2 — Format court & nerveux (`12s – 25s` idéal, `30s` max par défaut)** : couper le gras au début et à la fin pour maximiser la complétion et le replay (sauf contrainte de durée explicite dans la campagne).
- **Loi #3 — Bon hook natif (0–2s) & Rétention** : démarrer directement sur la phrase ou la tension forte (jamais d'amorce molle `et`, `mais`, `donc`, `euh`, `and`, `but`, `so`, `um`).
- **Playbook adaptatif au genre** :
  - *Podcast / Valeur* : Valeur actionnable, Inspiration/Déclic ou Illusion brisée (`myth_shatter`).
  - *Cinéma / Divertissement / Distraction* : Tension/Clash, Comédie/Réaction ou Micro-scène cinématique (toujours préserver la réaction finale).
- **Sélection en 2 passes + Titres honnêtes** : `2 × count` candidats notés sur 4 axes, titres de 2–6 mots (`<= 42` caractères) concrets et fidèles à l'audio réel (zéro titre vague ni dupliqué).

Enregistre la sortie JSON du sous-agent dans `campaigns/curation/<stem>/plan.json`.

---

### Étape 3 : Auto-Réparation & Guardrail Qualité (`plan_quality_score`)
Répare automatiquement la plomberie technique (SHA-256, `source_path`, métadonnées, mots tronqués aux bords) puis audite le plan :
```bash
python shorty.py curate-check campaigns/curation/<stem>/plan.json --video input/ma_video.mp4 --campaign <nom> --fix
```
*(Ou avec `--json` pour parser le rapport structuré.)*

**Contrôle qualité éditoriale automatique :**
Le guardrail vérifie les erreurs bloquantes (bornes, durées campagne, SHA-256, mots coupés, dépendances) **et calcule un `plan_quality_score` (0–100)** avec alertes éditoriales :
- `WEAK_COLD_OPEN_WARNING` : le clip démarre par un mot de liaison mou (`so`, `and`, `donc`, `euh`…).
- `DEAD_AIR_WARNING` : trou de silence `>= 3.5s` au milieu du clip.
- `LOW_SPEECH_DENSITY_WARNING` : débit vocal trop faible (`< 1.1 mot/s`).
- `DUPLICATE_TITLE_WARNING` : titres identiques ou trop proches entre deux clips.
- `VAGUE_TITLE_WARNING` : titre générique/flou sans angle concret.
- `MULTI_IDEA_RISK_WARNING` : risque de multi-idées dans un même clip (connecteurs de changement de sujet détectés).
- `OVER_TARGET_DURATION_WARNING` : clip au-dessus de la zone idéale (`> 25s`, sous plafond `30s`) — vérifier s'il reste du gras à couper.

> **Règle d'orchestration** : Si `valid` est `false` OU si `plan_quality_score < 80`, renvoie les diagnostics précis au sous-agent `shortform-curator` pour corriger le `plan.json` avant de passer au rendu.

---

### Étape 4 : (Optionnel) Délégation Captions Complexes (`shorty-editorial-director`)
Uniquement si le rendu utilise un style de captions composées (`editorial`, `kinetic` ou `motion`) :
```bash
python shorty.py prepare-captions campaigns/curation/<stem>/plan.json --video input/ma_video.mp4 --style editorial
```
Cette commande crée `campaigns/curation/<stem>/captions_handoff/` contenant :
- `director_prompt.md` : prompt prêt à déléguer à `shorty-editorial-director` (pointant sur la charte machine unique `styles/editorial.json`, `styles/kinetic.json` ou `styles/motion.json`).
- `clip_XX_words.json` : mots horodatés **relativement à chaque clip (`0.0s` = début du clip)**.
- `manifest.json` : correspondance exacte entre chaque clip et son chemin `editorial/clip_XX.json`.

Délègue au sous-agent **`shorty-editorial-director`**, lie chaque fichier dans `plan.json` (`"editorial_plan": "editorial/clip_01.json"`), puis re-valide :
```bash
python shorty.py curate-check campaigns/curation/<stem>/plan.json --video input/ma_video.mp4 --campaign <nom> --require-editorial
```

---

### Étape 5 : Rendu Batch Broadcast
Exécute le rendu de tous les clips approuvés en une passe (normalisation audio `-14 LUFS`, micro-fondues `afade` anti-clics aux coupes, pixel format universel `yuv420p` compatible iOS/TikTok/Reels, seeking frame-exact `-t`) :
```bash
python shorty.py batch input/ma_video.mp4 --clips campaigns/curation/<stem>/plan.json --campaign <nom>
```
*(Ou en reprise directe : `python shorty.py curate input/ma_video.mp4 --plan campaigns/curation/<stem>/plan.json --campaign <nom> --fix --render`.)*

**Options clés :**
- `--mode card` (`crop_card_1to1`) : carré 1:1 dans 9:16 **SANS titre** (bandes noires strictement vierges).
- `--mode crop_card_title` (`card_title`) : carré 1:1 dans 9:16 **AVEC titre permanent** dans la bande noire supérieure.
- `--mode full` / `--mode smart` / `--mode split` : formats plein écran ou duo (avec suivi actif multimodal Speech-Lip Synchrony, auto-calibrage spectral en plan large, caméraman virtuel fluide et anti-vide B-roll).
- `--duo-mode smart` / `split` / `speaker` : en `--mode full`, `smart`/`split` bascule dynamiquement entre Solo centré sur le vrai locuteur actif et Split-Screen vertical calibré sur la règle des tiers.
- `--sub-template <style>` : `karaoke`, `manson`, `hormozi`, `devin`, `editorial`, `kinetic`, `motion`, `none`…
- `--micro-snap` : micro-ajustement acoustique borné (`<= 0.25s`) aux attaques/fins sans jamais couper un mot (hors plans éditoriaux).
- `--skip-existing` : évite de ré-encoder les clips déjà conformes (vérification cryptographique `shorty.manifest/v1`).

**Livrables produits :**
- `output/<dossier>/*.mp4` : exports finaux 1080×1920 prêts à publier.
- `output/<dossier>/POSTS.md` : légendes, mentions et hashtags prêts à copier-coller.

---

### Étape 6 : Audit Qualité Post-Rendu (QA)
Contrôle systématiquement les exports avant de clore la mission :
```bash
python shorty.py qa output/<dossier> --campaign <nom> --contact-sheets
```
Vérifie automatiquement : intégrité fichier, résolution 9:16, durée conforme à la campagne, niveau audio (`mean_volume`), absence de frames noires/gelées, présence des mentions obligatoires (`first_line_mention_mandatory`) et hashtags dans `POSTS.md`, + planches contact dans `.qa_sheets/` pour inspection visuelle rapide.

---

## 🗺️ 3. INDEX GÉNÉRAL : « OÙ TROUVER QUOI ? »

| Besoin | Source de vérité | Commande CLI |
|---|---|---|
| **Formats & Safe Zones** (`card` vs `crop_card_title`, `full`, `split`) | [formats_spec.json](formats_spec.json) / [tools/layout_specs.py](tools/layout_specs.py) | `python shorty.py formats` |
| **Templates de sous-titres** (`karaoke`, `manson`, `hormozi`, etc.) | [tools/subtitles.py](tools/subtitles.py) / [config.py](config.py) | `python shorty.py templates` |
| **Chartes Captions Complexes** (`editorial`, `kinetic`, `motion`) | [styles/editorial.json](styles/editorial.json), [styles/kinetic.json](styles/kinetic.json), [styles/motion.json](styles/motion.json) | `python shorty.py prepare-captions PLAN` |
| **Profils de Campagnes & Sponsors** | [campaigns/](campaigns/) / [tools/campaign.py](tools/campaign.py) | `python shorty.py campaign list` |
| **Méthode Kallaway (1 Clip = 1 Idée, Podcast & Cinéma)** | [.agents/skills/kallaway-shortform/SKILL.md](.agents/skills/kallaway-shortform/SKILL.md) | Injectée dans `curator_prompt.md` |
| **Rôle `shortform-curator`** | [docs/agents/shortform-curator.md](docs/agents/shortform-curator.md) | `python shorty.py analyze VIDEO` |
| **Rôle `shorty-editorial-director`** | [docs/agents/shorty-editorial-director.md](docs/agents/shorty-editorial-director.md) | `python shorty.py prepare-captions PLAN` |
| **Architecture & Contrats JSON** | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | — |
| **Censure & Bleep Sonore** | [tools/bleeper.py](tools/bleeper.py) | `python shorty.py bleep VIDEO` |
| **Détection sous-titres incrustés** | [tools/subtitles_detector.py](tools/subtitles_detector.py) | `python shorty.py detect-subs VIDEO` |
| **Contrôle Qualité (QA)** | [tools/qa.py](tools/qa.py) | `python shorty.py qa output/DOSSIER` |
| **Active Speaker & Petits Modèles IA Locaux (CPU)** | [tools/vision_models.py](tools/vision_models.py) / [tools/diarization.py](tools/diarization.py) / [tools/reframer.py](tools/reframer.py) | `python shorty.py info` · `--duo-mode smart` |
| **Diagnostic Matériel & Encodeurs** | [tools/ffmpeg.py](tools/ffmpeg.py) / [config.py](config.py) | `python shorty.py info` |
| **Dépannage & Historique Audit** | [TROUBLESHOOTING.md](TROUBLESHOOTING.md) / [QUALITY_AUDIT.md](QUALITY_AUDIT.md) | `python -m unittest discover -s tests` |

---

## 🚫 4. LES 6 INVARIANTS NON NÉGOCIABLES

1. **Toujours déléguer la sélection** : L'agent principal ne choisit pas les clips en direct ; il délègue toujours au sous-agent `shortform-curator` via `curator_prompt.md` + `curation_view.md`.
2. **Séparation stricte des deux variantes Card** :
   - `--mode card` (`crop_card_1to1`) : **SANS titre**, bandes noires strictement vierges, texte confiné dans le carré 1000×1000 (`y=460..1460`).
   - `--mode crop_card_title` (`card_title`) : **AVEC titre permanent** dans la bande noire supérieure.
3. **`render` = bac à sable uniquement** : `python shorty.py render` est limité à `experiments/previews/`. La production dans `output/` passe exclusivement par `python shorty.py batch --clips PLAN.json`.
4. **Intégrité des bornes et de la parole** : Jamais de mot coupé ni de réponse tronquée (`cuts_required_response: false`). En batch approuvé, aucun replanning silencieux.
5. **Fidélité factuelle des titres** : Aucun chiffre, nom ou promesse absent de l'audio réel.
6. **Contrôle QA obligatoire** : Terminer chaque lot par `python shorty.py qa` et vérifier visuellement au moins une planche contact avant publication.

---

## 🧰 5. AIDE-MÉMOIRE CLI RAPIDE

```bash
# Diagnostic système et encodeurs (QSV / NVENC / CPU)
python shorty.py info

# Lister vidéos et campagnes
python shorty.py list
python shorty.py campaign list

# Télécharger une vidéo YouTube en 1080p
python shorty.py download "https://www.youtube.com/watch?v=XXXXX"

# 1. Préparer la curation (transcription locale + curator_prompt.md + curation_view.md)
python shorty.py analyze input/video.mp4 --campaign <nom> --count 5 --json

# 2. (Déléguer à shortform-curator -> écrire campaigns/curation/<stem>/plan.json)

# 3. Auto-réparer + valider contrat & score qualité
python shorty.py curate-check campaigns/curation/<stem>/plan.json --video input/video.mp4 --campaign <nom> --fix

# 4. (Optionnel si editorial/kinetic/motion) Préparer la délégation captions
python shorty.py prepare-captions campaigns/curation/<stem>/plan.json --video input/video.mp4 --style editorial

# 5. Rendre le lot final
python shorty.py batch input/video.mp4 --clips campaigns/curation/<stem>/plan.json --campaign <nom>

# 6. Auditer les exports avant publication
python shorty.py qa output/<dossier> --campaign <nom> --contact-sheets

# Nettoyer le cache temporaire / Lancer les tests
python shorty.py clean
python -m unittest discover -s tests
```
