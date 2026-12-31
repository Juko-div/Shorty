# Shorty · Tableau de bord du projet

**Où on en est** : la [feuille de route](ROADMAP.md) fait foi. **Comment on travaille** : [AGENTS.md](../AGENTS.md#travailler-sur-le-moteur).

## Retrouver la bonne information

| Je veux… | Ouvrir |
|---|---|
| Produire des clips | [Runbook](../RUNBOOK.md) |
| Cadrer autrement, habiller, publier | [Cadrer](CADRER.md) · [Habiller](../.agents/skills/shorty-habillage/SKILL.md) · [Publier](PUBLIER.md) |
| Changer ce que font les agents | [Curateur](../.claude/agents/shortform-curator.md) · [Monteur](../.claude/agents/shorty-monteur.md) · [Publication](agents/shorty-publisher.md) · [Sous-titres écrits à la main](agents/shorty-editorial-director.md) |
| Savoir quoi faire ensuite | [À régler](A_REGLER.md) · [Feuille de route](ROADMAP.md) · [Plus tard](PLUS_TARD.md) |
| Lire les formats de fichiers | [Architecture](ARCHITECTURE.md) |
| Installer ou dépanner | [README](../README.md) · [Dépannage](../TROUBLESHOOTING.md) |
| Relire les anciennes études | [archives/](archives/), à ne pas suivre |

## Contrôler le dépôt

~~~powershell
./.venv/Scripts/python.exe -B scripts/check.py quick
./.venv/Scripts/python.exe -B scripts/check.py full
~~~

`quick` vérifie les règles et les tests rapides. Il se lance seul à chaque `git commit`, une fois activé dans la copie du dépôt. `full` ajoute les tests de rendu et sert à clore un chantier. Le tag local `shorty-pre-engine` préserve le code d’avant la migration.

Pour savoir si une opération est disponible, vérifier le code et ses tests. Une commande CLI n’implique pas automatiquement un outil MCP.
