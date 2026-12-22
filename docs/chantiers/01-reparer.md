# Chantier 1 · Réparer les défauts de l'audit

Validée par l'utilisateur le : 22 décembre 2026, dans la conversation (« Okay vas-y »).

## But

Corriger les défauts confirmés avant de découper le moteur, pour ne pas les recopier dans le nouveau.

## Périmètre

| Défaut | Comportement voulu | Fichiers |
|---|---|---|
| Changer un mot relit toute la source | L'empreinte est gardée sur disque et recalculée si le fichier change (taille ou date), suivi des visages compris | `shorty3.py`, `shorty_sdk.py`, `manifest.py` |
| La force de netteté manque dans l'identité du clip | Deux forces différentes donnent deux identités | `manifest.py` |
| Une option inconnue est ignorée par le manifeste | Elle provoque une erreur claire | `manifest.py` |
| Un verrou laissé par un plantage bloque le projet ou une tâche | Le verrou est repris si son processus n'existe plus, jamais sinon | `shorty3.py`, `shorty3_jobs.py` |
| La reprise dépend du texte français des erreurs | Elle dépend de codes stables, les messages restent identiques et les lots déjà commencés restent lisibles | `qa.py`, `campaign_run.py` |
| Le paquet installé ne contient pas `config.py` | La commande `shorty` démarre depuis un environnement neuf. Embarquer polices, styles et modèles pour y rendre une vidéo reste hors périmètre | `pyproject.toml` |

## On ne touche pas

- L'image et le son produits, y compris les 24 i/s d'Editorial.
- Les commandes et les champs JSON existants.
- Les exports déjà livrés et leurs manifestes, qui restent lisibles.

## Preuve attendue

- [x] Un test par défaut, montré en échec avant la correction puis réussi après.
- [x] Changer un mot sur la source de 555 Mio : aucune relecture complète, temps avant et après.
- [x] Un fichier remplacé sous le même nom est toujours détecté.
- [x] `check.py full` réussi.

## Résultats

- `scripts/check.py full` sur `9499a3d`, dossier propre : 155 tests, 1 ignoré (transcription réelle, média absent), 112 s.
- `tests/test_reliability.py` : 13 tests. Sur le code d'avant (`fa500b0`), 8 des 11 premiers échouaient, au moins un par défaut. Les 3 autres sont des garde-fous.
- Changer un mot, source de 555 Mio, un processus par essai. Avant : 2,26, 2,01 et 2,00 s, une lecture complète à chaque fois. Après, sur `9499a3d` : 6,08 s avec une lecture, puis 0,10 et 0,30 s sans lecture.
- Vraies tâches de rendu sur une source synthétique de 3 s : une tâche normale terminée, une tâche orpheline signalée « interrupted », puis reprise et terminée.
- Relecture par un agent sans contexte sur `eeaebcf` : rien de grave, deux défauts corrigés dans `9499a3d`. Une tâche interrompue avant son lancement restait en attente. Une source réécrite sur place avec son ancienne date n'était pas détectée sous Windows, cas reproduit par l'agent.
- `tests/test_project_group_edits.py` surveille désormais la fonction d'empreinte avec cache, avec la même exigence d'un seul appel.
- Commits : `eeaebcf`, `9499a3d`.

**Limites**

- Les corrections de `9499a3d` n'ont pas été relues par un autre agent.
- La première modification d'une source nouvelle ou changée la lit encore une fois en entier.
- L'identité des clips change : `--skip-existing` rendra une fois de plus les clips déjà exportés.
- Un serveur MCP ouvert avant la mise à jour doit être redémarré.
- Le paquet est testé en construisant ses fichiers et en lançant `shorty --help` hors du dépôt, pas par une installation complète avec `pip`.
