# Moteur de projet local

Le contrat expérimental est `shorty.project/v1`. Les commandes `shorty.py project` retournent du JSON `shorty.api/v1`. Les anciens parcours restent disponibles. Les chemins de média sont résolus relativement au fichier projet. Les intervalles sont en secondes et leur fin est exclue.

```json
{
  "schema": "shorty.project/v1",
  "revision": 0,
  "brief": {},
  "output": {"width": 1080, "height": 1920, "fps": 30, "encoder": "cpu"},
  "media": [{"id": "source", "path": "source.mp4"}],
  "tracks": [
    {"items": [
      {"type": "video", "media": "source", "source_start": 12, "start": 0, "duration": 2, "audio": true},
      {"type": "video", "media": "source", "source_start": 2, "start": 2, "duration": 5, "audio": true}
    ]},
    {"items": [{"type": "text", "text": "Bonjour", "x": 80, "y": 300, "font_size": 60, "color": "white", "start": 0, "duration": 2}]}
  ]
}
```

Les types sont `video`, `audio`, `image`, `shape` et `text`. Les champs `fade_in` et `fade_out` définissent en secondes les fondus image et audio ; le chevauchement se règle avec `start`. Les calques image et texte acceptent `move: {x, y, duration}` pour une interpolation linéaire vers une position finale. Les aperçus conservent la phase des fondus et mouvements. Les éléments audio indépendants utilisent `media`, `source_start`, `start`, `duration` et `volume`. Les formes acceptent `x`, `y`, `width`, `height` et `color`; les images acceptent `x`, `y`, `width` et `height` (dimensions natives par défaut). Les pistes et éléments sont superposés dans l’ordre fourni. Une vidéo inclut son audio seulement avec `audio: true`; utiliser une piste audio indépendante pour décaler son entrée. Les dimensions sont des entiers pairs. `encoder` accepte `cpu`, `qsv` ou `auto` : un échec matériel entraîne un nouvel essai logiciel.

```powershell
& ./.venv/Scripts/python.exe shorty.py project create projet.json
& ./.venv/Scripts/python.exe shorty.py project validate projet.json
& ./.venv/Scripts/python.exe shorty.py project preview projet.json --output apercu.mp4 --start 12 --duration 4
& ./.venv/Scripts/python.exe shorty.py project render projet.json --output film.mp4
& ./.venv/Scripts/python.exe shorty.py project apply projet.json modification.json --revision 0 --summary "Correction"
& ./.venv/Scripts/python.exe shorty.py project history projet.json
& ./.venv/Scripts/python.exe shorty.py project restore projet.json 0 --revision 1
```

`words` replace les mots fournis dans chaque élément vidéo selon sa plage source et sa position de sortie. `apply` vérifie la révision et écrit un instantané; `restore` crée une nouvelle révision à partir d'un instantané. Le verrou protège les modifications concurrentes. Les exports existants ne sont pas écrasés.

`project review projet.json --start 12 --duration 4 --mode preview|audio|frame|words` produit une revue ciblée ; choisir une seule valeur pour `--mode`.

`project start projet.json --output film.mp4` démarre une tâche détachée et retourne le chemin JSON de la tâche. `project status CHEMIN`, `cancel CHEMIN` et `resume CHEMIN` permettent de la suivre. Une demande identique retrouve la tâche existante. La reprise après annulation relance l'encodage; elle ne conserve pas les calculs de scènes. Après arrêt brutal, un fichier `.partial` empêche la reprise : vérifier que son processus FFmpeg est arrêté avant de le retirer. Les tâches ne sont pas un système de files garantissant l'exécution après redémarrage.

MCP local : exécuter `python -B -m tools.shorty3_mcp` avec le répertoire du dépôt actif comme cwd. Les réponses et journaux de protocole restent sur stdout en JSON-RPC, les outils suivent les mêmes commandes. Les modèles de transcription doivent être présents localement. `SHORTY_ALLOW_CLOUD=1` active explicitement les services distants historiques et peut entraîner des frais; ne pas le définir pour une exécution sans dépense.

Limites : les fondus et mouvements sont linéaires ; aucun masque ou courbe personnalisée. Pas de mise en cache des scènes du rendu final. Les titres sont rasterisés localement. La synchronisation des flux à timestamps initiaux différents et la consommation sur de longs montages multipistes demandent une validation supplémentaire. Les décisions éditoriales, la voix de synthèse et la vérification humaine restent externes au moteur.