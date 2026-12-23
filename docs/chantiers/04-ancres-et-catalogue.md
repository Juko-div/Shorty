# Chantier 4 · Ancres sur les mots et catalogue lisible par l'IA

Validée par l'utilisateur le : 23 décembre 2026, dans la conversation (« Je valide »).

## But

Accrocher un effet à un mot plutôt qu'à une seconde, pour qu'il suive quand la coupe bouge. Donner à l'IA la liste exacte des effets et de leurs réglages, pour qu'elle n'en invente pas.

Aujourd'hui, le montage ne contient que des secondes comptées depuis le début du clip. Si le début avance d'une seconde, tout ce qu'il contient se décale. Et aucune commande ne liste les effets disponibles.

## Périmètre

| Étape | Contenu |
|---|---|
| 1 · Mots | Le montage garde les mots du passage, avec un identifiant et leur instant dans la source, y compris un peu avant et après la coupe |
| 2 · Ancres | Un instant peut s'écrire de trois façons : sur un mot (début ou fin, avec un décalage), depuis le début du clip, ou depuis sa fin |
| 3 · Recouper | Une fonction change le début et la durée d'un montage. Les effets accrochés aux mots suivent, le titre reste au début, le carton reste à la fin |
| 4 · Sous-titres et cadrage | Ils suivent aussi la coupe. Les fichiers de sous-titres sont écrits à partir des mots du montage |
| 5 · Catalogue | `shorty effects --json` et un outil MCP : nom, description, réglages, valeurs permises et valeurs par défaut, tirés du code de chaque effet |

- **Mot supprimé par la coupe** : ses effets disparaissent, et la fonction en donne la liste.
- **Coupe élargie vers une partie jamais analysée** : refus clair, avec un code d'erreur stable. Aucun cadrage n'est deviné.
- **Réglage faux** : l'erreur nomme l'effet, le réglage et les valeurs permises, avec un code stable.
- Fichiers : `tools/engine/`, `tools/decide/`, `tools/cutter.py`, `tools/render.py`, une commande dans `tools/commands/`, `tools/shorty3_mcp.py`.

## On ne touche pas

- L'image et le son des clips actuels.
- Les commandes, les options et les fichiers JSON existants. La commande et l'outil MCP du catalogue s'ajoutent.
- Aucun nouvel effet : le premier SFX choisi sur un mot arrive au chantier 6.
- Corriger un clip déjà livré depuis une commande : chantier 5.

## Preuve attendue

- [ ] Un montage avec bip, son d'argent, sous-titres et plans, recoupé d'une seconde plus tôt puis plus tard : chaque effet reste sur son mot, à une image près, mesuré sur la vidéo rendue.
- [ ] Recouper puis revenir à la coupe d'origine redonne exactement la même commande FFmpeg.
- [ ] Mot supprimé, zone non analysée et réglage faux : un test pour chacun, avec son code d'erreur.
- [ ] Le catalogue liste tous les effets. Un effet ajouté dans un nouveau fichier y apparaît sans autre modification.
- [ ] Un agent sans contexte, avec le catalogue seul, écrit un montage valide et rendu, sans lire le code.
- [ ] Les 186 combinaisons et les huit clips de référence passent, sans remplacer un clip.
- [ ] L'utilisateur regarde le même extrait avant et après le déplacement de la coupe.
- [ ] `check.py full` réussi.

## Résultats

En cours.
