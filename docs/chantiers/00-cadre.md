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

- [ ] `check.py full` réussit sur l'ensemble des tests.
- [ ] Le contrôle refuse chaque type d'écart, démontré sur une copie.
- [ ] Un vrai `git commit` est bloqué quand une règle est violée.
- [ ] Un agent neuf, sans contexte, retrouve le chantier en cours, la suite et les règles.

## Résultats

En cours.
