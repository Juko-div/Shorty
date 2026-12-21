# Feuille de route de Shorty · La CLI d’abord

[Tableau de bord](README.md) · [Mesures existantes](ENGINE_MIGRATION.md) · [Architecture cible](ARCHITECTURE_CIBLE_SHORTY.md)

**Priorité décidée** — Améliorer les clips produits avec les commandes actuelles, fiabiliser la production et enrichir les possibilités de montage dans la CLI. Le desktop natif, le lecteur GPUI, le chat intégré et la nouvelle galerie sont reportés hors du programme actif. Préserver les outils existants, y compris Shorty 3, MCP et les outils web locaux.

## J1 · Finir un lot interrompu sans refaire le travail valide

**Cas concret** — Je demande trois clips. Deux sont terminés, le troisième échoue. Je relance la même commande et je veux retrouver les deux premiers intacts, obtenir le troisième et savoir précisément ce qui a été refait. Si je change ensuite le titre du deuxième, lui seul doit repartir au rendu.

Une partie de la reprise existe déjà. Les tests [campagne](../tests/test_campaign_run.py) et [récupération](../tests/test_campaign_recovery.py) remplacent la fonction qui traite chaque source par une simulation. Ils vérifient le pilotage du lot. Ils ne prouvent pas à eux seuls le comportement de la chaîne complète. Le [rendu](../tools/cli.py#L606) peut en outre continuer après un échec d’écriture du manifeste. Vérifier ce cas avant de changer l’orchestration.

1. **Établir le témoin.** Exécuter la CLI sur un petit lot isolé, avec des décisions éditoriales figées pour comparer exactement les mêmes passages. Tracer les appels réels de transcription, préparation, encodage et QA. Distinguer le test avec transcript fourni du test avec transcription locale réelle. Utiliser des copies hors des productions originales.
2. **Provoquer les incidents.** Interrompre après deux sorties, simuler un échec d’écriture du manifeste puis altérer un MP4 sur une copie. Tester chaque situation séparément. Vérifier le comportement présent avant toute correction.
3. **Corriger et expliquer la reprise.** Pour chaque clip, indiquer dans le résultat CLI ce qui est réutilisé, recalculé ou bloqué et pourquoi. Préserver les champs JSON des clients actuels. Ne jamais promouvoir une sortie incohérente.
4. **Vérifier le bénéfice.** Rejouer les mêmes scénarios et comparer les fichiers, le nombre d’encodages, le temps, la mémoire et les légendes. Ajouter les résultats au journal.

### Critères de sortie

- [ ] Après reprise, les deux fichiers intacts sont inchangés et aucun encodeur n’est relancé pour eux. Seul le travail restant est exécuté.
- [ ] Une reprise identique n’encode rien. Une correction de titre local touche un clip. Une correction de légende de publication seule n’encode rien.
- [ ] Un export altéré est détecté. Un manifeste manquant ou incohérent est réparé avec preuve ou provoque un diagnostic explicite. Le compteur, les chemins livrés et les légendes correspondent aux fichiers validés.
- [ ] Vérifier les mots aux bornes, le sujet visible, la lisibilité du titre et des sous-titres, les niveaux et la synchro sur les trois résultats. Distinguer les vérifications automatiques de la revue éditoriale.
- [ ] Chaque changement du moteur est comparé au témoin. Conserver la voie historique pour les usages sans parité démontrée.

## Ce qu’on améliore ensuite dans la CLI

| Ordre proposé | Résultat attendu | Preuve demandée |
|---|---|---|
| J2 · Qualité des clips | Améliorer les entrées, les chutes, le cadrage solo/duo, les incrustations et les sous-titres sur les défauts constatés | Comparer les mêmes sources avant/après et compter les clips nécessitant une correction |
| J3 · Musique et effets sonores | Choisir une musique par campagne ou par clip, régler ses niveaux et ses fondus, baisser la musique sous la voix et placer des SFX | Écoute comparative, temps de mixage, voix préservée et compatibilité avec les effets existants |
| J4 · Montage enrichi | Étendre les capacités existantes de B-roll et de typographie, puis ajouter des réglages couleur et des animations pilotables par commande | Exemple CLI reproductible par capacité, comparaison des images et du son, réversibilité des opérations |
| J5 · Rendu et ressources | Réduire les passes coûteuses et le travail répété identifiés dans les mesures | Comparer médiane, mémoire cumulée et qualité sur le même PC. Abandonner les optimisations sans bénéfice |

La refonte se fait dans chaque chantier, à l’endroit où la fonctionnalité en a besoin. Mesurer dès J1. L’ordre après J1 dépend des défauts et gains observés. La construction d’une interface native fera l’objet d’une décision ultérieure distincte.

## À préserver pendant chaque livraison

Tenir un inventaire des commandes, options utilisées, entrées, résultats attendus, tests et lacunes. Une famille sans test reste à vérifier. Ne pas confondre la présence d’une commande avec sa validation.

- Acquisition locale et URL, découverte, transcription et modes hors ligne.
- Briefs, curation, validation et correction des plans, contraintes et quotas.
- Cadrage, montage podcast, titres, styles de sous-titres, audio, censure et effets.
- Rendus individuels et par lot, reprise, QA, légendes et fichiers de livraison.
- Micro-outils, Studio et galerie existants, projets Shorty 3, Story, révisions, revue, tâches et MCP.

## Règle de suivi

Un jalon est réalisé quand sa démonstration fonctionne et que ses limites sont documentées. À sa clôture, reporter les preuves dans le journal, déplacer le statut, détailler le prochain cas ici et mettre à jour le tableau de bord. Les spécifications futures ne doivent jamais apparaître comme des commandes déjà disponibles.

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
