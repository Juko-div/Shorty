# Architecture Hybride de Shorty AI (Zéro API • Sub-Agent Native)

## Sources de vérité

| Sujet | Référence |
|---|---|
| Cerveau opérationnel & workflow complet | [RUNBOOK.md](../RUNBOOK.md) |
| Contrat portable des agents | [AGENTS.md](../AGENTS.md) |
| Contrats JSON, artefacts et garanties techniques | Ce document |
| Rôle sélection et titres | [shortform-curator](agents/shortform-curator.md) |
| Rôle composition des captions | [shorty-editorial-director](agents/shorty-editorial-director.md) |
| Chartes machine captions (`editorial` / `kinetic` / `motion`) | [styles/editorial.json](../styles/editorial.json), [styles/kinetic.json](../styles/kinetic.json), [styles/motion.json](../styles/motion.json) |
| Invariants de cadrage (`card` vs `crop_card_title`, etc.) | [formats_spec.json](../formats_spec.json) |
| Priorités et audit qualité | [ROADMAP.md](../ROADMAP.md), [QUALITY_AUDIT.md](../QUALITY_AUDIT.md) |

Les points d'entrée (`AGENTS.md`, `GEMINI.md`, `agent.md`) renvoient tous à `RUNBOOK.md`.
Aucune divergence d'instructions : un seul workflow, un seul format de charte par style.

---

## Répartition des décisions (Zéro API externe)

```text
Source + brief campagne
  → Moteur Local (Python/Whisper) : transcription mot-à-mot + pack de délégation
      (curator_prompt.md + curation_view.md chapitrée + transcript.json + request.json)
  → Agent Principal (Antigravity / Codex) : délègue obligatoirement à `shortform-curator`
  → Sous-Agent `shortform-curator` : lecture complète en 2 passes → plan.json approuvé
  → Guardrail Python (`curate-check --fix`) : auto-réparation technique + validation stricte
      + score qualité éditoriale (`plan_quality_score` 0–100 + warnings non bloquants)
  → [Si editorial/kinetic/motion] `prepare-captions` → Sous-Agent `shorty-editorial-director`
      → plans de captions clip-relatifs conformes à la charte machine unique
  → Moteur Local (FFmpeg/OpenCV/Pillow) : rendu batch broadcast déterministe
      (yuv420p, seeking frame-exact -t, -14 LUFS, micro-fondues afade anti-clics)
  → Audit post-rendu (`qa --contact-sheets`) → publication
```

Le moteur Python/FFmpeg ne dépend d'**aucune API LLM externe** :
- `transcriber.py` utilise `faster-whisper` 100 % local (`gemini_refine=False` par défaut).
- `cmd_curate` / `cmd_analyze` / `cmd_auto` produisent un pack de délégation sous-agent clé-en-main (`delegation_required: true`, `delegate_to: "shortform-curator"`).
- `editorial_subtitles.py` utilise le plan produit par `shorty-editorial-director` (ou son planificateur local déterministe `use_api=False` en fallback).

---

## Dossier de curation & Handoff Sous-Agents

`python shorty.py analyze VIDEO` (ou `curate VIDEO` / `auto VIDEO`) prépare :

```text
campaigns/curation/<stem>/
  curator_prompt.md   # Prompt clé-en-main prêt à injecter au sous-agent shortform-curator
  curation_view.md    # Vue complète chapitrée (~3 min/chapitre) avec marqueurs ⚡ ❓ 🔢 [pause]
  transcript.json     # Transcript COMPLET, horodaté mot-à-mot
  request.json        # Contraintes machine + delegation_required=true + delegate_to
  instructions.md     # Consignes de reprise et commandes exactes
  plan.json           # Livrable certifié du sous-agent shortform-curator
  captions_handoff/   # Généré par `prepare-captions` pour shorty-editorial-director :
    director_prompt.md  # Prompt clé-en-main + référence à styles/<style>.json
    manifest.json       # Liste des clips et chemins cibles editorial/clip_XX.json
    clip_01_words.json  # Timings mot-à-mot clip-relatifs (0.0s = début du clip)
  editorial/          # Plans de captions livrés par shorty-editorial-director
```

---

## Contrat `shorty.curation/v1`

`batch --clips PLAN.json` exige un **objet JSON** conforme :

