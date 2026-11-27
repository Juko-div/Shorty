# Shorty AI — Contrat Portable des Agents

> [!IMPORTANT]
> 🧠 **CERVEAU OPÉRATIONNEL UNIQUE : [RUNBOOK.md](RUNBOOK.md)**
> Consulte **toujours** `RUNBOOK.md` en priorité. Il contient le workflow officiel en 6 étapes, les commandes exactes et l'index complet. Ce fichier ne définit aucune règle concurrente.

Les fichiers `GEMINI.md` et `agent.md` renvoient tous ici et vers `RUNBOOK.md`.

## Répartition stricte des rôles (Zéro API • Délégation obligatoire)

- **Agent Principal (Orchestrateur — Antigravity / Codex / Claude Code)** :
  - Exécute les commandes officielles `python shorty.py` (`analyze`, `curate-check --fix`, `prepare-captions`, `batch`, `qa`).
  - **Délègue systématiquement** toute sélection de clips au sous-agent **`shortform-curator`** et toute composition de captions complexes au sous-agent **`shorty-editorial-director`**.
  - Contrôle le guardrail et le `plan_quality_score`, puis mène la tâche jusqu'aux exports finaux dans `output/` et leur audit `qa`.
- **Sous-Agent [`shortform-curator`](docs/agents/shortform-curator.md)** :
  - Reçoit `curator_prompt.md`, la vue complète `curation_view.md` et `transcript.json`.
  - Décide exclusivement des clips, bornes exactes et titres (sélection en 2 passes, zéro heuristique).
- **Sous-Agent [`shorty-editorial-director`](docs/agents/shorty-editorial-director.md)** :
  - Reçoit `captions_handoff/director_prompt.md`, les timings clip-relatifs et la charte machine unique ([styles/editorial.json](styles/editorial.json), [styles/kinetic.json](styles/kinetic.json) ou [styles/motion.json](styles/motion.json)).
  - Compose les plans de captions des clips déjà approuvés sans modifier les bornes ni les titres.
- **Moteur Local Python / FFmpeg** :
  - Transcription 100 % locale (`faster-whisper`), détection visuelle, validation guardrail, recadrage et rendu broadcast (`yuv420p`, `-14 LUFS`, micro-fondues `afade`). **Aucune clé API LLM externe n'est requise.**

## Résumé du workflow obligatoire

1. **Préparer** : `python shorty.py analyze VIDEO --campaign NOM --count N` génère `campaigns/curation/<stem>/` (`curator_prompt.md`, `curation_view.md`, `transcript.json`, `request.json`). **Aucun rendu automatique.**
2. **Déléguer la curation** : Spawner le sous-agent `shortform-curator` avec `curator_prompt.md` + `curation_view.md` + `transcript.json` -> écrire `plan.json`.
3. **Valider & Scorer** : `python shorty.py curate-check PLAN.json --video VIDEO --campaign NOM --fix`. Si `valid=false` ou `plan_quality_score < 80`, renvoyer les diagnostics au sous-agent curateur.
4. **Déléguer les captions (si `editorial` / `kinetic` / `motion`)** : `python shorty.py prepare-captions PLAN.json --style <style>` -> spawner `shorty-editorial-director` -> re-valider avec `--require-editorial`.
5. **Rendre** : `python shorty.py batch VIDEO --clips PLAN.json --campaign NOM`. Bornes, titres et plans fournis sont préservés sans replanning.
6. **Auditer** : `python shorty.py qa output/<dossier> --campaign NOM --contact-sheets`.

## Invariants techniques

- Respecter [formats_spec.json](formats_spec.json) : séparation stricte entre `--mode card` (**sans titre**, bandes noires vierges) et `--mode crop_card_title` (**avec titre permanent** en haut) ; préserver une source déjà verticale.
- Utiliser uniquement la CLI officielle (`output/` pour la production via `batch`, `experiments/previews/` pour les essais).
- `--skip-existing` est sécurisé par le manifeste cryptographique `shorty.manifest/v1`.
- Consulter [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) pour les contrats JSON et [TROUBLESHOOTING.md](TROUBLESHOOTING.md) pour le diagnostic.
