# Chantier 24 · Garder seulement les sous-titres actuels

Validée par l'utilisateur le : 31 décembre 2026. « Ouais, c'est bon, c'est bon. Tu peux mettre sur la branche principale. » Le chantier 23 attend pendant ce temps.

Demandé par l'utilisateur le 31 décembre 2026 : retirer les anciens modèles de sous-titres, garder les styles actuels, réécrire l'inversion en SF Pro, et montrer tous les styles gardés sur une vidéo.

## But

Une seule famille de sous-titres : les 13 styles de `tools/caption_styles`. Un nom proposé par l'outil est un style qui marche.

## Styles gardés

`cinema`, `duo` (par défaut), `editorial`, `escalier`, `impact`, `inversion`, `jaune`, `kinetic`, `motion`, `net`, `pastille`, `rebond`, `spatial`. Le choix `none` reste, pour un clip sans sous-titres.

## Périmètre

À retirer :

1. Les 49 noms de `SUBTITLE_TEMPLATES` dans `config.py`, et l'effet `captions.written` avec `tools/montage_captions.py` et l'écriture de `tools/subtitles.py`.
2. L'ancien dessin image par image de Kinetic, Motion, Editorial et Spatial : `captions.drawn`, `tools/drawn_captions.py`, et la partie dessin de leurs quatre fichiers.
3. Les scènes écrites à la main pour cet ancien dessin : `prepare-captions`, `editorial_plan`, `--require-editorial` et l'agent `shorty-editorial-director`. Les styles actuels composent leurs scènes seuls.

`editorial`, `motion` et `spatial` utilisent encore le découpage en scènes des anciens fichiers, et `kinetic` leurs listes de mots. Cette partie est déplacée à côté des styles, sans changer le résultat.

## Profils de campagne

| Ancien style | Nouveau | Profils |
|---|---|---|
| `simple` | `duo` | BabyYsel, Hunter Vess, Vexssa, Caylus GTA 6, Gentle Monster, Hey Girls |
| `gadzhi_yellow`, `advercase_yellow` | `jaune` | Campus Drivers, Iced Coffee Hour, LADbible, Reach Core, Reach Social Media Justice, Let Him Mansplain |
| `gadzhi_white` | `duo` | Solved Mark Manson |
| `difference_inter` | `inversion` | Skullpanda Doja Cat |
| `editorial_cinema` | `editorial` | The Living Room Podcast |

Avant de changer un profil, relire son brief : une règle de style imposée par la marque passe avant ce tableau, et se signale à l'utilisateur. Cela règle le point 21 de [À régler](../A_REGLER.md).

## Conséquences

- Un ancien nom donné à l'outil est refusé, avec la liste des styles gardés.
- Un clip déjà livré avec un ancien style reste intact, mais `clip edit` ne peut plus le corriger. Il faut le rendre à nouveau.
- Les plans larges `panels` et `typography` montrent le style du clip, au lieu de leur ancien texte plus grand.

## Tests

Retrait maximum convenu : 15 tests

Seulement ceux de l'ancien dessin et des scènes écrites à la main. Ceux qui utilisent `simple` ou `karaoke` pour vérifier autre chose passent à `duo`. Les images de référence changées sont montrées à l'utilisateur, ancienne et nouvelle, avant tout remplacement.

## On ne touche pas

- Les 13 styles, les titres, le cadrage, le son.
- Les vidéos de `output/`, et les branches `c8-sous-titres` et `c13-application`.

## Preuve attendue

- [x] `inversion` tient dans un fichier et passe les tests des styles.
- [x] Une vidéo montre les 13 styles sur le même passage.
- [ ] Les 13 styles rendus après le retrait donnent les mêmes images que cette vidéo.
- [ ] Aucun ancien nom ne reste dans le code, l'aide, l'application, les profils ou les consignes des agents.
- [ ] Chaque profil de campagne se charge, avec un style gardé.
- [ ] `scripts/check.py full` réussit, et une relecture par un agent sans contexte.

## Résultats

- `inversion` : commit `[C24] feat`. Contrôle rapide réussi, 525 tests. Modules de rendu non lancés.
- Vidéo : `output/essai_tous_les_styles/tous_les_styles.mp4`, 13 fois le même passage de 7,4 s de Blind Dating.
- Limite vue : sur un fond de luminosité moyenne, comme une chemise à carreaux, l'inversion se lit mal.
