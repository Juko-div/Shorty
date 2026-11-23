# Shorty AI — contrat portable des agents

> [!IMPORTANT]
> 📖 **RUNBOOK OPÉRATIONNEL :**
> Consulte en priorité **[RUNBOOK.md](RUNBOOK.md)** pour le plan de vol pas-à-pas (5 étapes), les commandes exactes et l'index complet « Où trouver quoi ». En session interactive, l'agent IA assume directement le rôle sémantique de curation et mène la tâche jusqu'au rendu final dans `output/`.

Ce fichier est le point d'entrée canonique pour tout hôte et tout agent. Les fichiers
`GEMINI.md` et `agent.md` renvoient ici ; ils ne définissent pas de règles concurrentes.

## Responsabilités

- **Hôte / agent principal** : prépare les données, délègue réellement les tâches (ou assume le rôle sémantique en session interactive directe), vérifie les livrables et lance les commandes officielles `python shorty.py`.
- **[shortform-curator](docs/agents/shortform-curator.md)** : lit le transcript
  **complet** ; décide exclusivement des clips, de leurs bornes et des titres.
  Aucun score, détecteur, modèle de titre ou script heuristique ne prend la décision finale.
- **[shorty-editorial-director](docs/agents/shorty-editorial-director.md)** : compose
  les captions des clips déjà approuvés, sans changer la sélection ni les titres.
- **Python / FFmpeg** : transcription, validation, géométrie et rendu ; pas d'approbation sémantique.

L'hôte doit disposer d'un mécanisme de délégation ou assumer lui-même la lecture sémantique complète s'il est un agent IA interactif. Python ne peut pas lancer arbitrairement un sous-agent de l'hôte.
Si aucune intelligence sémantique n'est disponible (script batch aveugle), arrêter au dossier de curation plutôt que fabriquer un plan « approved » via une simple heuristique.

## Workflow obligatoire

1. Lire le brief et les contraintes de campagne (durées, badges, watermark,
   mentions, hashtags, format, censure) avant tout rendu.
2. `analyze` ou `auto` prépare `campaigns/curation/<stem>/` avec `request.json`,
   `transcript.json` et `instructions.md`. **Aucun rendu automatique.**
3. Déléguer au curateur le transcript complet et le brief. Exiger une idée locale
   identifiable et un payoff satisfaisant. Une résolution **partielle locale**
   convient ; inutile de résoudre tout le sujet. Ne pas couper une réponse requise.
4. Respecter strictement les durées de campagne. Rendre moins de clips que demandé
   est préférable à remplir un quota avec des passages incohérents ou tronqués.
5. Pour `editorial` (alias `editorial_hybrid`), fournir un plan de captions par clip, produit selon la
   [charte machine](styles/editorial.json). Le prompt de planification et le
   renderer utilisent cette même source ; ne pas recopier une ancienne charte. Pour `kinetic` (alias `kinetic_stack`), la charte dédiée est [styles/kinetic.json](styles/kinetic.json), et pour `motion` (alias `motion_broll`), la charte dédiée est [styles/motion.json](styles/motion.json).
6. Valider : `python shorty.py curate-check PLAN.json --video VIDEO`.
7. Rendre : `python shorty.py batch VIDEO --clips PLAN.json`. Bornes, titres et
   plans fournis sont conservés : **pas de replanning ni de snap** en batch approuvé.
8. Écouter les débuts/fins et inspecter les exports avant publication ; tests et
   statut JSON ne garantissent ni qualité visuelle ni conformité sponsor.

Le contrat JSON, les chemins et la migration sont décrits dans
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). `status=approved` est une attestation,
pas une preuve cryptographique de délégation. `--skip-existing` est sécurisé par un
manifeste cryptographique (`shorty.manifest/v1`) vérifiant source, plan, style et
options avant tout bypass. Les anciennes listes ne sont autorisées qu'en
migration avec `--preview-legacy`, vers `experiments/previews/`.

## Règles de travail

- Utiliser la CLI officielle pour traiter les vidéos, pas de script jetable par source.
- Respecter [formats_spec.json](formats_spec.json) : bandes noires de la carte
  vierges, aucun split en card ; préserver une source déjà verticale.
- Vérifier les sous-titres incrustés et éviter titres/captions masquant les visages.
- Réserver `output/` à la production et `experiments/previews/` aux essais.
- Consulter [TROUBLESHOOTING.md](TROUBLESHOOTING.md) pour le diagnostic et
  [ROADMAP.md](ROADMAP.md) pour les priorités ; suivre le périmètre demandé.
- Ne pas déplacer/supprimer sources, exports, scripts historiques ou travail non
  suivi sans accord. Voir [l'inventaire](docs/CLEANUP_INVENTORY.md).
- Vérifier les assets locaux : plusieurs polices et bruitages ne sont pas suivis.
  Un clone seul ne garantit pas le même rendu.

Les principes Kallaway peuvent aider la relecture (hook spécifique, alignement,
une idée), mais ne remplacent pas les contraintes de campagne, le payoff local,
la réaction nécessaire ou l'intégrité acoustique.
