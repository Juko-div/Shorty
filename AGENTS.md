# Shorty AI

Pour faire évoluer le moteur, suivre la section [Travailler sur le moteur](#travailler-sur-le-moteur). Pour produire des clips, suivre [Produire une campagne](#produire-une-campagne).

## Travailler sur le moteur

La [feuille de route](docs/ROADMAP.md) dit où on en est et ce qui vient ensuite.

**Au début de chaque session**

1. Lire la feuille de route, puis [À régler](docs/A_REGLER.md) et la fiche du chantier « En cours » ou « À valider ».
2. Lancer `git status -sb` et `git log -5 --oneline`. Signaler à l'utilisateur tout écart avec la fiche.

**Pendant un chantier**

- Un seul chantier à la fois. Aucun code avant que l'utilisateur ait validé la fiche. Partir du [modèle](docs/chantiers/MODELE.md).
- Rester dans le périmètre de la fiche. Noter toute autre idée ou anomalie dans [Plus tard](docs/PLUS_TARD.md) et la signaler. Un défaut qui bloque le chantier se discute avec l'utilisateur.
- Faire de petits commits locaux, préfixés par le chantier, par exemple `[C1] fix: …`. Ne rien publier sans demande.
- Ne jamais contourner le contrôle (`--no-verify`), ni augmenter une limite de `scripts/architecture_debt.json`, ni retirer un test pour faire passer un commit. Demander à l'utilisateur. Une dette réduite s'enregistre avec `scripts/check.py debt`. Quand une fiche validée prévoit de retirer des tests, ajouter `--agreed FICHE`.
- Un test de `tests/test_render_references.py` qui échoue signale que l'image ou le son a changé. Corriger le code. Remplacer une référence seulement avec l'accord de l'utilisateur, après lui avoir montré l'ancien et le nouveau clip.
- Après deux tentatives ratées sur le même problème, s'arrêter et expliquer ce qui bloque.

**Dire ce qui est vrai**

- « Fait » veut dire exécuté : donner la commande et son résultat. Écrire « non vérifié » pour le reste.
- Vérifier dans le code qu'une fonction, une option ou un fichier existe avant d'en parler. Les anciens documents peuvent être dépassés.
- Annoncer une mesure avec ses conditions : source, durée, nombre d'essais.

**Pour clore un chantier**

1. `./.venv/Scripts/python.exe -B scripts/check.py full` réussit, dossier de travail propre.
2. Une relecture par un agent sans contexte compare le code à la fiche.
3. L'utilisateur regarde et écoute les vidéos produites, si le chantier touche au rendu.
4. Cocher les preuves, remplir « Résultats », passer le chantier à « Terminé » et le suivant à « À valider », avec sa fiche. Il passe « En cours » quand l'utilisateur l'a validée, avec la date.

Sur une nouvelle copie du dépôt, activer le contrôle avec `git config core.hooksPath .githooks`.

## Produire une campagne

Lire le parcours par défaut et la section « Identifier la source et le brief » du [runbook](RUNBOOK.md). Pour une campagne, utiliser campaign run du lancement à la livraison. Consulter les sections détaillées selon le résultat retourné, et les journaux si un blocage le nécessite.

Une source peut être un fichier joint, une vidéo déposée dans le dépôt, un dossier, un lien média ou un brief Drive. Vérifier le contenu de `input/` et `experiments/inputs/` avec `shorty.py list --json` lorsqu’une source locale est plausible. Lire les briefs fournis avec le connecteur adapté et suivre les liens qui désignent réellement les sources. Reporter les règles vérifiées dans le profil de campagne local. Demander une précision seulement si les outils disponibles laissent une ambiguïté réelle ou un accès bloqué.

Pour la production, reprendre un plan approuvé compatible ou déléguer le choix des extraits et des titres à `shortform-curator`. Shorty gère la cascade de transcription, puis exécute le cadrage et le rendu localement. Le runbook précise quand préparer une composition de sous-titres, comment reprendre un lot et comment décider qu’il est prêt à remettre.

Pour une demande de publication, transmettre la demande mot pour mot à `shorty-publisher`, selon l’étape 8 du runbook. Aucun post ne part sans l’accord de l’utilisateur sur le calendrier complet.
