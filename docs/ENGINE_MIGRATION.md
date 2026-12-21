# Journal de migration du moteur

## 0 · Référence

Tag local `shorty-pre-engine`, branche `refactor/shorty-engine`. Pour consulter une copie indépendante, utiliser `git worktree add --detach ../shorty-reference shorty-pre-engine`. Les médias privés, les poids MODNet, la musique de travail et l’environnement restent locaux. Les effets Essentials fournis sans licence sont réservés au dépôt local. Ne pas redistribuer la sauvegarde telle quelle.

Depuis la racine, exécuter `./.venv/Scripts/python.exe -B scripts/engine_bench.py output/shorty3_validation/pilote/projet.json`. Le pilote local est requis. Chaque essai écrit dans un répertoire unique ignoré sous output/engine-bench. Fenêtre 31 à 36 secondes, titre témoin ajouté sur 2 secondes, CPU, 1080 × 1920 à 24 i/s. Chronométrage mural hors vérification. Les empreintes incluent les PTS et les données décodées via PyAV. Comparer sur le même environnement. Les durées sont descriptives, la charge du PC varie.

Suite historique 52 tests en 99,42 s dont un ignoré. Deux tests de caractérisation supplémentaires passent. Deux séries de trois rendus identiques. Médianes 5,069 puis 4,454 s, première revue audio 1,527 puis 1,975 s. Revue vidéo initiale 2,274 puis 6,019 s. La première série a pu partager les ressources avec les tests. 120 images et 240 640 échantillons décodés par canal, remplissage AAC compris.

- Vidéo `f98a04746f0c026229351e4cdde6c7c273c6ae5f8fda7641a5a8dca0eb668527`
- Audio `d696f64b2d4bc72852373b94d1e82c18fe3a34cf409f8c7044085623d05ae5ef`

## 1 · Projection temporelle

Extraction de window et words dans tools.engine.timeline, avec façade historique. Filtrer les éléments avant copie JSON évite la copie des mots hors fenêtre. Temps rationnel Span pour les nouvelles opérations, secondes v1 préservées. 12 tests ciblés réussis. Pilote identique aux deux empreintes de référence, médiane rendu 4,601 s, 1 000 projections en 0,196 s contre 0,253 et 0,416 s précédemment. Variabilité trop élevée pour conclure sur le rendu.
