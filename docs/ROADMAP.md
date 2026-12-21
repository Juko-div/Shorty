# Feuille de route de Shorty · La CLI d’abord

[Tableau de bord](README.md) · [Mesures existantes](ENGINE_MIGRATION.md) · [Architecture cible](ARCHITECTURE_CIBLE_SHORTY.md)

**Priorité décidée** — Améliorer les clips produits avec les commandes actuelles, fiabiliser la production et enrichir les possibilités de montage dans la CLI. Le desktop natif, le lecteur GPUI, le chat intégré et la nouvelle galerie sont reportés hors du programme actif. Préserver les outils existants, y compris Shorty 3, MCP et les outils web locaux.

## Priorité actuelle · Un montage commun à Shorty 3 et aux campagnes

La suite des essais de reprise est suspendue sur décision du propriétaire. Les mesures de `batch` restent acquises dans leur périmètre. La reprise complète de `campaign run` reste ouverte et ne conditionne plus le travail sur le modèle. Les étapes 0 à 6 restent les repères de l’architecture validée.

| Ordre de travail | Résultat concret attendu |
|---|---|
| Maintenant · Modèle objet et représentation intermédiaire (IR) | Construire une coupe avec son d’origine et titre, sauvegarder un document `shorty.project/v1`, le rouvrir, changer le texte et la durée, exporter une révision et pouvoir revenir en arrière. |
| Ensuite · Convergence | Importer fidèlement un clip de campagne simple avec ses décisions effectives. Partager les opérations entre Python, CLI et MCP. Conserver le moteur actuel pour tout style ou effet non représentable. Puis traiter le duo. |
| Observations communes | Relier mots, scènes et visages aux mêmes repères temporels. Identifier la source, la version de l’analyseur et ses réglages. Partager seulement les résultats compatibles. |
| Calcul incrémental | Déduire du montage les dépendances utiles. Pour chaque modification, expliquer ce qui reste valide et ce qui repart au calcul. Mesurer les coûts avant de conserver un intermédiaire. |
| Exécution | Comparer séparément fusion des opérations, décodages, mémoire et concurrence sur les mêmes décisions de montage. |
| Création | Enrichir progressivement le modèle avec musique, SFX, B-roll, animations, typographie et couleur. Préserver les ancrages temporels et la réversibilité. |

### Point de passage vers les campagnes

