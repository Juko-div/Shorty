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

- [ ] Un test par défaut, montré en échec avant la correction puis réussi après.
- [ ] Changer un mot sur la source de 555 Mio : aucune relecture complète, temps avant et après.
- [ ] Un fichier remplacé sous le même nom est toujours détecté.
- [ ] `check.py full` réussi.

## Résultats

En cours.
