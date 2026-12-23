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

- [x] Un montage avec bip, son d'argent, sous-titres et plans, recoupé d'une seconde plus tôt puis plus tard : chaque effet reste sur son mot, à une image près, mesuré sur la vidéo rendue.
- [x] Recouper puis revenir à la coupe d'origine redonne exactement la même commande FFmpeg.
- [x] Mot supprimé, zone non analysée et réglage faux : un test pour chacun, avec son code d'erreur.
- [x] Le catalogue liste tous les effets. Un effet ajouté dans un nouveau fichier y apparaît sans autre modification.
- [x] Un agent sans contexte, avec le catalogue seul, écrit un montage valide et rendu, sans lire le code.
- [x] Les 186 combinaisons et les huit clips de référence passent, sans remplacer un clip.
- [x] L'utilisateur regarde le même extrait avant et après le déplacement de la coupe.
- [x] `check.py full` réussi.

## Résultats

Le code est écrit et contrôlé. L'utilisateur a reçu l'extrait coupé à deux endroits et demandé la clôture le 23 décembre 2026 : « Oui, clos le chantier 4 ».

**Principe** : recouper ne modifie aucune décision. Seuls le début et la durée changent, et les instants sont recalculés au rendu. Un mot sorti de la coupe revient avec ses effets si la coupe s'élargit.

| Rôle | Fichiers |
|---|---|
| Mots, recoupe | `tools/engine/montage.py` (`recut`), `tools/decide/words.py` |
| Types de réglages, ancres | `tools/engine/settings.py` |
| Codes d'erreur | `tools/engine/errors.py` |
| Fichiers écrits juste avant le rendu | `tools/clip_files.py` |
| Catalogue | `tools/engine/catalogue.py`, `shorty effects --json`, outil MCP `effects` |

**Preuves**

- Contrôle complet : `check.py full` réussi sur `dfcd816`, avec les huit clips de référence, aucun remplacé.
- 186 combinaisons sur 186 : commandes FFmpeg identiques au caractère près à celles du chantier 3.
- `tests/test_recut_render.py` rend trois coupes d'une vidéo synthétique. Changement de plan, trois sous-titres, bip et son d'argent restent à leur instant de la source, à une image près.
- Vrai extrait de bande-annonce coupé à 8,0 s puis à 10,4 s : le son du passage commun est aligné, décalage mesuré 0 ms.
- Aller-retour, mot supprimé, zone non analysée, réglages faux, effet ajouté par un seul fichier : `tests/test_recut.py`.
- Un agent sans contexte a écrit un montage avec le catalogue seul. Il a été accepté et rendu du premier coup. Ses remarques ont servi à préciser le catalogue.

**Relecture** par un agent neuf sur `3ca815a` : 14 points, tous corrigés dans `21d190a`, dont un son de sous-titre qui pouvait disparaître d'un clip actuel dans un cas rare. Une revue de sécurité automatique a fait restreindre les tailles écrites en texte (`dfcd816`). Ces corrections ont leurs tests, mais n'ont pas été relues par un autre agent.

**Limites**

- Un clip au cadrage automatique, ou dont les sous-titres source ont été cherchés, ne peut pas être élargi au-delà de sa première coupe. C'est la règle validée, mais elle concerne la plupart des clips de production. Voir [Plus tard](../PLUS_TARD.md).
- Aucune commande ne recoupe encore un clip : c'est le chantier 5.
- Une position de logo inconnue est toujours remplacée par le coin en bas à gauche pour les campagnes, comme avant. Dans un montage écrit à la main, elle est refusée.
