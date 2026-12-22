# Shorty · Tableau de bord du projet

**Où on en est** : la [feuille de route](ROADMAP.md) fait foi. **Comment on travaille** : [AGENTS.md](../AGENTS.md#travailler-sur-le-moteur).

## Retrouver la bonne information

| Je veux… | Ouvrir |
|---|---|
| Savoir quoi faire ensuite et comment vérifier que c’est fini | [Feuille de route](ROADMAP.md) · [Idées mises de côté](PLUS_TARD.md) |
| Comprendre l’expérience Chat, Éditeur et Galerie | [Vision Studio et décisions techniques](STUDIO.md) |
| Comprendre le diagnostic et l’architecture visée | [Audit et proposition](PROPOSITION_REARCHITECTURE.md) · [Première étude](ARCHITECTURE_CIBLE_SHORTY.md) |
| Voir les essais et mesures jusqu’au 22 décembre 2026 | [Journal de migration](ENGINE_MIGRATION.md), clos |
| Utiliser le moteur multipiste, la CLI ou MCP | [Contrat Shorty 3](SHORTY3_ENGINE.md) · [Guide agents](shorty3/AGENTS.md) · [Direction éditoriale](shorty3/DIRECTION.md) |
| Produire et reprendre une campagne | [Runbook](../RUNBOOK.md) · [Contrats de campagne](ARCHITECTURE.md) |
| Installer ou dépanner | [README](../README.md) · [Dépannage](../TROUBLESHOOTING.md) |
| Comprendre les choix de départ | [Audit initial](AUDIT_INGENIERIE_SHORTY.md) · [Film pilote](../demos/dernier_pourcent/README.md) |

## Contrôler le dépôt

~~~powershell
./.venv/Scripts/python.exe -B scripts/check.py quick
./.venv/Scripts/python.exe -B scripts/check.py full
~~~

`quick` vérifie les règles et les tests rapides. Il se lance seul à chaque `git commit`, une fois activé dans la copie du dépôt. `full` ajoute les tests de rendu et sert à clore un chantier. Le tag local `shorty-pre-engine` préserve le code d’avant la migration.

Pour savoir si une opération est disponible, vérifier le code et ses tests. Une commande CLI n’implique pas automatiquement un outil MCP.
