# Chantier 3 · Découper le rendu autour du montage

Validée par l'utilisateur le : 23 décembre 2026, dans la conversation (« Oui je valide ! »).

## But

Remplacer `cut_and_reframe` (626 lignes, 39 paramètres), qui décide, compose et encode à la fois, par des morceaux séparés. Ajouter un effet ne demandera plus de modifier cette fonction.

## Périmètre

Le code est transformé sur place, un bloc à la fois. Chaque bloc finit par un commit, l'ancien code de ce bloc supprimé.

| Étape | Contenu |
|---|---|
| 0 · Filet | Comparer les commandes FFmpeg avant et après, sans rendu, sur beaucoup de combinaisons d'options. Y inclure les chemins sans clip de référence : flash, `stream_split`, « spatial », duo hybride, repli d'encodeur |
| 1 · Socle | `Montage` immuable, graphe FFmpeg qui gère entrées et étiquettes, un seul lancement d'encodage |
| 2 · Son | Bip, argent, effets, volume, fondus |
| 3 · Habillage | Titre, logo, carton de fin, couleur et netteté existantes, intro |
| 4 · Sous-titres | ASS, puis Editorial, Spatial, Kinetic et Motion, qui gardent leur dessin mais perdent leur code d'encodage |
| 5 · Cadrage | La détection décide avant le rendu. Le rendu reçoit un cadrage déjà choisi et ne lance plus de détecteur |

- Fichiers : `tools/cutter.py`, `tools/engine/`, les modules de sous-titres, `tools/reframer.py`, `tools/edit_plan.py`, `tools/clip_fx.py`.
- `cut_and_reframe` garde son nom et ses paramètres pour la CLI, les campagnes et le studio podcast. Elle ne fait plus que construire le montage puis le rendre.

## On ne touche pas

- L'image et le son, défauts connus compris.
- Les commandes, les options et les fichiers JSON existants.
- Le nombre de passes d'encodage. Le passage à une seule passe est dans [Plus tard](../PLUS_TARD.md).
- Le rendu de Shorty 3, prévu au chantier 7.
- Aucun nouvel effet.

## Preuve attendue

- [x] Commandes FFmpeg identiques avant et après, ou chaque différence expliquée et sans effet sur les clips de référence.
- [x] Les huit clips de référence passent, sans qu'aucune référence soit remplacée.
- [x] `cut_and_reframe` passe sous 250 lignes, l'ancien code est supprimé, et la dette enregistrée baisse.
- [x] Un effet d'essai s'ajoute avec un seul nouveau fichier, sur une copie.
- [x] Un vrai extrait avec visages, rendu avant et après, est comparé puis montré à l'utilisateur.
- [x] `check.py full` réussi.

## Résultats

Le code est découpé. L'utilisateur a reçu la comparaison avant / après et demandé la clôture le 23 décembre 2026 : « Oui, clos le chantier ». Les corrections issues de la relecture (`4a973cf`) n'ont pas été relues par un autre agent.

**Où se trouve chaque chose**

| Rôle | Fichiers |
|---|---|
| Décider | `tools/decide/` : cadrage, habillage, sous-titres, son |
| Décrire le clip | `tools/engine/montage.py`, enregistrable en JSON |
| Un effet, un fichier | `tools/engine/capabilities/` |
| Rendre | `tools/render.py`, et `tools/drawn_captions.py` pour les sous-titres dessinés |
| Lancer l'encodage | `encode`, dans `tools/ffmpeg.py` |

**Contrôle complet** : `check.py full` réussi sur `4a973cf`, 177 tests dont 1 ignoré, 212 s. `cut_and_reframe` passe de 626 à 179 lignes, et quatre modules n'encodent plus eux-mêmes.

**Commandes FFmpeg** : `tests/test_render_commands.py` compare 186 combinaisons d'options, de visages et de pannes, sans rendu. Les étiquettes et l'ordre des fichiers d'entrée changent. Les autres différences avec le code d'avant :

- le filtre `null`, sans effet, disparaît quand l'intro flash est refusée (2 cas) ;
- `-vcodec rawvideo`, déjà implicite, disparaît de Motion (5 cas) ;
- une seconde remise à zéro de l'horloge disparaît des commandes qui sous-titrent une vidéo entière (2 cas).

**Vrais extraits** : cinq extraits rendus avec l'ancien et le nouveau code (suivi de visages avec Kinetic, solo et duo, stream, « spatial », flash). 3 453 trames d'image et de son comparées, écart zéro. Pour l'extrait solo et duo, les segments ont été imposés aux deux versions, la source n'en déclenchant pas.

**Effet d'essai** : un vignettage ajouté avec un seul fichier sur une copie, puis rendu.

**Relecture** par un agent neuf : aucune différence d'image ou de son. Trois défauts corrigés, chacun avec un test qui échouait avant : rendu bloqué si le dessin d'une image échouait, transcription inutilisée mais illisible qui arrêtait le rendu, son inconnu ignoré.

**Changements de comportement en cas de panne**

- `render-editorial` signale maintenant un encodage raté. Avant, la commande annonçait un succès.
- Un encodage Motion raté donne le même message court que les autres styles, le détail FFmpeg est affiché au-dessus.

**Écart avec le périmètre** : le placement « spatial » reste calculé entre les deux encodages, car il a besoin de l'image déjà cadrée. Noté dans [Plus tard](../PLUS_TARD.md).
