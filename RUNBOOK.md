# Runbook Shorty

Produire les clips d'une campagne, du lien jusqu'aux fichiers. Toutes les commandes partent de la racine du dépôt : `./.venv/Scripts/python.exe shorty.py …`

| Pour… | Lire |
|---|---|
| Cadrer autrement, monter un stream | [Cadrer](docs/CADRER.md) |
| Sous-titres stylés, sons, couleur | [Habiller](.agents/skills/shorty-habillage/SKILL.md) |
| Programmer des posts, relever les liens | [Publier](docs/PUBLIER.md) |
| Un message d'erreur | [Dépannage](TROUBLESHOOTING.md) |

## Le parcours

1. **Le brief.** Lire les règles et les mettre dans le profil de la campagne.
2. **Le lot.** `campaign run PROFIL LOT --source SOURCE --count N`. Shorty télécharge, transcrit et prépare la demande au curateur.
3. **Le choix.** Au retour `curation_requested`, confier à l'agent `shortform-curator` le chemin de `prompt`, et rien d'autre. Il lit le texte, choisit et écrit le plan. Relancer la même commande, sans `--source` ni `--count`.
4. **Le rendu.** Shorty cadre, sous-titre, rend et contrôle.
5. **Le regard.** Au retour `completed`, confier les clips et `rules` à l'agent `shorty-monteur`. Il regarde les images, corrige ce qui doit l'être et signale un clip à écarter.
6. **La remise.** Donner les MP4 retenus et `POSTS.md`, dire ce qui n'a pas été vérifié. Personne n'écoute le son à la place de l'utilisateur.

Rien n'est publié sans demande. Ne lancer une commande isolée que si une étape bloque.

## Trouver la source et le brief

| Ce que donne l'utilisateur | Que faire |
|---|---|
| Un fichier, un dossier, « dans input » | `list --json` donne noms, dates et durées. Un dépôt récent et unique suffit pour continuer. |
| Un lien vidéo | Le donner à `--source`. Pour télécharger seul : `download URL --json`, puis utiliser `video_path`. |
| Un brief Drive, Docs ou Notion | Le lire avec le connecteur, liens et onglets compris. Un lien peut être caché sous un mot. |
| Un nom de campagne | `campaign list --json`, puis `campaign show ID`. |

Les vidéos d'exemple, liens de bio et pages de concours éclairent le brief, ce ne sont pas des sources. Demander une précision seulement si plusieurs sources restent possibles ou si un accès bloque. N'inventer ni chiffre ni règle.

## Écrire le profil

`campaigns/<id>/profile.json`, avec les vidéos dans `campaigns/<id>/input/`. Reprendre celui qui existe.

| Exigences du brief | Champs du profil |
|---|---|
| Identité et provenance | `id`, `name`, `sponsor`, `brief_url`, `source_url`, `source_urls` selon les informations disponibles |
| Durée et format | `genre`, `min_duration` et `max_duration` en secondes, `default_mode`, `sub_template`, `title_style` selon les règles et préférences |
| Légende | `mentions`, `hashtags`, `caption_lines`, `caption_format` |
| Overlay fourni | `watermark` avec son chemin local et ses paramètres. Conserve l’obligation dans `rules` si l’asset manque, et signale-la dans la livraison |
| Préférences de sélection | `editorial_preferences` pour l’angle, l’accroche, la progression, la fin et le repère de durée indicatif |
| Sélection, plateformes et conditions éditoriales | `rules` pour les règles utiles qui n’ont pas de champ dédié, notamment sujets autorisés, angle, exemples et musique demandée |

Écrire dans `rules` toute règle qui concerne la fabrication du clip : elle arrive au curateur et au monteur. Laisser de côté le paiement et les objectifs de vues.

`editorial_preferences` oriente le choix, avec une phrase par clé utile : `angle`, `hook`, `retention`, `ending`, `duration_hint`. `genre` donne un repère de rythme : `podcast`, `comedy`, `entertainment`, `trailer`, `tv_show`, `talk_show` ou `auto`.

### Sous-titres et titre

Sans demande : sous-titres `duo` sur une ombre douce, et **pas de titre**. `sub_template` change le style. `title_style` ajoute un titre :

- `hook` : une phrase courte affichée avec les sous-titres.
- `pov` : une phrase « POV: … » seule pendant 5 s, puis les sous-titres. Seulement quand l'utilisateur ou le brief le demande. `title_duration` change la durée.

