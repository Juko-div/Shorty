# Shorty AI — Point d'Entrée Agents (Antigravity / Gemini / Codex)

> [!IMPORTANT]
> 🧠 **CERVEAU OPÉRATIONNEL UNIQUE : [RUNBOOK.md](RUNBOOK.md)**
> Lire et suivre strictement **[RUNBOOK.md](RUNBOOK.md)** et le contrat portable **[AGENTS.md](AGENTS.md)**.
> Ce fichier est un simple pointeur sans aucune règle concurrente.

## Rappel immédiat
- **Zéro API externe** : tout tourne localement (Whisper + FFmpeg).
- **Délégation obligatoire** : l'agent principal orchestre la CLI (`analyze` -> `curate-check --fix` -> `prepare-captions` -> `batch` -> `qa`) et **délègue toujours** la sélection des clips au sous-agent **`shortform-curator`** (`curator_prompt.md` + `curation_view.md`) et les captions complexes au sous-agent **`shorty-editorial-director`** (`captions_handoff/director_prompt.md`).
- **Références** : [RUNBOOK.md](RUNBOOK.md) · [AGENTS.md](AGENTS.md) · [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [TROUBLESHOOTING.md](TROUBLESHOOTING.md).
