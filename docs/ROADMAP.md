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
