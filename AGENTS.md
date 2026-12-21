# Shorty AI

Pour une évolution du moteur ou du Studio, commencer par le [tableau de bord](docs/README.md) et le [prochain chantier](docs/ROADMAP.md). À la clôture d’un jalon, actualiser le statut, les preuves et les contrats concernés.

Lire le parcours par défaut et la section « Identifier la source et le brief » du [runbook](RUNBOOK.md). Pour une campagne, utiliser campaign run du lancement à la livraison. Consulter les sections détaillées selon le résultat retourné, et les journaux si un blocage le nécessite.

Une source peut être un fichier joint, une vidéo déposée dans le dépôt, un dossier, un lien média ou un brief Drive. Vérifier le contenu de `input/` et `experiments/inputs/` avec `shorty.py list --json` lorsqu’une source locale est plausible. Lire les briefs fournis avec le connecteur adapté et suivre les liens qui désignent réellement les sources. Reporter les règles vérifiées dans le profil de campagne local. Demander une précision seulement si les outils disponibles laissent une ambiguïté réelle ou un accès bloqué.

Pour la production, reprendre un plan approuvé compatible ou déléguer le choix des extraits et des titres à `shortform-curator`. Shorty gère la cascade de transcription, puis exécute le cadrage et le rendu localement. Le runbook précise quand préparer une composition de sous-titres, comment reprendre un lot et comment décider qu’il est prêt à remettre.
