# 📖 RUNBOOK OPÉRATIONNEL DES AGENTS IA — SHORTY AI

Ce document est le **guide d'action immédiat et le plan de vol universel** pour tout agent IA (Antigravity, Gemini, Claude, Cursor, Copilot) intervenant sur le dépôt Shorty AI.
Il élimine tout tâtonnement, définit le rail d'exécution direct sans détour et fournit l'index absolu pour retrouver instantanément n'importe quelle information technique.

---

## ⚡ 1. RÈGLE D'OR & IDENTITÉ OPÉRATIONNELLE

> [!IMPORTANT]
> **ZÉRO HÉSITATION — ZÉRO ARRÊT À MI-CHEMIN**
> 1. **Ton rôle en session interactive** : Tu es l'agent exécutant direct. Tu endosses le rôle de **`shortform-curator`**. Tu ne t'arrêtes **jamais** au simple dossier de curation en attendant un sous-agent imaginaire : **tu mènes la mission jusqu'au rendu final dans `output/`**.
> 2. **Pas de script jetable** : Tu utilises **exclusivement** les commandes officielles `python shorty.py`.
> 3. **Rigueur sémantique** : Tu lis le transcript complet, choisis les extraits, écris le plan certifié `plan.json`, le valides, et lances le batch.

---

## 🚀 2. LE WORKFLOW STANDARD EN 5 ÉTAPES (LE "GOLDEN PATH")

Pour transformer n'importe quelle vidéo longue en Shorts/Reels/TikToks prêts à publier, suis **strictement** ces 5 étapes :

```mermaid
flowchart TD
    A["1. Ingestion & Transcription<br/><code>python shorty.py analyze VIDEO</code>"] --> B["2. Lecture du Transcript<br/><code>campaigns/curation/&lt;stem&gt;/transcript.json</code>"]
    B --> C["3. Rédaction du Plan Approuvé<br/><code>campaigns/curation/&lt;stem&gt;/plan.json</code>"]
    C --> D["4. Validation Guardrail<br/><code>python shorty.py curate-check PLAN --video VIDEO</code>"]
    D --> E["5. Rendu Batch Final<br/><code>python shorty.py batch VIDEO --clips PLAN</code>"]
```

### Étape 1 : Ingestion & Transcription
Lance l'analyse Whisper de la vidéo source (locale dans `input/` ou URL YouTube) :
```bash
python shorty.py analyze input/ma_video.mp4
```
*Options fréquentes utiles :*
* `--campaign <nom>` : applique automatiquement les contraintes d'une marque (ex: `--campaign reach_core`).
* `--genre <type>` : adapte la détection (`talkshow`, `debate`, `gaming`, `interview`, ou `auto`).
* `--count <N>` : borne indicative du nombre de clips souhaités (ex: `--count 3`).

*Résultat produit :* Le dossier `campaigns/curation/<nom_de_la_video>/` est créé avec :
* `transcript.json` : Paroles complètes mot-à-mot horodatées.
* `request.json` : Contraintes de campagne et durées requises.
* `instructions.md` : Consignes éditoriales.

---

