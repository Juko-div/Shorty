# Chantier 11 · B-roll

Validée par l'utilisateur le : à remplir avant de commencer.

Demandé par l'utilisateur le 1er janvier 2027, puis remis à plus tard. Cette fiche est une ébauche à discuter avec lui.

## But

Montrer dans un clip une image ou une vidéo qui vient d'un autre fichier.

## Périmètre

- **Étape 1, la voix continue** : de tel mot à tel mot, le clip montre un fichier, à partir de la seconde choisie. Les sous-titres restent par-dessus. Le moteur sait déjà l'afficher (`frame.shots`, plan `broll`), mais seulement depuis un plan de montage écrit avant le rendu, et toujours depuis le début du fichier.
- **Étape 2, l'extrait joue avec son propre son** : le clip se met en pause, l'extrait passe, puis le clip reprend.
- L'agent monteur décide quand s'en servir, comme pour `--copy`.
- Le fichier est fourni par l'utilisateur ou par la campagne.

## On ne touche pas

- Les clips sans B-roll : même image et même son.
- Motion graphics, transitions et recherche automatique de B-roll.

## Preuve attendue

- [ ] Un B-roll ajouté en une commande sur un clip déjà monté, regardé par l'utilisateur.
- [ ] Un extrait inséré avec son propre son, regardé et écouté par l'utilisateur.
- [ ] `scripts/check.py full` réussit, et une relecture par un agent sans contexte.

## Résultats

À remplir.
