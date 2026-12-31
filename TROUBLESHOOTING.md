# Dépannage Shorty

Lancer les commandes dans le dépôt avec Python de la venv. Sous PowerShell, remplacer python par ./.venv/Scripts/python.exe dans les exemples. Le [runbook](RUNBOOK.md) contient l’ordre des opérations.

## Téléchargement YouTube

Utiliser le téléchargeur du projet depuis la venv.

~~~powershell
.\.venv\Scripts\python.exe shorty.py download "https://www.youtube.com/watch?v=ID" --quality 720 --json
~~~

Sur succès, continuer avec le fichier `video_path` dans `input/`. Les pistes `.json3` sont des sous-titres et les fichiers `.part` sont incomplets.

- Si le réseau de la session empêche la connexion, relancer la même commande avec l’autorisation réseau prévue par l’environnement.
- Si l’erreur indique un problème de dépendance, vérifier yt-dlp avec `python -m yt_dlp --version` dans la venv, Node avec `node --version` et FFmpeg avec `shorty.py info`. Si yt-dlp est obsolète, mettre à jour le paquet de la venv avec `python -m pip install -U yt-dlp` puis réessayer.
- Si YouTube demande une connexion, bloque l’accès ou si le lien est indisponible, remonter le message exact. Si l’accès ne peut être rétabli, demander une autre URL accessible ou un fichier local.

## Rendu et curation

| Symptôme | Où regarder |
|---|---|
| FFmpeg échoue avec l’encodeur matériel | Lancer **python shorty.py info**. Reprendre le rendu avec **--encoder cpu** si WSL ne voit pas l’accélération matérielle. |
| Le plan est refusé | Lire les diagnostics de **curate-check --json**. Vérifier le chemin de la source et l’empreinte du transcript. Une correction éditoriale passe par le curateur. |
| Le rendu avancé signale un plan de captions manquant | Exécuter **prepare-captions** avec la charte voulue, puis référencer le fichier livré dans **editorial_plan**. Vérifier le résultat avec **curate-check --require-editorial**. |
| Les sous-titres simples sont absents | Lancer **python shorty.py detect-subs VIDEO**. Le rendu peut désactiver l’incrustation si la source contient déjà des sous-titres. Utiliser **--force-subs** après avoir vérifié l’image. |
| Le mauvais visage apparaît | Regarder la planche de `shorty.py clip board CLIP`, puis corriger le plan : `clip edit CLIP --reframe '#7 x=0.66'`. Vérifier avec `shorty.py info` que `speaking_lr_asd.onnx` est présent : sans lui, Shorty ne sait pas qui parle |
| Un mot semble coupé | Comparer le son source et l’export aux bornes indiquées dans le manifeste. Vérifier le dernier mot à l’oreille et les champs **audio_boundaries** lorsqu’ils sont présents. |
| Un export est réencodé malgré **--skip-existing** | Lire le motif donné par la CLI. Le manifeste peut changer avec le fichier source, les bornes, le plan, les options ou les assets référencés. |

Pour localiser une régression, rejouer le passage concerné avec **batch --clip-index** puis **qa --contact-sheets**. Lancer **python -m unittest discover -s tests -v** pour vérifier le moteur.
