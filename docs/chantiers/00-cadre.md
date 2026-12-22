# Chantier 0 · Cadre de travail

Validée par l'utilisateur le : 22 décembre 2026, dans la conversation (« Lance le chantier 0 »).

## But

Travailler longtemps sur Shorty sans perdre la feuille de route ni déclarer fait ce qui ne l'est pas.

## Périmètre

- Commit local du travail en attente.
- Feuille de route d'une page, fiches de chantier, liste « Plus tard ».
- Règles de travail dans `AGENTS.md`.
- Contrôle automatique avant chaque commit : `scripts/check.py` et `.githooks/pre-commit`.

## On ne touche pas

- Le moteur : aucun changement dans `tools/`, hors commit du travail déjà en attente.
- Les anciens documents, conservés comme références.

## Preuve attendue

- [x] `check.py full` réussit sur l'ensemble des tests.
- [x] Le contrôle refuse chaque type d'écart, démontré sur une copie.
- [x] Un vrai `git commit` est bloqué quand une règle est violée.
- [x] Un agent neuf, sans contexte, retrouve le chantier en cours, la suite et les règles.

## Résultats

- `scripts/check.py full` sur `d61deb9`, dossier propre : 142 tests, 1 ignoré (transcription réelle, média absent), 104 s. La suite prenait 221 s avant.
- `python -m unittest tests.test_check` : 12 tests, un écart de chaque type refusé.
- Trois vrais `git commit` bloqués : import interdit dans le moteur, fichier oublié à l'indexation, limite de dette relevée.
- Un agent sans contexte a retrouvé le chantier, la suite et les règles. Il a aussi relevé dix défauts du cadre. Les défauts importants et moyens sont corrigés dans `d61deb9`.
- Commits : `2a52b0b` (travail en attente), `e369697`, `d61deb9`.

**Limites** : le contrôle s'active à la main sur une nouvelle copie, un merge automatique ne le déclenche pas, et il ne juge ni l'image ni le son. La relecture par l'agent portait sur `e369697`, pas sur les corrections qui ont suivi.
