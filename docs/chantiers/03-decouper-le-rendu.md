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

- [ ] Commandes FFmpeg identiques avant et après, ou chaque différence expliquée et sans effet sur les clips de référence.
- [ ] Les huit clips de référence passent, sans qu'aucune référence soit remplacée.
- [ ] `cut_and_reframe` passe sous 250 lignes, l'ancien code est supprimé, et la dette enregistrée baisse.
- [ ] Un effet d'essai s'ajoute avec un seul nouveau fichier, sur une copie.
- [ ] Un vrai extrait avec visages, rendu avant et après, est comparé puis montré à l'utilisateur.
- [ ] `check.py full` réussi.

## Résultats

En cours.