Un ancien profil qui parle déjà de titre garde le sien.

### Montrer d'abord certaines personnes

Facultatif, pour un brief qui préfère certaines personnes : `"people_first": ["Mads", "Benny"]`. `campaign run` donne alors une planche numérotée des visages, dans `people.board`. La regarder, puis nommer, avec un numéro de face et un de profil si besoin :

~~~powershell
./.venv/Scripts/python.exe shorty.py people VIDEO --name 12=Mads --name 1=Benny --name 8=Benny
~~~

Une personne privilégiée passe avant une autre, même si l'autre parle. Si l'autre est seule à l'image, elle reste montrée. Un visage non reconnu qui parle peut garder le cadre. Hors campagne : `people VIDEO --first Mads,Benny`. Tout reste sur le PC. Le modèle est [SFace](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface), [licence Apache 2.0](models/face_recognition_sface.LICENSE.txt), à mettre dans `models/face_recognition_sface_2021dec.onnx` (SHA256 0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79).

## Lancer et reprendre un lot

~~~powershell
./.venv/Scripts/python.exe shorty.py campaign run hunter_vess hunter_vess_reels --source 'https://www.youtube.com/watch?v=ID' --count 10
./.venv/Scripts/python.exe shorty.py campaign run hunter_vess hunter_vess_reels
~~~

La seconde ligne reprend le lot : un clip prêt est gardé tant que son passage et ses réglages n'ont pas changé. `--refresh` les refait tous avec la version actuelle. Lancer en arrière-plan et attendre la fin, compter environ une minute et demie par clip. `campaign status LOT` donne l'étape en cours. Tout est dans `output/<lot>/`, le journal dans `.campaign.log`.

| Réponse | Que faire |
|---|---|
| `awaiting_decisions` | Lire `sources` : `curation_requested` demande un plan au curateur, `people_requested` des noms de visages. Une liste `diagnostics` dit quoi corriger dans le plan. |
| `completed` | Le nombre y est. Passer au regard. |
| `incomplete` | Il manque des clips : chercher d'autres passages, ou une autre source permise. |
| `failed` | Lire l'étape et le message dans `sources`, puis le journal. |

- Un clip en échec n'arrête pas les autres. Une durée refusée se règle dans le plan.
- Un lot garde la copie de son profil. Pour un nouveau brief, prendre un nouveau nom de lot.
- Pour ajouter une source, redonner les anciennes dans le même ordre, puis la nouvelle.
- La transcription part chez ElevenLabs et coûte des crédits. `SHORTY_LOCAL_STT=1` garde tout sur le PC. `--prompt` aide pour les noms rares.

Sans campagne : `analyze VIDEO --count 3 --json`, le curateur, puis `batch VIDEO --clips PLAN --out-dir output/NOM`. Un essai va dans `experiments/previews/`.

## Corriger un clip

Un clip fini se corrige sans refaire l'analyse, en 20 à 60 s. L'original reste intact, la nouvelle version va dans `corrections/` : c'est elle qu'on remet.

~~~powershell
./.venv/Scripts/python.exe shorty.py clip board CLIP1.mp4 CLIP2.mp4
./.venv/Scripts/python.exe shorty.py clip edit CLIP.mp4 --reframe '#7 x=0.66' --word w12=texte --end 890.2
~~~

L'agent `shorty-monteur` connaît ces commandes : lui donner les clips, la demande mot pour mot et les règles utiles. `clip show` liste les mots et les effets, `clip preview` montre le résultat avant de rendre, `clip edit --help` donne le reste. `--drop`, `--copy` et `--move` retirent, copient ou déplacent un passage au milieu du clip. Si le passage lui-même est mauvais, retourner au curateur.

`no_montage` : le clip est trop ancien ou modifié ailleurs, le refaire. `source_missing` ou `source_changed` : la vidéo source a bougé ou changé.

## Autres outils

| Besoin | Commande |
|---|---|
| Vérifier l'installation et les modèles | `info` |
| Contrôler un dossier de clips | `qa DOSSIER --campaign ID --contact-sheets` |
| Voir styles, formats, effets, sons | `templates`, `formats`, `effects`, `sounds` |
| Garder les sous-titres déjà dans la source | `--source-captions preserve`, ou `complement` par défaut |
| Tout le reste | `--help`, puis `COMMANDE --help` |
