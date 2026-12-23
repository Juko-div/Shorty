# Chantier 7 · Moteur unique pour Shorty 3 et les campagnes

Validée par l'utilisateur le : à remplir avant de commencer.

## But

Shorty a encore deux moteurs de rendu. Le premier rend les clips de campagne. Le second, Shorty 3, rend les projets à plusieurs pistes, comme les vidéos racontées à partir d'images et d'une voix. Chaque amélioration doit être faite deux fois. Après ce chantier, il n'y en a plus qu'un, et une vraie campagne est livrée avec lui.

## Constat dans le code

- Quatre fichiers lancent encore eux-mêmes un encodage final : `tools/shorty3.py`, `tools/shorty3_cache.py`, `tools/duo_revision.py` et `tools/silence_cutter.py`. Les clips de campagne passent par `tools/ffmpeg.py`.
- Un projet Shorty 3 ne connaît ni les sons sur un mot, ni les ambiances de couleur.
- Une révision de duo n'a pas de montage : elle ne peut pas être corrigée avec `clip edit`.
- `campaign run` fabrique des arguments de ligne de commande pour appeler le reste de Shorty.

## Périmètre

| Étape | Contenu |
|---|---|
| 1 · Protéger | Des clips de référence pour les projets Shorty 3 et la révision de duo, faits avec le code actuel |
| 2 · Un seul lancement | Ces quatre fichiers passent par `tools/ffmpeg.py` : secours, annulation et écriture sûre au même endroit |
| 3 · Effets partagés | Les projets Shorty 3 utilisent les effets de `tools/engine/capabilities/` pour le son sur un mot et la couleur |
| 4 · Révision de duo | Elle devient un montage, corrigible avec `clip edit` |
| 5 · Campagne | `campaign run` appelle des fonctions au lieu de fabriquer des arguments. L'ancien code remplacé est supprimé |
| 6 · Vraie campagne | Une campagne choisie par l'utilisateur, du brief à la livraison |

## Choix à faire par l'utilisateur

Jusqu'où fusionner Shorty 3 ?

| Choix | Effet |
|---|---|
| **A · Garder ses projets, partager le moteur** (conseillé) | Les projets et leurs commandes ne changent pas. Le rendu et les effets deviennent communs |
| B · Un seul format pour tout | Projets et clips auraient le même fichier. Plus pur, mais bien plus long, et il faudrait convertir les projets existants |

Autre information à donner : quelle campagne livrer à l'étape 6.

## On ne touche pas

- L'image et le son des clips de campagne et des projets existants.
- Les commandes, les options et les fichiers JSON existants, projets Shorty 3 compris.
- Le réglage des sons, reporté : voir [Plus tard](../PLUS_TARD.md).
- `reframer.py`, sauf besoin démontré.

## Preuve attendue

- [ ] Projets Shorty 3 et révision de duo : même image et même son qu'avant, sur des clips de référence.
- [ ] Un seul fichier encode les vidéos livrées, vérifié par `check.py`. Les fichiers temporaires d'analyse sont à part.
- [ ] Un projet Shorty 3 reçoit un son sur un mot et une couleur, avec les mêmes effets que les campagnes.
- [ ] Une révision de duo est corrigée avec `clip edit`.
- [ ] Un rendu annulé ou interrompu ne laisse aucun fichier cassé, dans les deux usages.
- [ ] Lignes de code avant et après, ancien code supprimé.
- [ ] Les 186 combinaisons et les huit clips de référence passent, sans remplacer un clip.
- [ ] Une vraie campagne est livrée et validée par l'utilisateur.
- [ ] `check.py full` réussi.

## Résultats

À remplir.
