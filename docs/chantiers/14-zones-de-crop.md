# Chantier 14 · Zones de crop données par l'agent, et rendu qui ne bloque plus

Demandé par l'utilisateur le 25 décembre 2026, à faire tout de suite : « l'outil doit être en mesure de prendre ce que tu vas lui dire et pouvoir faire le format en question ». Cette demande vaut validation du périmètre ci-dessous. La fiche a été écrite après, sans relecture de sa part.

## But

Une fois les extraits choisis, l'agent regarde la vidéo, mesure les zones à garder et les écrit dans le plan de montage. Shorty fait le format demandé, sans script à côté.

## Périmètre

- Plan de montage (`edit_plan`) : un cadrage `areas`, avec une zone `top` et une zone `bottom`, en pixels de la source `[x, y, largeur, hauteur]`. Chaque zone remplit sa moitié sans être déformée.
- Une zone qui sort de l'image ou mal écrite est refusée avant le rendu, avec un message clair.
- Format horizontal : `wide` et `window_16x9` existent déjà. On vérifie et on documente.
- Recherche des sous-titres incrustés : lecture en continu au lieu d'un saut toutes les 0,2 s.
- Ajouté pendant le chantier : un clip terminé n'est plus perdu quand Windows garde le fichier occupé un instant. Vu sur le premier essai réel.
- Runbook : comment l'agent choisit et écrit ses zones.

## On ne touche pas

- Le rendu des formats existants et les styles de sous-titres.
- Ce que la recherche de sous-titres considère comme un sous-titre.

## Preuve attendue

- [x] Des tests qui échouaient avant et passent après.
- [x] Un vrai clip Caylus en split et un en horizontal, faits par la commande normale, sans mon script ni `--force-subs`.
- [x] Temps de la recherche avant et après, mêmes résultats sur de vraies sources.
- [ ] `scripts/check.py full` réussit.
- [x] Relecture par un agent sans contexte.
- [ ] L'utilisateur a regardé les clips.

## Résultats

25 décembre 2026, rien n'est commité.

- `tests/test_areas.py` : 12 tests, dont 11 vus en échec avant leur correction. Celui de la zone très étroite passait déjà.
- Split et horizontal faits avec `shorty.py batch`, sans `--force-subs`, sur 16,55 s de « 6 STARS » : 72 s et 58 s, un essai chacun. Clips dans `output/essai_c14/`, hors de git.
- Recherche de sous-titres, version finale : 14,1 s puis 1,0 s, et 8,8 s puis 0,9 s, sur 4 s de deux sources 1080p, un essai chacune. Aucun de ces passages n'a de sous-titres incrustés : l'égalité des images est vérifiée par les tests, pas sur une vraie source sous-titrée.
- Relecture par un agent sans contexte : un décalage sur les vidéos à débit variable, reproduit (1,3 s) puis corrigé. Zones contrôlées aussi lors d'une correction, zones étroites et clip rallongé traités. Reste : `batch` lancé sans `curate-check` ne refuse une zone hors image qu'au tour du clip.
- Tous les tests : 208 exécutés, 1 ignoré, 446 s, un seul échec, une fonction trop longue d'une ligne. Corrigé, puis règles et 9 modules concernés relancés avec succès. Les références d'image et de son n'ont pas changé.
- `check.py full` lui-même : non lancé, il refuse un dossier de travail qui contient des fichiers non indexés.
- Son des deux clips : non écouté.
