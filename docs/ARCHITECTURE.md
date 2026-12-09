# Architecture de Shorty

Le [runbook](../RUNBOOK.md) décrit le workflow. Ce document décrit les fichiers que le moteur et les sous-agents échangent.

## Où intégrer une fonctionnalité

| Décision | Couche qui en est responsable | Contrat avec l’étape suivante |
|---|---|---|
| Sources autorisées, quota, durées imposées | Profil et préparation de campagne | `request.json` fige les contraintes du lot |
| Préférences par format | `tools/editorial_policy.py` | Le prompt et la vue présentent le même repère au curateur |
| Choix des passages | Curateur | `plan.json` contient les bornes et les observations qui motivent les coupes |
| Acceptation du plan | Validation | Les erreurs techniques bloquent. Les alertes orientent la relecture |
| Cadrage, texte, audio | Rendu | MP4 et manifeste décrivent la sortie réelle |
| Conformité et livraison | QA et orchestration | Le lot compte les exports effectivement validés |

Pour ajouter un format éditorial, ajoute son repère au catalogue puis vérifie la préparation du pack. Un effet vidéo relève du moteur de rendu. Une nouvelle étape qui produit un fichier doit identifier son entrée et sa sortie pour que la reprise puisse retrouver le travail déjà effectué.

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

## Montage et manifeste

Un plan de montage facultatif se référence par le champ `edit_plan` du clip. Le schéma `shorty.edit/v1` contient `source_start`, la base de temps `clip_relative` et des intervalles contigus couvrant la durée du passage. Les compositions prises en charge incluent le plan large, le cadrage centré, le duo, les panneaux et le B-roll local selon le mode. L'audio source continue pendant un B-roll.

Sans plan fourni, le pipeline podcast combine les tours de parole de Sherpa-ONNX avec le suivi des visages et les changements de plan. Les poids locaux sont dans models/podcast/. Une installation de pyannote peut utiliser des poids locaux via `SHORTY_DIARIZATION_MODEL`. Le rapport du montage peut inclure `approved_bounds`, `audio_boundaries`, `shots`, `turns`, `visual_evidence` et les intervalles de rendu effectifs.

Un profil de campagne peut définir `"framing_focus": "scene"` pour une démonstration de cuisine, de produit ou une action qui occupe l’image. Le moteur ajuste le plan entier au cadre de sortie avec des bandes si nécessaire. `"framing_focus": "speaker"` permet de suivre l’orateur visible sur la base de la concordance entre la voix et le mouvement des lèvres. Lorsque cette concordance manque, le rendu garde le plan large ou cadre le seul visage visible. Le profil peut aussi omettre ce champ ou utiliser `"auto"` pour les réglages automatiques habituels.

`batch`, y compris via `campaign run`, applique le réglage aux modes `full`, `smart`, `card` et `crop_card_title`. Un plan de montage fourni ou un mode fixe comme `stream_split` prévaut. Les commandes `batch` et `render` acceptent `--framing-focus` pour surcharger le profil. Un `--duo-mode split` compatible prévaut sur la préférence `scene` du profil.

Le fichier `shorty.manifest/v1` consigne l'identité des entrées, le montage, les options pertinentes et le SHA-256 de l'export. `--skip-existing` vérifie l'identité et le contenu de l'export avant de le réutiliser.

## Captions avancées

Le plan de captions référencé par `editorial_plan` décrit des scènes ordonnées et des mots horodatés en temps relatif au clip. `source_start` correspond à la borne approuvée. Le handoff fournit aussi les changements de plan et les indices d'attribution voix–visage quand ils sont disponibles. Les compositions et les réglages de chaque style sont définis par les trois chartes dans [styles/](../styles/).

Les formats et les zones de texte sont définis par [formats_spec.json](../formats_spec.json).