### Étape 2 : Lecture du Transcript
Lis le fichier `campaigns/curation/<nom_de_la_video>/transcript.json`.
Repère les meilleurs moments selon ces 3 critères impératifs :
1. **Hook immédiat (0 à 3s)** : Une phrase percutante, une question provocatrice, une affirmation intrigante.
2. **Idée locale complète (15s à 60s)** : Une anecdote, une argumentation ou un échange qui a du sens tout seul.
3. **Payoff / Chute nette** : Ne **jamais** couper au milieu d'une phrase ou d'une réponse. `closure_kind` peut être `partial_local` (l'exemple est fini, même si le podcast continue).

---

### Étape 3 : Rédaction du Plan Approuvé (`plan.json`)
Crée ou mets à jour le fichier `campaigns/curation/<nom_de_la_video>/plan.json`.

#### 🔑 Calculer le SHA-256 du transcript en 1 seconde :
Sous Windows PowerShell :
```powershell
(Get-FileHash campaigns/curation/<stem>/transcript.json -Algorithm SHA256).Hash.ToLower()
```
Ou en Python (cross-platform) :
```bash
python -c "import hashlib; print(hashlib.sha256(open('campaigns/curation/<stem>/transcript.json','rb').read()).hexdigest())"
```

#### 📋 Modèle exact du contrat `shorty.curation/v1` à copier :
```json
{
  "schema_version": "shorty.curation/v1",
  "status": "approved",
  "source_path": "C:\\Users\\LENOVO\\oversight\\shorty\\input\\ma_video.mp4",
  "transcript_path": "transcript.json",
  "transcript_sha256": "METTRE_ICI_LE_SHA256_CALCULE",
  "reviewer": {
    "role": "shortform-curator",
    "name": "antigravity-agent"
  },
  "clips": [
    {
      "start": 12.4,
      "end": 44.8,
      "hook_title": "Le vrai coût du choix",
      "selection_method": "semantic_subagent",
      "title_reason": "Résume exactement le paradoxe abordé par l'invité dès la 1ère seconde.",
      "local_idea": "Pourquoi avoir trop d'options paralyse la décision et crée du regret.",
      "payoff": "L'intervenant donne la formule pour décider en moins de 2 minutes.",
      "closure_kind": "partial_local",
      "ending_reason": "L'explication est complète avant le changement de sujet de l'animateur.",
      "requires_external_context": false,
      "cuts_required_response": false
    }
  ]
}
```
*Vérifications indispensables pour le JSON :*
* `source_path` : chemin absolu de la vidéo source.
* `start` / `end` : secondes flottantes précises calées sur les mots du transcript.
* `requires_external_context` : doit être `false`.
* `cuts_required_response` : doit être `false`.
* `hook_title` : 2 à 6 mots, maximum 42 caractères, percutant et sans mensonge.

---

### Étape 4 : Validation Guardrail immédiate
Exécute la vérification stricte du plan :
```bash
python shorty.py curate-check campaigns/curation/<stem>/plan.json --video input/ma_video.mp4
```
* Si la commande affiche `✅ Plan valide : X clips approuvés`, passe immédiatement à l'étape 5.
* Si des erreurs apparaissent, lis les messages `[Guardrail Agent]` : ils te donnent la correction chirurgicale exacte (ex: ajuster de 0.2s pour ne pas couper un mot, ajuster la longueur du titre, etc.). Corrige `plan.json` et relance.

---

### Étape 5 : Rendu Final par Lot (Batch Production)
Génère tous les Shorts validés en une seule passe optimisée :
```bash
python shorty.py batch input/ma_video.mp4 --clips campaigns/curation/<stem>/plan.json
```
*Options fréquentes :*
* `--skip-existing` : ignore intelligemment les clips déjà rendus grâce au manifeste cryptographique.
* `--mode smart` ou `--mode card` ou `--mode full` : force un format si non spécifié par la campagne.

*Livrables créés :*
* `output/exports_XXX.mp4` : Fichiers vidéo finaux 1080x1920 encodés par Intel QSV ou H.264.
* `output/POSTS.md` : Fiche récapitulative contenant les légendes, mentions et hashtags prêts à copier-coller pour TikTok/Instagram/YouTube.

---

## ⚡ 3. ALTERNATIVE EXPRESS : CURATION AUTONOME VIA LLM

Si la clé API Gemini est disponible dans l'environnement (`GEMINI_API_KEY`), tu peux exécuter le pipeline de curation et de rendu en **une seule commande** :
```bash
python shorty.py curate input/ma_video.mp4 --count 3 --render
```
Cette commande transcrit la vidéo, appelle Gemini Flash pour sélectionner les clips selon le guide éditorial, valide automatiquement le plan avec les guardrails, et déclenche le rendu batch !

---

## 🗺️ 4. INDEX GÉNÉRAL : « OÙ TROUVER QUOI ? »

Quand tu cherches une information, une règle technique, une police ou un asset, consulte **immédiatement** le fichier indiqué dans ce tableau :

| Ce que tu cherches | Fichier source de référence | Commande CLI associée |
|---|---|---|
| **Cadrage & Formats vidéo** (full 9:16, card 1:1, split duo, safe zones) | [formats_spec.json](formats_spec.json)<br>[tools/layout_specs.py](tools/layout_specs.py) | `python shorty.py formats` |
| **Styles de sous-titres** (templates prédéfinis : manson, devin, hormozi, etc.) | [tools/subtitles.py](tools/subtitles.py)<br>[config.py](config.py) | `python shorty.py templates` |
| **Chartes des Sous-Titres Complexes** (`editorial`, `kinetic`, `motion`) | [styles/editorial.json](styles/editorial.json), [styles/kinetic.json](styles/kinetic.json), [styles/motion.json](styles/motion.json)<br>[tools/editorial_subtitles.py](tools/editorial_subtitles.py), [tools/kinetic_subtitles.py](tools/kinetic_subtitles.py), [tools/motion_subtitles.py](tools/motion_subtitles.py) | `python shorty.py templates` |
| **Profils de Campagne & Sponsors** (logos, watermarks, mentions, hashtags, durées) | Dossier [campaigns/](campaigns/)<br>[tools/campaign.py](tools/campaign.py) | `python shorty.py campaign --list` |
| **Censure & Bleep Sonore** (détection de vulgarités, liste des insultes, sons de bip) | [tools/bleeper.py](tools/bleeper.py) | `python shorty.py bleep input/video.mp4` |
| **Détection de sous-titres incrustés** (éviter le double sous-titrage sur Reels/TikTok) | [tools/subtitles_detector.py](tools/subtitles_detector.py) | `python shorty.py detect-subs input/video.mp4` |
| **Active Speaker & Recadrage visages** (tracking du locuteur, diarisation labiale/FFT) | [tools/diarization.py](tools/diarization.py)<br>[tools/reframer.py](tools/reframer.py) | — |
| **Manifestes & Déduplication** (système de hash SHA-256 pour `--skip-existing`) | [tools/manifest.py](tools/manifest.py) | — |
| **Diagnostic Matériel & Accélération** (GPU Intel QuickSync, CPU, FFmpeg) | [tools/ffmpeg.py](tools/ffmpeg.py)<br>[config.py](config.py) | `python shorty.py info` |
| **Résolution de Bugs & Erreurs connues** (historique complet des pannes et solutions) | [TROUBLESHOOTING.md](TROUBLESHOOTING.md) | — |
| **Feuille de Route & Chantiers** (statut des fonctionnalités validées et en cours) | [ROADMAP.md](ROADMAP.md) | — |
| **Audit Qualité & Non-Régression** (contrôle des tests, règles anti-dérive) | [QUALITY_AUDIT.md](QUALITY_AUDIT.md) | `python -m unittest discover -s tests` |
| **Inventaire des Fichiers Nettoyables** (gestion des assets historiques non suivis) | [docs/CLEANUP_INVENTORY.md](docs/CLEANUP_INVENTORY.md) | `python shorty.py clean` |
| **Rôles détaillés des agents** (spécifications théoriques curator et editorial) | [docs/agents/](docs/agents/) | — |

---

## 🚫 5. LES 6 PIÈGES MORTELS À ÉVITER ABSOLUMENT

1. **Ne jamais utiliser `render` pour de la production** : La commande `python shorty.py render` est réservée aux tests isolés dans `experiments/previews/`. Pour la production dans `output/`, utilise **toujours** `python shorty.py batch --clips PLAN.json`.
2. **Ne jamais modifier les bornes après approbation** : Le moteur de batch respecte scrupuleusement les `start` et `end` du plan. Aucun réalignement ("snap") n'est appliqué en batch approuvé. Fixe les bonnes bornes dès `plan.json`.
3. **Zéro texte dans les bandes noires en format `crop_card_1to1`** : En format card (1:1 dans canevas 9:16), les bandes noires supérieure et inférieure doivent rester **vierges**. Tous les textes et captions doivent être contenus à l'intérieur du carré 1000x1000 (entre `y=460` et `y=1460`).
4. **Ne jamais couper une réplique en cours** : Si l'intervenant commence une phrase ou une démonstration, le clip doit aller jusqu'au bout de son idée. Les plans contenant `cuts_required_response: true` sont automatiquement rejetés par le guardrail.
5. **Respecter la casse et les chemins sous Windows** : Dans `plan.json`, utilise toujours le chemin absolu exact de la machine hôte pour `source_path` (ex: `C:\\Users\\...\\video.mp4` ou `C:/Users/.../video.mp4`).
6. **Pas de promesses fantaisistes dans les titres** : Ne jamais inventer de chiffres, de noms ou d'événements non présents dans l'extrait sonore. Le titre doit refléter la vérité de l'audio.

---

## 🧰 6. AIDE-MÉMOIRE DES COMMANDES CLI RAPIDES

```bash
# Diagnostic système et encodeurs disponibles
python shorty.py info

# Lister les vidéos disponibles dans input/ et output/
python shorty.py list

# Télécharger une vidéo YouTube en 1080p
python shorty.py download "https://www.youtube.com/watch?v=XXXXX"

# Nettoyer les fichiers temporaires du cache
python shorty.py clean

# Auditer les grossièretés dans une vidéo
python shorty.py bleep input/video.mp4 --threshold 0.6

# Vérifier la présence de sous-titres incrustés
python shorty.py detect-subs input/video.mp4

# Lancer la suite complète de 193 tests unitaires
python -m unittest discover -s tests
```