```json
{
  "schema_version": "shorty.curation/v1",
  "status": "approved",
  "source_path": "/absolute/path/input/interview.mp4",
  "transcript_path": "transcript.json",
  "transcript_sha256": "<SHA-256 du fichier transcript.json exact>",
  "reviewer": {
    "role": "shortform-curator",
    "name": "shortform-curator-subagent"
  },
  "clips": [
    {
      "start": 120.1,
      "end": 143.8,
      "hook_title": "Le vrai coût du choix",
      "selection_method": "semantic_subagent",
      "title_reason": "Nomme le paradoxe développé dès les 2 premières secondes.",
      "local_idea": "Un choix apparemment gratuit a un coût concret.",
      "payoff": "Le locuteur donne la règle qui tranche le dilemme.",
      "closure_kind": "partial_local",
      "ending_reason": "L'exemple est résolu avant le changement de sujet.",
      "requires_external_context": false,
      "cuts_required_response": false,
      "editorial_plan": "editorial/clip_01.json"
    }
  ]
}
```

### Guardrail strict & Scorecard Éditoriale (`tools/curation_guard.py`)
`validate_curated_plan_strict()` réalise deux niveaux de contrôle :
1. **Erreurs bloquantes** (`valid=False`) : schéma, `source_path`, `transcript_sha256`, bornes inversées/hors durée vidéo, durées hors bornes campagne, chevauchement de clips, mot coupé au début ou à la fin (`START_WORD_TRUNCATED`, `END_WORD_TRUNCATED`), `requires_external_context=true`, `cuts_required_response=true`, plan éditorial manquant si requis.
2. **Scorecard qualité éditoriale** (`quality_score` par clip et `plan_quality_score` global 0–100 + warnings non bloquants sur clips `>= 4` mots) :
   - `WEAK_COLD_OPEN_WARNING` : démarrage sur un mot de liaison faible (`and`, `but`, `so`, `et`, `mais`, `donc`, `euh`…).
   - `DEAD_AIR_WARNING` : silence interne `>= 3.5s`.
   - `LOW_SPEECH_DENSITY_WARNING` : densité vocale `< 1.1 mot/s` sur un clip `>= 10s`.
   - `DUPLICATE_TITLE_WARNING` : titres identiques dans le même plan.

---

## Garanties de Rendu Broadcast (`tools/cutter.py`)

Chaque export produit par `batch` respecte des garanties techniques strictes :
- **Pixel format universel `yuv420p`** imposé sur le flux vidéo final `[v]` (zéro écran noir ni dérive colorimétrique sur iOS, TikTok, Reels, YouTube Shorts même depuis une source 10-bit/HDR/4:2:2).
- **Seeking frame-exact** : découpe via `-ss <start> -t <dur>` en entrée + `-t <dur>` en sortie pour éviter les dérives d'horloge AAC/H.264.
- **Audio broadcast propre** : normalisation `-14 LUFS` (`loudnorm`, désactivable via `--no-loudnorm`) suivie de micro-fondues transparentes (`afade` in `35 ms` / out `60 ms`) supprimant tout clic/pop numérique aux points de coupe.
- **Séparation stricte des variantes Card** (`formats_spec.json`) :
  - `--mode card` (`crop_card_1to1`, `rounded`) : **sans titre**, bandes noires vierges, texte confiné dans le carré 1000×1000.
  - `--mode crop_card_title` (`card_title`) : **avec bandeau de titre permanent** dans la bande noire supérieure.
- **Manifeste cryptographique (`shorty.manifest/v1`)** : `--skip-existing` vérifie l'identité complète (source, bornes, titre, options, plan éditorial et fichier exporté) avant tout bypass.
- **Bac à sable préviews** : `render`, `render-editorial` et `--preview-legacy` restent cantonnés à `experiments/previews/`.

---

## Captions : charte machine unique

Les fichiers JSON sont la seule source de vérité typographique et d'animation :
- `editorial` / `editorial_hybrid` : [styles/editorial.json](../styles/editorial.json)
- `kinetic` / `kinetic_stack` : [styles/kinetic.json](../styles/kinetic.json)
- `motion` / `motion_broll` : [styles/motion.json](../styles/motion.json)

`prepare-captions` génère le dossier `captions_handoff/` pour le sous-agent `shorty-editorial-director` avec les mots clip-relatifs et la référence directe à la charte JSON correspondante.

Règles structurelles communes :
- Recalculer le tracking proportionnel à la taille effective après réduction.
- Respecter les largeurs max (900 px en `card`, 980 px en `full`) et les safe zones.
- Zig-Zag : 1–2 mots d'amorce / un héros significatif / 1–2 mots de résolution ; phrases longues en `narrative_flow`. Afficher chaque mot à son attaque vocale.
- `neon_flicker` facultatif : 0–1 (max 2 par clip) uniquement sur un mot fort avec pause attestée `>= 0.22s`.
