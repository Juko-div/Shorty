# Feuille de route de Shorty

[Tableau de bord](README.md) · [Vision Studio](STUDIO.md) · [Preuves des phases terminées](ENGINE_MIGRATION.md)

## Prochain chantier proposé · J1 — Raccourcir un titre

**Démonstration attendue** — Sur une vidéo de cinq secondes, raccourcir un titre de trois à deux secondes depuis Python, la CLI ou MCP. Afficher les éléments actifs juste avant et juste après la nouvelle fin. Annuler et retrouver le montage initial. L’agent et le futur éditeur doivent partager la même opération.

**Pourquoi maintenant** — La modification du texte existe. La durée oblige à traiter les bornes, les conflits, l’invalidation de l’aperçu et la synchronisation. Ces mêmes décisions serviront à placer un son, un B-roll et une animation.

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

### Critères de sortie de J1

- [ ] Le titre est visible à l’image 47 et absent à l’image 48 à 24 i/s. L’image 72 est hors du titre dans les deux versions.
- [ ] Pour ce titre statique, la différence logique porte uniquement sur [2, 3[. Le rendu final peut encore imposer un encodage complet.
- [ ] La voix, les observations et les autres pistes restent inchangées. Comparer les échantillons décodés et leurs horodatages.
- [ ] La simulation ne modifie aucun fichier projet. Un geste validé crée une révision. Un conflit ou une annulation n’en crée aucune.
- [ ] Après restauration, les empreintes du témoin sont retrouvées dans le même environnement.
- [ ] Les trois entrées produisent la même modification. Le cas simple reste sous 4 Kio de réponse d’inspection.
- [ ] Mesures avant/après, tests complets, limites et procédure de retour inscrits au journal. Commits locaux séparant les étapes testables.

**Points de départ** — [Timeline](../tools/engine/timeline.py), [Project](../tools/engine/project.py), [SDK](../tools/shorty_sdk.py), [CLI](../tools/shorty3.py), [MCP](../tools/shorty3_mcp.py), [tests de révision](../tests/test_engine_project.py) et [preuve pilote](../scripts/engine_proof.py).

### Réversibilité · conditions supplémentaires de sortie

**Portée** — J1 prouve la réversibilité des commandes de texte et de durée prises en charge sur un titre statique. Toute nouvelle commande devra passer les mêmes tests avant de rejoindre le parcours commun. Les commandes historiques qui remplacent un document entier restent des restaurations globales tant que leur effet local ne peut pas être établi.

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

## Séquence proposée après J1

| Jalon | Dépendance | Démonstration qui clôt le jalon |
|---|---|---|
| J0 · Premier parcours, réalisé | Sauvegarde et tests | Titre modifié et restauré, import simple, revue audio, cache QA et mémoire des calques mesurés |
| J1 · Édition temporelle, prochain | J0 | Raccourcir le titre et inspecter la frontière depuis trois entrées |
| J2 · Prototype de lecteur natif | J1 | Lire un proxy, déplacer le titre sans encodage, mesurer la latence et décider du maintien de GPUI |
| J3 · Pistes et propriétés | J1 | Ajouter une musique, deux SFX puis une enveloppe de gain. Vérifier la synchronisation après déplacement |
| J4 · Composition et effets | J3 | Insérer un B-roll en conservant la voix, animer une propriété de texte et tester la saturation locale |
| J5 · Calcul incrémental | Premières dépendances mesurées | Reprendre après interruption, conserver les fonds indépendants sous une musique continue et comparer la fusion des passes |
| J6 · Chat et galerie | Commandes stables, premier lecteur | Proposer une modification, l’accepter ou l’annuler, rouvrir depuis la galerie la révision exacte livrée |
| J7 · Campagnes avancées | Parité démontrée par style | Reproduire le duo vertical et les compositions existantes avant retrait d’un ancien chemin |

Ces jalons indiquent des dépendances techniques, sans calendrier imposé. J3 peut avancer si le prototype J2 est bloqué. Introduire les observations mutualisées et le plan résolu dès le premier besoin partagé. Ne figer un format v2 qu’après avoir testé l’aller-retour des anciens projets.

## Règle de suivi

Un jalon est réalisé quand sa démonstration fonctionne et que ses limites sont documentées. À sa clôture, reporter les preuves dans le journal, déplacer le statut, détailler le prochain cas ici et mettre à jour le tableau de bord. Les spécifications futures ne doivent jamais apparaître comme des commandes déjà disponibles.