Le [premier import depuis une campagne](SHORTY3_ENGINE.md#reprendre-une-coupe-de-campagne-dans-un-projet) est écrit, avec revue statique uniquement. Il distingue coupe préparée et sélection initiale. Les écarts identifiés bloquent la création par défaut. Le brouillon est volontaire et ne vaut pas livraison.

**Sous-titres** — [Piste indépendante](SHORTY3_ENGINE.md#sous-titres-modifiables) implémentée sur projet local. Correction, minutage, style, masquage et restauration ciblée ont été relus sans exécution. Le parcours campagne conserve son habillage actuel. La reprise automatique de ses styles et corrections reste à traiter.

**Cadrage de projet** — [Suivi local, changement solo/duo et correction par plage](SHORTY3_ENGINE.md#cadrage-modifiable) écrits. Les essais restent en pause. La campagne conserve son propre rendu. Prochaine intégration proposée, partager les décisions de cadrage avec la campagne après vérification de la stabilité des vues, de l’absence de bande, de la lisibilité du texte et du son unique. Les masques et les formats avancés restent reportés.

### Suivi de chaque livraison

- **Architecture** — Indiquer quelle opération est désormais commune, quels adaptateurs l’utilisent et quelles conversions restent incomplètes.
- **Performance** — Rapporter temps, pic mémoire, stockage et nombre de calculs refaits quand mesurés. Marquer les inconnues.
- **Qualité produit** — Suivre le délai jusqu’au premier clip accepté et les minutes de retouche. Examiner sélection, accroche, contexte, coupes, rythme, cadrage, sous-titres et son dès chaque parcours concerné.
- **Préservation** — Nommer les usages couverts, le chemin de retour et les vérifications restant à faire. Distinguer code écrit, exécution observée et validation éditoriale.

Pilotage des travaux par le responsable technique, implémentation confiée à GPT-6.2 Sol en effort faible. Les limites et preuves sont consignées dans le [journal](ENGINE_MIGRATION.md).

## Plan de référence et état réel

La [section 7 de l’architecture validée](ARCHITECTURE_CIBLE_SHORTY.md#migration) fixe les étapes 0 à 6. Cette feuille suit leur avancement. Le [journal](ENGINE_MIGRATION.md) numérote les livraisons chronologiques, qui peuvent couvrir plusieurs étapes. Les anciennes propositions J1 à J5 ne remplacent pas le plan validé.

| Étape du plan | État et travail restant |
|---|---|
| 0 · Référence | Sauvegarde, premiers témoins et mesures disponibles. Vérifier encore la reproduction des tests indispensables sur poste propre sans médias privés. |
| 1 · Lecture | 75 fenêtres comparées sur trois projets. Terminer la séparation du lecteur et de la validation pure. |
| 2 · Premier parcours vertical | Modification ciblée démontrée sur le pilote, revue et restauration vérifiées. Le rendu v1 reste disponible. |
| 3 · Premier clip de campagne | Préparation extraite, deux témoins conformes. Révision duo disponible sur demande explicite. Écoute et validation des bornes encore nécessaires pour le cas manuel. |
| 4 · Réutilisation | Cache QA et correction de l’encodeur livrés. Échec du manifeste bloquant en campagne. Reprise de trois clips vérifiée sous `batch` sur deux témoins locaux. Vérifier la reprise et la livraison via `campaign run`, puis les observations partagées et les reçus. |
| 5 · Coût du rendu | Cache de calques borné et revue audio isolée. Tester séparément le cache visuel, le retard audio à l’échantillon, la fusion Editorial et la concurrence. |
| 6 · Extension | Porter progressivement les styles, variantes et Story. Retrait d’un chemin seulement après parité, restauration testée et vérification des utilisateurs du code. |

## Étape 3 · Protocole de comparaison et validation restante

Voir les [résultats](ENGINE_MIGRATION.md). Le plan approuvé et la variante manuelle du duo commencent à des instants différents. Conserver le plan approuvé tant que la nouvelle coupe n’a pas été validée.

1. Avant l’extraction, compléter les tests de lecture utiles au parcours et figer un témoin du chemin actuel. Utiliser le même média, le même plan approuvé et le même profil.
2. Extraire de [cmd_batch](../tools/cli.py#L306) le calcul des options effectives et la préparation d’un clip. Produire un plan résolu indépendant des arguments CLI. Garder les contraintes du brief, les bornes appliquées, le cadrage, les titres, les sous-titres, le son et les entrées du manifeste.
3. Comparer en parallèle les décisions anciennes et nouvelles sans doubler systématiquement les encodages. Sur les témoins, comparer aussi les sorties, le temps et la mémoire. Garder [le chemin historique](../tools/cutter.py#L82) pour les capacités non couvertes.
4. Commencer par un clip simple habillé. Passer ensuite au duo vertical du [cas audité](AUDIT_INGENIERIE_SHORTY.md), avec deux cadrages, un texte corrigé et un son décalé. Vérifier que la révision livrée est la bonne.

**Critère de passage** — La même commande de production garde son comportement et ses garanties. Un import de bornes seul ne valide pas cette étape. Chaque différence doit être expliquée avant de basculer le cas concerné.

## Étape 4 · Scénario de reprise suspendu

Le lot de trois clips ci-dessous est un test complémentaire de la stratégie de réutilisation. Il peut servir de témoin dès l’étape 3.

**Cas concret** — Je demande trois clips. Deux sont terminés, le troisième échoue. Je relance la même commande et je veux retrouver les deux premiers intacts, obtenir le troisième et savoir précisément ce qui a été refait. Si je change ensuite le titre du deuxième, lui seul doit repartir au rendu.

Les tests de [campagne](../tests/test_campaign_run.py) et de [récupération](../tests/test_campaign_recovery.py) simulent le traitement de chaque source. Le [test du manifeste](../tests/test_campaign_render.py) vérifie le refus de livraison en cas d’écriture impossible. Le [banc local](ENGINE_MIGRATION.md#étape-4-du-plan-validé--reprise-sous-batch) couvre six phases sous `batch` sur deux sources, avec trois clips de trois secondes par source. Il reste à relancer le lot complet via `campaign run` sur un plan approuvé après une panne d’écriture du manifeste, puis à vérifier la légende corrigée jusqu’à la livraison.

1. **Établir le témoin.** Exécuter la CLI sur un petit lot isolé, avec des décisions éditoriales figées pour comparer exactement les mêmes passages. Tracer les appels réels de transcription, préparation, encodage et QA. Distinguer le test avec transcript fourni du test avec transcription locale réelle. Utiliser des copies hors des productions originales.
2. **Provoquer les incidents.** Interrompre après deux sorties, simuler un échec d’écriture du manifeste puis altérer un MP4 sur une copie. Tester chaque situation séparément. Vérifier le comportement présent avant toute correction.
3. **Corriger et expliquer la reprise.** Pour chaque clip, indiquer dans le résultat CLI ce qui est réutilisé, recalculé ou bloqué et pourquoi. Préserver les champs JSON des clients actuels. Ne jamais promouvoir une sortie incohérente.
4. **Vérifier le bénéfice.** Rejouer les mêmes scénarios et comparer les fichiers, le nombre d’encodages, le temps, la mémoire et les légendes. Ajouter les résultats au journal.

### Critères de ce scénario

- [ ] Après reprise, les deux fichiers intacts sont inchangés et aucun encodeur n’est relancé pour eux. Seul le travail restant est exécuté.
- [ ] Une reprise identique n’encode rien. Une correction de titre local touche un clip. Une correction de légende de publication seule n’encode rien.
- [ ] Un export altéré est détecté. Un manifeste manquant ou incohérent est réparé avec preuve ou provoque un diagnostic explicite. Le compteur, les chemins livrés et les légendes correspondent aux fichiers validés.
- [ ] Vérifier les mots aux bornes, le sujet visible, la lisibilité du titre et des sous-titres, les niveaux et la synchro sur les trois résultats. Distinguer les vérifications automatiques de la revue éditoriale.
- [ ] Chaque changement du moteur est comparé au témoin. Conserver la voie historique pour les usages sans parité démontrée.

## Améliorations produit à rattacher aux étapes, sans ordre supplémentaire

- Qualité de la sélection, du cadrage et des sous-titres. Conserver les cas difficiles et comparer les corrections nécessaires avant et après.
- Musique, SFX, B-roll, typographie et couleur. Étendre les fonctions de la CLI à partir du plan commun, avec des tests de réversibilité par opération.
- Le [Studio natif](STUDIO.md) reste une perspective ultérieure. Aucune étape de la migration ne dépend de son développement.

## À préserver pendant chaque livraison

Tenir un inventaire des commandes, options utilisées, entrées, résultats attendus, tests et lacunes. Une famille sans test reste à vérifier. Ne pas confondre la présence d’une commande avec sa validation.

- Acquisition locale et URL, découverte, transcription et modes hors ligne.
- Briefs, curation, validation et correction des plans, contraintes et quotas.
- Cadrage, montage podcast, titres, styles de sous-titres, audio, censure et effets.
- Rendus individuels et par lot, reprise, QA, légendes et fichiers de livraison.
- Micro-outils, Studio et galerie existants, projets Shorty 3, Story, révisions, revue, tâches et MCP.

## Règle de suivi

Un jalon est réalisé quand sa démonstration fonctionne et que ses limites sont documentées. À sa clôture, reporter les preuves dans le journal, déplacer le statut, détailler le prochain cas ici et mettre à jour le tableau de bord. Les spécifications futures ne doivent jamais apparaître comme des commandes déjà disponibles.

## Annexe · Téléchargement des sources, reporté

Le scénario différé de l’étape 4 utilise des vidéos déjà présentes dans input/. Exécuter le scénario de reprise hors ligne avec le transcript fourni ou un modèle de transcription locale déjà en cache. L’acquisition distante pourra faire l’objet d’un essai dédié après ce témoin.

- Identifier les sources distantes par le couple fournisseur et identifiant stable. Vérifier que les URL équivalentes partagent la même entrée et que deux fournisseurs ou deux vidéos au même titre ne se heurtent pas.
- Étudier un cache de MediaAsset partagé entre campagnes. Réutiliser le média source, la transcription et les analyses compatibles avec les paramètres demandés. Limiter les extractions de métadonnées distantes en réutilisant celles déjà obtenues lorsqu’elles conviennent.
- Estimer le poids du téléchargement et vérifier l’espace disque nécessaire, y compris pour l’assemblage des flux. Vérifier la présence et l’intégrité des flux audio et vidéo attendus avant de promouvoir un fichier comme source prête.
- Rendre les erreurs d’acquisition explicites et prévoir une reprise supervisée des fichiers partiels lorsque le fournisseur et l’outil le permettent. Vérifier l’intégrité du résultat après reprise.
- Comparer 720p et 1080p selon les exigences de la campagne, en particulier lorsque le recadrage vertical agrandit une petite portion de l’image.
- Étudier une acquisition en deux temps. Utiliser les sous-titres du fournisseur s’ils conviennent, ou récupérer l’audio seul pour Whisper, puis télécharger les extraits retenus avec des marges autour des coupes. Prévoir le téléchargement intégral lorsqu’une analyse visuelle de la source est nécessaire ou que l’acquisition par extraits est techniquement impossible.

Comparer au téléchargement intégral sur les mêmes sources et passages. Relever les octets transférés, le temps jusqu’aux premiers exports validés, la qualité des recadrages, la synchronisation audio, vidéo et sous-titres, ainsi que les échecs et leurs conditions de reprise. Décider à partir de ces mesures quelles options intégrer.

## Annexe · Édition de durée, reportée et sans jalon actif

**Démonstration attendue** — Sur une vidéo de cinq secondes, raccourcir un titre de trois à deux secondes depuis Python, la CLI ou MCP. Afficher les éléments actifs juste avant et juste après la nouvelle fin. Annuler et retrouver le montage initial. L’agent et le futur éditeur doivent partager la même opération.

**Intérêt technique** — La modification du texte existe. La durée oblige à traiter les bornes, les conflits, l’invalidation de l’aperçu et la synchronisation. Ces mêmes décisions serviront à placer un son, un B-roll et une animation.

### Ordre de réalisation

1. **Fixer le témoin.** Utiliser une fixture portable de 5 s à 24 i/s avec titre [0, 3[, son continu et second élément hors cible. Ajouter une variante à 30 000/1 001 pour le calcul temporel seul. Mesurer taille des réponses, latence d’inspection et empreintes avant modification.
2. **Identifier.** Donner un identifiant durable aux nouveaux éléments et définir une migration explicite des anciens documents. Conserver la lecture v1 sans réécriture à l’ouverture. Une insertion ne doit jamais rediriger une commande vers le mauvais titre.
3. **Évaluer.** Ajouter une opération pure d’évaluation à un instant, avec éléments actifs ordonnés, temps local et position source. La fenêtre existante et cette évaluation doivent partager les conventions temporelles. Aucun chargement de modèle ni lancement FFmpeg pour lire ces valeurs.
4. **Modifier.** Introduire la commande de durée sur un titre statique à début fixe. Même contrôle de révision et même simulation que set-text. Refuser les valeurs non finies, négatives ou nulles. Pour ce premier cas, refuser de prolonger le projet ou de raccourcir une animation sans règle explicite.
5. **Exposer et vérifier.** Brancher le service partagé dans les trois entrées. Tester conflit, simulation, absence de changement, historique et restauration. Comparer aperçu et export à la frontière sur une copie du pilote.

Exemple de commande **future**, à ne pas envoyer au moteur actuel. La durée est exprimée en secondes rationnelles.

~~~json
{
  "project": "demo",
  "base_revision": 7,
  "ops": [{"op": "set_duration", "target": "t1", "duration": [2, 1]}]
}
~~~

### Critères de sortie de cette expérimentation

- [ ] Le titre est visible à l’image 47 et absent à l’image 48 à 24 i/s. L’image 72 est hors du titre dans les deux versions.
- [ ] Pour ce titre statique, la différence logique porte uniquement sur [2, 3[. Le rendu final peut encore imposer un encodage complet.
- [ ] La voix, les observations et les autres pistes restent inchangées. Comparer les échantillons décodés et leurs horodatages.
- [ ] La simulation ne modifie aucun fichier projet. Un geste validé crée une révision. Un conflit ou une annulation n’en crée aucune.
- [ ] Après restauration, les empreintes du témoin sont retrouvées dans le même environnement.
- [ ] Les trois entrées produisent la même modification. Le cas simple reste sous 4 Kio de réponse d’inspection.
- [ ] Mesures avant/après, tests complets, limites et procédure de retour inscrits au journal. Commits locaux séparant les étapes testables.

**Points de départ** — [Timeline](../tools/engine/timeline.py), [Project](../tools/engine/project.py), [SDK](../tools/shorty_sdk.py), [CLI](../tools/shorty3.py), [MCP](../tools/shorty3_mcp.py), [tests de révision](../tests/test_engine_project.py) et [preuve pilote](../scripts/engine_proof.py).

### Réversibilité · conditions supplémentaires de sortie

**Portée** — Cette expérimentation devra prouver la réversibilité des commandes de texte et de durée prises en charge sur un titre statique. Toute nouvelle commande devra passer les mêmes tests avant de rejoindre le parcours commun. Les commandes historiques qui remplacent un document entier restent des restaurations globales tant que leur effet local ne peut pas être établi.

**Contre-exemple vérifié sur le moteur v1** — Deux titres A et B sont modifiés successivement, A par un agent puis B manuellement. Restaurer la révision 0 depuis la révision 2 produit une révision 3 avec A et B initiaux. Restaurer ensuite la 2 récupère les deux modifications. Pour annuler uniquement le travail de l’agent, il faut obtenir A initial et B modifié. La restauration globale du [moteur](../tools/shorty3.py#L408) seule ne fournit pas cette opération.

- [ ] **Annuler et rétablir.** Modifier texte et durée dans une transaction, fermer et rouvrir, annuler en un geste, rétablir, puis vérifier les valeurs, les identifiants, l’ordre et les références. Les numéros de révision avancent. Une nouvelle édition après annulation ne doit pas réappliquer une ancienne suite de commandes par erreur.
- [ ] **Annulation ciblée.** Conserver la retouche indépendante sur B lors du retrait de A. Si une intervention ultérieure modifie la même durée ou dépend de la nouvelle fin, retourner les dépendances en conflit et ne rien écrire. Ne jamais restaurer silencieusement le projet entier.
- [ ] **Atomicité.** Identifier chaque transaction et sa révision de base. Une erreur en deuxième opération, une nouvelle tentative après perte de réponse ou une interruption pendant l’écriture ne doivent laisser ni demi-montage ni double application. Après redémarrage, retrouver une révision complète et son historique cohérent.
- [ ] **Compatibilité.** Vérifier une copie v1 avec audio continu, calques superposés, fondus, mots et métadonnées inconnues. Préserver intégralement les données hors cible. Si le titre fixe la fin du projet, contient une animation dépendante de sa durée ou appartient à une composition non comprise, refuser la modification ambiguë sans toucher au fichier.
- [ ] **Ressources.** Tester source déplacée, média remplacé sous le même nom et cache vide. Conserver l’historique consultable, signaler les dépendances manquantes ou différentes et bloquer le rendu fidèle jusqu’à résolution. Ne pas exiger de régénérer un contenu IA pour annuler une édition.

### Contrat à étendre à chaque fonctionnalité

Pour chaque commande, préciser les propriétés modifiées, références et ancrages, la plage réellement affectée, les conflits possibles et les ressources requises pour rejouer. Commencer avec les instantanés existants et un diff ciblé avant/après pour les opérations connues. Mesurer le coût de stockage avant de généraliser le journal.

| À prouver au jalon concerné | Cas de régression obligatoire |
|---|---|
| Musique, SFX et voix | Déplacer un mot avec un SFX attaché et une musique indépendante. Annuler rétablit l’ancrage et le mix sans déplacer la musique |
| B-roll, calques et transitions | Supprimer puis rétablir une occurrence avec son ordre, ses marges et ses voisins sans dupliquer la source |
| Titres animés et sous-titres | Après raccourcissement puis annulation, retrouver les images clés, la phase, les mots et les corrections manuelles |
| Color grading et effets | Désactiver puis rétablir un effet au même emplacement avec ses paramètres et sa LUT identifiée |
| Agents, galerie et campagnes | Annuler une proposition groupée sans perdre les retouches indépendantes. Conserver les exports et leur lien avec la révision réellement rendue |

Distinguer l’état du projet, la fidélité du rendu et les effets externes. La restauration du document ne récupère pas un original supprimé, ne rembourse pas un appel payant et n’annule pas une publication. La comparaison exacte des empreintes décodées s’applique aux témoins déterministes dans un environnement identique. Conserver les ressources et versions nécessaires pour les autres cas.
