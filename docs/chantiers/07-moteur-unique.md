# Chantier 7 · Un seul moteur : retirer Shorty 3, livrer une campagne

Validée par l'utilisateur le : à remplir avant de commencer.

## But

Shorty ne garde que le moteur qui rend les clips de campagne. Le second moteur, Shorty 3, qui sert aux vidéos racontées avec des images et aux projets à plusieurs pistes, est retiré. Une vraie campagne est ensuite livrée avec le moteur restant.

Décision de l'utilisateur, 23 décembre 2026 : « retire tt ce qui concerne Shorty 3 les rendus racontées image ». La première version de cette fiche proposait de fusionner les deux moteurs.

## Ce qui disparaît

| Élément | Détail |
|---|---|
| Vidéos racontées | Commande `shorty story` et voix de synthèse associée |
| Projets à plusieurs pistes | Commande `shorty project`, leur SDK, leurs aperçus, leur cache et leurs tâches de fond |
| Campagne vers projet | Option `batch --save-project` et celles qui en dépendent |
| Outils MCP des projets | Tous, sauf ceux des clips : `effects`, `sounds`, `clip-show`, `clip-preview`, `clip-edit` |
| Code | Environ 4 000 lignes dans `tools/`, plus les scripts de mesure de Shorty 3 |
| Tests | Environ 80 tests qui ne vérifient que ce code. `check.py` refuse d'habitude qu'un test disparaisse : la validation de cette fiche vaut accord pour ceux-là seulement, et leur liste figurera dans les résultats |
| Documents | Guides Shorty 3. Les anciens audits restent, comme historique |

Tout reste récupérable dans l'historique Git.

## Périmètre

| Étape | Contenu |
|---|---|
| 1 · Séparer | Les outils MCP des clips passent dans leur propre fichier. Les tests utiles aux campagnes sont détachés de Shorty 3 |
| 2 · Retirer | Le code, les tests et les documents listés plus haut |
| 3 · Un seul lancement | `tools/duo_revision.py` et `tools/silence_cutter.py` passent par `tools/ffmpeg.py` |
| 4 · Révision de duo | Elle devient un montage, corrigible avec `clip edit` |
| 5 · Campagne | `campaign run` appelle des fonctions au lieu de fabriquer des arguments de ligne de commande |
| 6 · Vraie campagne | Une campagne choisie par l'utilisateur, du brief à la livraison |

## On ne touche pas

- L'image et le son des clips de campagne.
- Les commandes, options et fichiers JSON des campagnes et des clips.
- Les vidéos et projets déjà produits par l'utilisateur, dans `output/` et `experiments/`. Les vidéos restent lisibles, mais les projets Shorty 3 ne pourront plus être ouverts avec cette version.
- Le réglage des sons, reporté : voir [Plus tard](../PLUS_TARD.md).

## Preuve attendue

- [ ] Plus aucun code, commande, test ou guide actif ne parle de Shorty 3. Recherche dans le dépôt à l'appui.
- [ ] Liste des tests retirés, chacun ne vérifiant que Shorty 3.
- [ ] Un seul fichier encode les vidéos livrées, vérifié par `check.py`. Les fichiers temporaires d'analyse sont à part.
- [ ] Le serveur MCP répond avec les cinq outils des clips.
- [ ] Une révision de duo donne la même image et le même son qu'avant, et se corrige avec `clip edit`.
- [ ] Lignes de code avant et après.
- [ ] Les 186 combinaisons et les huit clips de référence passent, sans remplacer un clip.
- [ ] Une vraie campagne est livrée et validée par l'utilisateur.
- [ ] `check.py full` réussi.

## Résultats

À remplir.
