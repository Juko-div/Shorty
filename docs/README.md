# Shorty · Tableau de bord du projet

**Priorité** — Améliorer la CLI de production et préserver les capacités existantes. Le Studio natif est reporté.

**Où on en est** — Le [cadrage solo et duo](SHORTY3_ENGINE.md#cadrage-modifiable) est écrit côté projet, sans vérification audiovisuelle. La [piste de sous-titres modifiable](SHORTY3_ENGINE.md#sous-titres-modifiables) est écrite dans le SDK et la CLI. Son rendu reste à vérifier. [Priorité au modèle objet et au montage versionné](ROADMAP.md). [Coupe avec audio et titre modifiable](SHORTY3_ENGINE.md#coupe-et-titre-depuis-la-cli-et-python) implémentée en Python et CLI, sans exécution de validation. L’[import d’une coupe de campagne](SHORTY3_ENGINE.md#reprendre-une-coupe-de-campagne-dans-un-projet) est écrit et reste à vérifier en exécution. Les [mesures de reprise sous batch](ENGINE_MIGRATION.md) portent sur deux vidéos locales. La vérification de bout en bout sous `campaign run` est suspendue. La coupe manuelle du duo reste à écouter avant livraison.

## Retrouver la bonne information

| Je veux… | Ouvrir |
|---|---|
| Savoir quoi faire ensuite et comment vérifier que c’est fini | [Feuille de route et prochain chantier](ROADMAP.md) |
| Comprendre l’expérience Chat, Éditeur et Galerie | [Vision Studio et décisions techniques](STUDIO.md) |
| Comprendre le modèle de montage, les dépendances et le calcul | [Architecture cible validée](ARCHITECTURE_CIBLE_SHORTY.md) |
| Voir ce qui fonctionne déjà, les mesures et les limites | [Journal de migration](ENGINE_MIGRATION.md) |
| Utiliser le moteur multipiste, la CLI ou MCP | [Contrat Shorty 3](SHORTY3_ENGINE.md) · [Guide agents](shorty3/AGENTS.md) · [Direction éditoriale](shorty3/DIRECTION.md) |
| Produire et reprendre une campagne | [Runbook](../RUNBOOK.md) · [Contrats de campagne](ARCHITECTURE.md) |
| Installer ou dépanner | [README](../README.md) · [Dépannage](../TROUBLESHOOTING.md) |
| Comprendre les choix de départ | [Audit initial](AUDIT_INGENIERIE_SHORTY.md) · [Film pilote](../demos/dernier_pourcent/README.md) |

## Reprendre le développement en cinq minutes

1. Lire la première section de la [feuille de route](ROADMAP.md). Pour un changement d’interface, lire aussi les décisions du [Studio](STUDIO.md).
2. Depuis le dépôt actif, vérifier la branche, le travail en cours et les opérations disponibles.

~~~powershell
git status -sb
git log -5 --oneline
& ./.venv/Scripts/python.exe -B shorty.py project capabilities
~~~

3. La branche de migration est `refactor/shorty-engine`. Le tag local `shorty-pre-engine` préserve le code de départ. Les médias privés et poids externes restent sur la machine. Consulter le journal pour ouvrir une copie séparée.
4. Pour les tests rapides du noyau, lancer `./.venv/Scripts/python.exe -B -m unittest discover -s tests -p "test_engine*.py"`. Pour la régression complète, retirer le filtre -p et son motif. Vérifier les tests ignorés.
5. En fin de jalon, mettre à jour le **statut ici**, le **prochain chantier dans ROADMAP**, les **preuves dans ENGINE_MIGRATION** et les contrats concernés. Enregistrer le choix, les alternatives écartées et la condition de réexamen si une décision change. Conserver les données de travail dans output et les commits locaux sans publication automatique.

L’architecture cible décrit la destination. Pour savoir si une opération est disponible aujourd’hui, vérifier le contrat de l’entrée utilisée, ses tests et le journal. Une commande CLI n’implique pas automatiquement un outil MCP.
