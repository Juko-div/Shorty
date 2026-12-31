# Chantier 18 · La page Montage

Validée par l'utilisateur le : à remplir avant de commencer.

Demandé par l'utilisateur le 28 décembre 2026. Reprend, en plus simple, l'éditeur de la [vision Studio](../archives/STUDIO.md).

## But

Une page de l'application où l'on ouvre un clip, où l'on place des éléments sur une timeline et où l'on règle l'image et la musique. On peut aussi demander un changement à l'IA depuis cette page. Shorty rend exactement ce qui est affiché dans les réglages.

Ce n'est pas CapCut : pas de montage de plusieurs vidéos, pas d'images clés.

## Comment les réglages arrivent à Shorty

Un clip a déjà un **montage** : un fichier qui contient la source, la coupe, les mots et chaque effet avec ses valeurs. Le moteur rend ce fichier, rien d'autre. La page modifie ce même fichier.

1. La page ouvre un **brouillon** du montage. Le clip rendu ne change pas.
2. Un geste terminé devient une correction, par exemple « musique, volume -3 » ou « bruitage au mot w12 ».
3. Shorty vérifie la correction, l'écrit dans le brouillon et renvoie le résultat. **La page affiche ce que Shorty a relu, pas ce qu'elle croit avoir envoyé.**
4. L'IA utilise les mêmes corrections sur le même brouillon.
5. « Rendre » donne le brouillon au moteur, qui crée une nouvelle version. L'ancienne reste.

Il n'y a donc aucune traduction entre l'éditeur et le rendu, et pas deux façons de faire.

## Ce que l'on voit

| Zone | Contenu |
|---|---|
| Lecteur | Le clip, avec lecture et pause |
| Timeline | Vidéo, titre, sous-titres, musique, bruitages, image. On déplace, on raccourcit, on supprime |
| Réglages | Ceux de l'élément choisi. Les curseurs et leurs limites viennent du catalogue du moteur |
| Demande à l'IA | « Baisse la musique ici », « rends l'image plus chaude ». L'IA reçoit le clip, l'élément choisi et la position de lecture |

Un bruitage peut rester attaché à un mot : si la coupe bouge, il suit. Chaque changement s'annule, qu'il vienne de la main ou de l'IA.

## Ce qu'il faut adapter dans Shorty

Vérifié dans le code le 28 décembre 2026.

| Besoin | Aujourd'hui | À faire |
|---|---|---|
| Décrire un montage, le corriger, garder les versions | Existe : `clip show`, `clip edit` | Rien |
| Limites des réglages pour les curseurs | Existe : `effects --json` donne minimum, maximum et valeur par défaut | Rien |
| Lumière générale, contraste, saturation, chaleur | Existe : `image.exposure`, `image.color` | Rien |
| Hautes lumières et ombres séparées | Absent | Nouvel effet |
| Netteté | Existe : `image.sharpen` | Rien |
| LUT et sa force | Existe : `image.lut` | Rien |
| Grain | Absent. Le filtre existe dans FFmpeg | Nouvel effet |
| Musique | Absent | [Chantier 17](17-musique.md), avant celui-ci |
| Brouillon, annulation, travail à deux avec l'IA | Absent : `clip edit` rend tout de suite | Commandes de brouillon, avec un numéro de révision. Si l'IA et l'utilisateur changent la même chose, rien n'est écrasé en silence |
| Image réglée sur un passage seulement | Absent : les réglages d'image valent pour tout le clip | Dernière étape |
| Aperçu rapide | **Trop lent**, voir plus bas | Étape 0 |

### Le point difficile : voir le résultat en direct

`clip preview` donne une image exacte en 13 à 17 s, et un extrait de 4 s en 19 s. Mesuré sur un clip Caylus de 21 s, trois images et un extrait, PC utilisé en même temps. C'est trop lent pour bouger un curseur.

Solution proposée : Shorty prépare une fois une petite vidéo déjà cadrée. La page la lit et pose par-dessus la couleur, le titre, les sous-titres et les sons. Les couleurs sont calculées par Shorty sous forme de table, puis appliquées par la carte graphique. La netteté, le grain et le fondu de la musique sont **proches** du rendu, pas identiques. Un bouton « Image exacte » demande au moteur la vraie image.

Les valeurs transmises, elles, sont toujours exactes.

## Périmètre

| Étape | Contenu | L'utilisateur peut |
|---|---|---|
| 0 · Essai | Un clip dans la page, lecture, un curseur de couleur et une musique en direct. Fluidité et mémoire mesurées | Dire si c'est agréable. Sinon, on revoit le choix avant de continuer |
| 1 · Moteur | Brouillon, annulation, révisions. Effets grain, hautes lumières et ombres | Rien de visible, sauf par l'IA |
| 2 · Réglages | Lumière, contraste, saturation, chaleur, netteté, grain, LUT. Bouton « Rendre » | Régler l'image d'un clip et le rendre |
| 3 · Timeline | Musique, bruitages, titre et coupe à déplacer | Placer ses sons à la souris |
| 4 · IA | Boîte de demande dans la page, sur le même brouillon | Demander un changement et l'annuler |
| 5 · Passages | Un réglage d'image sur une partie du clip | Assombrir seulement un moment |

Chaque étape est montrée avant la suivante. On peut s'arrêter après l'étape 2 et avoir une page utile.

## On ne touche pas

- Le rendu des clips existants et des campagnes.
- `clip edit`, `clip show` et leurs réponses.
- Plusieurs vidéos à la suite, transitions, B-roll, images clés, effets de lumière dessinés sur l'image : plus tard.

## Risques

- **Mémoire.** Le PC a 8 Go. Une seule vidéo ouverte à la fois, tout libéré en quittant la page.
- **Écart entre l'aperçu et le rendu.** Mesuré à chaque étape sur les mêmes instants, et annoncé dans la page quand il se voit.
- **Clips sans montage.** 42 fichiers sur 201 dans `output/` ont leur montage à côté d'eux. Les 20 clips Caylus livrés sont reliés à l'un d'eux. Les autres se lisent mais ne s'ouvrent pas dans la page.
- **Source déplacée.** Le rendu repart de la vidéo d'origine. Si elle manque, la page le dit à l'ouverture.

## Preuve attendue

- [ ] Étape 0 : images par seconde, délai entre le curseur et l'image, et mémoire mesurés, puis avis de l'utilisateur.
- [ ] Un test envoie chaque réglage de la page et retrouve la même valeur dans le montage rendu.
- [ ] Le même changement fait à la main et par l'IA donne le même brouillon.
- [ ] Annuler ramène exactement le brouillon d'avant.
- [ ] Un changement de l'IA et un changement de l'utilisateur au même moment : aucun n'est perdu en silence.
- [ ] Un vrai clip réglé dans la page, avec musique, bruitage, LUT, netteté et grain, puis rendu et validé par l'utilisateur.
- [ ] Clips de référence inchangés, `check.py full` réussi, relecture par un agent sans contexte.

## Résultats

Rien de codé.
