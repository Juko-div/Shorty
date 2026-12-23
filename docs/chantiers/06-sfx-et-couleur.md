# Chantier 6 · SFX sur un mot, puis couleur

Validée par l'utilisateur le : 23 décembre 2026, dans la conversation (« A ! »).

## But

L'IA pose un son précis sur un mot précis, et donne une ambiance de couleur à un clip. C'est aussi l'épreuve du moteur : chaque effet doit s'ajouter sans toucher au reste.

## Ce qui existe déjà

- L'effet `audio.accents` sait suivre un mot. Mais il faut lui donner un chemin de fichier, une durée et un volume. L'IA ne sait pas quels sons existent.
- L'exposition, la netteté et un filtre FFmpeg écrit à la main existent. Il n'y a ni contraste, ni saturation, ni chaleur en réglage simple, ni fichier LUT (table de couleurs toute faite).

## Périmètre

| Étape | Contenu |
|---|---|
| 1 · Catalogue des sons | Une commande et un outil MCP listent les sons présents dans `assets/audio/` : nom, durée, usage |
| 2 · Son sur un mot | Un nouvel effet : le nom du son, le mot, un volume. Il suit la coupe. Un son absent du catalogue est refusé avec un code |
| 3 · Dès la proposition des clips | Le plan d'un clip accepte ces sons et la couleur. Rien n'est ajouté sans demande, comme aujourd'hui |
| 4 · Couleur | Un nouvel effet : contraste, saturation, chaleur. Un autre pour appliquer un fichier LUT, dont le contenu compte dans l'identité du clip |
| 5 · Correction | Sons et couleurs se changent avec `clip preview` et `clip edit`, sans code propre à ces effets |

- Fichiers : un fichier par effet dans `tools/engine/capabilities/`, `tools/decide/`, `tools/cutter.py`, la lecture du plan (`tools/cli.py`, `tools/campaign_render.py`, `tools/manifest.py`), une commande dans `tools/commands/`, `tools/shorty3_mcp.py`, `RUNBOOK.md`.

## Choix de l'utilisateur

Choix A, validé avec la fiche.

Comment choisir la couleur d'un clip ?

| Choix | Effet |
|---|---|
| **A · Réglages, plus trois ambiances prêtes** (conseillé) | L'IA peut choisir « naturel », « chaud » ou « cinéma » par son nom, ou régler elle-même. L'utilisateur valide les trois sur un vrai clip avant qu'elles entrent dans Shorty |
| B · Réglages seuls | Plus simple. Chaque IA dose à sa façon, donc un rendu moins constant d'un clip à l'autre |

## On ne touche pas

- L'image et le son des clips qui n'utilisent pas ces effets.
- Les options et les effets existants : `--text-sfx`, `--podcast-sfx`, `--intro`, censure, son d'argent, exposition, netteté.
- Musique, B-roll, transitions et motion design : voir [Plus tard](../PLUS_TARD.md).
- Projets Shorty 3 : chantier 7.

## Preuve attendue

- [x] Ajouter chaque effet ne modifie aucun autre effet, ni `montage.py`, ni `render.py`. Vérifié dans les commits.
- [x] Un son posé sur un mot tombe dessus à une image près, mesuré dans la vidéo, et y reste quand la coupe bouge.
- [x] Le son ne couvre pas la voix et ne sature pas : niveaux mesurés.
- [x] Son inconnu, mot inconnu, LUT absente ou illisible : un test pour chacun, avec son code d'erreur.
- [x] Un plan de campagne avec sons et couleur donne le clip attendu. Le relancer ne refait pas le clip.
- [x] Changer le contenu d'une LUT change l'identité du clip.
- [x] Un agent sans contexte ajoute un son sur un mot et une couleur avec les seules commandes et leur aide.
- [x] Les 186 combinaisons et les huit clips de référence passent, sans remplacer un clip.
- [x] L'utilisateur écoute les sons et regarde les couleurs sur un vrai clip. Sons écoutés et jugés à régler, réglage reporté par l'utilisateur le 23 décembre 2026 : « on fera les réglages de son après ». Couleurs montrées, sans avis donné : voir Résultats.
- [x] `check.py full` réussi.

## Résultats

Chantier clos à la demande de l'utilisateur de passer à la suite, avec deux points ouverts.

| Point ouvert | État |
|---|---|
| Réglage des sons | Reporté par l'utilisateur, noté dans [Plus tard](../PLUS_TARD.md). Les sons marchent, mais sont trop faibles et pas assez fondus |
| Ambiances naturel, chaud, cinéma | Montrées sur deux vidéos. L'utilisateur n'a pas dit s'il les valide. Elles ne servent que si on les demande, et leurs valeurs peuvent changer |

| Preuve | Résultat |
|---|---|
| Ajout sans toucher au reste | Trois fichiers d'effet. Aucun autre effet, ni `montage.py`, ni `render.py` modifié. `graph.py` accepte maintenant une apostrophe dans un chemin, et `clip_files.py` lit le codage des couleurs de la source |
| Son sur son mot | À une image près dans la vidéo rendue, avant et après déplacement de la coupe |
| Niveaux | Sur le clip Lacy, sons 1 à 8 dB sous la voix, pic à 0,95 au plus dans les tests. L'écoute les juge trop faibles : la mesure ne suffit pas |
| Campagne avec sons et couleur | Lot `chantier6_essai` : clip attendu, relance en 10 s sans refaire le clip |
| Agent sans contexte | Deux sons et une couleur ajoutés en un rendu de 21 s, avec la seule aide |
| `check.py full` sur `f2bf5c6` | Réussi : 247 tests, 1 ignoré, 559 s. Aucun clip de référence remplacé, commandes des 186 combinaisons inchangées |

- **Relecture par un agent sans contexte** : dix défauts trouvés, corrigés dans `f2bf5c6`. Les corrections n'ont pas été relues une seconde fois.
- **Catalogue** : 153 sons. Usages écrits d'après les noms de fichiers, repères calculés sans écoute.
- **Fichiers hors de la liste** : `tools/curation.py`, `tools/curation_guard.py` et `tools/commands/campaign_run.py`, pour vérifier le plan, et les deux fichiers cités plus haut.

**Première écoute par l'utilisateur, 23 décembre 2026 : sons à revoir.** Déclencheur et souffle entendus mais trop faibles. « Vine boom » inaudible : le clip s'arrête 0,29 s après le mot, soit 29 % de l'énergie du son, surtout dans des graves que la voix couvre. Demandé : des sons fondus dans la vidéo, calés sur leur moment utile, sans gêner la voix. Réglage à faire à partir de vidéos de référence qu'il pense fournir.
