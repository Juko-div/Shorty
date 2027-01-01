# Runbook Shorty AI

## Parcours par défaut

1. Identifie la source et le brief, puis lance campaign run avec le profil, la source et le nombre demandé.
2. Traite les demandes éditoriales retournées par Shorty, puis reprends le même lot.
3. Livre les exports validés et indique les éventuels clips bloqués.

Le moteur enchaîne acquisition, transcription, validation du plan, rendu et QA. N'exécute une commande isolée que si le lot remonte un problème précis ou si la demande porte sur une étape seule. Les sections détaillées servent de référence selon l'étape. En mode automatique, cadre le sujet si l'action reste lisible. Les bandes noires, le flou de fond et l'écran partagé se choisissent sur demande.

## Lancer ou reprendre un lot de campagne

Pour une nouvelle campagne, mets les réglages dans campaigns/<id>/profile.json et les médias dans campaigns/<id>/input/. Tu peux énumérer des fichiers dans inputs (chemins relatifs au profil) et des liens dans source_urls. Sans liste, Shorty découvre les vidéos dans le dossier input de cette campagne. Les sources données via --source prennent la priorité. Les profils campaigns/<id>.json restent utilisables. L'état du lot et ses exports restent dans output/<lot>/.

Une fois le profil prêt, indique le nombre minimal au moteur.

~~~powershell
& ./.venv/Scripts/python.exe shorty.py campaign run hunter_vess hunter_vess_reels --source 'https://www.youtube.com/watch?v=aYRzWlX4kNY' --source './input/autre_video.mp4' --count 10
~~~

Au retour `curation_requested`, fais écrire le plan indiqué par le sous-agent. Il lit la vue éditoriale et obtient les mots autour de chaque coupe avec `shorty.py campaign words CHEMIN_REQUEST --start S --end E`. Relance ensuite la même opération avec le profil et l’identifiant seuls. Shorty retrouve les sources et le quota, réutilise les rendus valides, puis vérifie les exports attendus. Un lot sous le quota retourne `incomplete`. Une reprise conserve le pack et utilise la copie du profil enregistrée pour le lot. Les anciens lots sans copie figent le profil courant à leur première reprise. Pour appliquer un nouveau brief ou de nouvelles consignes de curation à la même source, démarre un lot avec un nouvel identifiant. Pour ajouter des sources au lot, redonne les sources précédentes dans le même ordre, puis ajoute les nouvelles.

La réponse structurée indique le nombre de clips prêts, les chemins absolus des MP4 validés dans `exports` et les actions éditoriales attendues. Les détails sont dans `output/<lot>/.campaign.log`.

Pendant le traitement ou après une interruption, `shorty.py campaign status IDENTIFIANT` lit le dernier état enregistré, le nombre validé et les erreurs de chaque source. `in_progress` indique la dernière étape commencée. Une interruption peut laisser cet état sur disque. Reprends avec `shorty.py campaign run PROFIL IDENTIFIANT`. Un échec de rendu sur un clip laisse les autres avancer. Consulte render_errors ou qa_errors pour les seuls fichiers touchés. Une reprise garde les clips déjà prêts tant que leur passage et leurs réglages n’ont pas changé, même si Shorty a évolué entre-temps. `--refresh` les refait tous avec la version actuelle. Les rejets de durée sont signalés dans duration_rejections : révise la coupe ou écarte le clip, sans relancer l’encodage de la même coupe. Ouvre le journal seulement si le résultat ne suffit pas à résoudre un blocage.

### Attendre le résultat dans un chat Codex actif

Lance la commande et attends son résultat dans le même appel à l’outil d’exécution. Sous Windows, depuis la racine du dépôt, utilise ce modèle dans `functions.exec` en adaptant la commande au lot. Utilise la même attente à chaque reprise.

~~~javascript
// @exec: {"yield_time_ms": 1000}
let result = await tools.exec_command({
  cmd: "& ./.venv/Scripts/python.exe shorty.py campaign run vexssa vexssa_test --count 5",
  workdir: "C:/Users/LENOVO/workspace/shorty",
  yield_time_ms: 1000,
});
const output = [result.output];
while (result.session_id != null) {
  result = await tools.write_stdin({
    session_id: result.session_id,
    chars: "",
    yield_time_ms: 45000,
  });
  output.push(result.output);
}
text({ exit_code: result.exit_code, output: output.join("") });
~~~

Quand l’appel retourne un identifiant de cellule, attends cette même cellule avec `functions.wait`, par fenêtres de 60 secondes maximum. Fais un point sur un changement utile et évite les sondages parallèles du journal. Si la fenêtre expire, continue d’attendre la cellule. Le code dans la cellule gère lui-même les attentes du processus. Les arguments de la commande et les autorisations éventuelles suivent les règles habituelles de l’environnement.

- `awaiting_decisions` indique une demande de curation, de relecture ou de sous-titres. Traite la demande dans `sources`, puis reprends le même lot.
- `failed` indique un blocage. Lis l’étape et le message dans `sources`, puis le journal si nécessaire.
- `incomplete` indique que les exports validés sont sous le quota. Cherche de nouveaux passages ou ajoute une source autorisée.
- `completed` indique que le quota est atteint. Regarde chaque clip avec le fichier `checklist` de sa source, qui reprend toutes les règles de la campagne. Coche ce que tu as vérifié à l’image et au son, corrige le reste, puis livre les MP4 indiqués dans `exports`.
- Si la commande se termine sans réponse structurée, traite le code de sortie et le diagnostic comme un échec d’exécution.

## Identifier la source et le brief

Depuis la racine du dépôt, utilise `./.venv/Scripts/python.exe` sous PowerShell ou `./.venv/bin/python` sous Linux. Pour préparer l’environnement, suis le [README](README.md#démarrer-sous-windows). Lis la demande pour repérer les sources indiquées, la campagne, le nombre de clips et le livrable. Rassemble les indices dans le chat et le projet avant de demander une précision.

| Ce que l’utilisateur fournit | Où chercher et quoi utiliser |
|---|---|
| Fichier joint, chemin ou nom de fichier | Vérifie le chemin exact. Pour un nom seul, cherche dans `input/` et `experiments/inputs/`. Le fichier demandé est la source. |
| « J’ai mis la vidéo dans input » | Lance `shorty.py list --json`. Relis les noms, dates et durées. Une vidéo qui correspond clairement à la demande ou un dépôt récent unique permet de continuer. |
| Dossier local | Liste les vidéos à l’intérieur, sous-dossiers compris. Si les documents locaux font partie du lot, lis leur brief. Traite toutes les vidéos si le lot est demandé. Pour une demande au singulier et plusieurs choix plausibles, présente les candidats utiles. |
| Lien vers une vidéo web | Réutilise sa copie locale si elle est identifiée. Sinon, télécharge la vidéo avec la commande ci-dessous. |
| Lien Drive, Google Doc ou brief | Lis le contenu, identifie les médias source et reporte les règles de campagne. Suis le parcours Drive ci-dessous. |
| Nom d’une campagne ou « fais les clips » sans autre lien | Cherche le profil avec `campaign list --json`, les sources avec `list --json`, puis les packs et les plans existants pour cette campagne. Utilise un fichier clairement correspondant ou la source désignée par le profil. |

`list --json` distingue `input/` et `experiments/inputs/` et fournit les chemins absolus, dates de modification et durées disponibles. `.json3`, `.srt`, `.vtt` et fichiers incomplets sont des annexes. Si plusieurs sources restent plausibles après vérification, demande seulement laquelle traiter en indiquant les noms utiles. Si la demande est de choisir les vidéos d’une chaîne ou d’une campagne, exerce ce choix dans le périmètre donné.

### Lire un brief Drive et retrouver ses sources

1. Utilise le connecteur Google Drive si disponible. Pour un dossier, liste ses fichiers et les sous-dossiers pertinents, récupère les pages suivantes si nécessaire et repère les briefs, les vidéos et les visuels. Pour un Google Doc, lis le document et ses onglets avec Google Docs. Pour les autres fichiers, lis leur contenu avec l’outil adapté au type indiqué par les métadonnées. Pour une ressource publique, la lecture directe du lien est un repli possible.
2. Relève les URL écrites en clair **et** les destinations des hyperliens. Dans un Google Doc, un lien peut être dans `textStyle.link.url` même lorsque le texte affiché dit seulement « ici ». Note le libellé ou la section qui donne le rôle du lien. Les médias bruts, vidéos désignées et chaînes autorisées servent à la curation. Les publications d’exemple, liens de bio, pages de concours et bibliothèques de référence éclairent le brief. Déduplique les URL qui désignent la même vidéo.
3. Si le brief désigne une vidéo déjà présente dans `input/`, utilise ce fichier. Si la source désignée est une vidéo YouTube ou un autre lien média pris en charge, transmets cette URL à `download`. Si le brief indique seulement une chaîne et que le choix t’est confié, cherche une vidéo complète adaptée à la campagne sur cette chaîne et télécharge son lien vidéo. Si la vidéo brute est un fichier Drive, récupère le fichier via le connecteur et utilise le chemin local lorsqu’il peut le matérialiser. Une URL directe vers un fichier public peut aussi être essayée avec `download`. Pour un blocage d’accès ou de transfert persistant, précise quel fichier ou quel brief manque et continue avec les entrées déjà exploitables.
4. Reporte les exigences dans un **profil local** `campaigns/<id>.json`. Reprends le profil existant s’il correspond à la même campagne. Mets à jour les champs confirmés par le brief fourni et garde les autres choix déjà établis. Ajoute le lien de provenance dans `brief_url` et la source autorisée dans `source_url`. Si plusieurs vidéos sont désignées, conserve leurs URL dans `source_urls`. N’invente ni chiffres ni contraintes.
5. Vérifie le résultat avec `campaign show CHEMIN_DU_JSON --json`. Passe le même chemin ou identifiant à `analyze`, `curate-check`, `batch` et `qa`. Le pack de curation transmet au curateur les règles copiées. Pour une demande en lot, prépare un pack et un plan par vidéo et applique le profil commun.

| Exigences du brief | Champs du profil |
|---|---|
| Identité et provenance | `id`, `name`, `sponsor`, `brief_url`, `source_url`, `source_urls` selon les informations disponibles |
| Durée et format | `genre`, `min_duration` et `max_duration` en secondes, `default_mode`, `sub_template`, `no_title` et `title_duration` selon les règles et préférences |
| Légende | `mentions`, `hashtags`, `caption_lines`, `caption_format` |
| Overlay fourni | `watermark` avec son chemin local et ses paramètres. Conserve l’obligation dans `rules` si l’asset manque, et signale-la dans la livraison |
| Préférences de sélection | `editorial_preferences` pour l’angle, l’accroche, la progression, la fin et le repère de durée indicatif |
| Sélection, plateformes et conditions éditoriales | `rules` pour les règles utiles qui n’ont pas de champ dédié, notamment sujets autorisés, angle, exemples et musique demandée |

Utilise [le profil DannyGrubs](campaigns/danny_grubs.json) comme exemple de structure. Les règles de la campagne courante viennent de son propre brief.

### Orienter la sélection par campagne

Ajoute au profil les préférences utiles à la sélection. Voici un exemple de campagne de cuisine qui suit la préparation jusqu’au résultat.

~~~json
{
  "editorial_preferences": {
    "angle": "Suivre la transformation d’un ingrédient en plat.",
    "hook": "Ouvrir sur un geste visuel ou une question précise sur le résultat.",
    "retention": "Garder les étapes qui changent visiblement l’état du plat.",
    "ending": "Aller jusqu’au plat dressé ou jusqu’à la réaction à la dégustation si elle conclut le passage.",
    "duration_hint": "Environ 40 secondes, avec la latitude d’aller jusqu’au résultat."
  }
}
~~~

Les règles du profil (`rules`, durées, mentions, hashtags) arrivent à deux endroits : le prompt du curateur, et `rules` dans la réponse de `campaign run`, pour l’agent qui monte. Écris donc dans `rules` toute règle du brief qui concerne la fabrication du clip. Laisse de côté ce qui ne la concerne pas, comme le paiement ou l’engagement minimal après publication.

Renseigne uniquement les clés de l’exemple qui s’appliquent à la campagne avec un texte non vide. Le prompt du curateur et la vue éditoriale reprennent ces préférences. `duration_hint` remplace le repère général lié au genre. Les bornes obligatoires viennent de `min_duration`, `max_duration`, des options CLI et de la durée source.

### Sous-titres et titre par défaut

Sans demande, un clip a des sous-titres `duo` : deux mots à la fois, blancs, sur une grande ombre douce, et **pas de titre**. Une campagne change de style avec `sub_template`, une commande avec `--sub-template`.


Pour une campagne qui veut un titre, mets `title_style` dans le profil, ou `--title-style` dans la commande :

- `none` : pas de titre.
- `hook` : un titre court affiché avec les sous-titres.
- `pov` : une phrase « POV: … » seule à l’écran pendant 5 s, puis les sous-titres. `title_duration` change la durée. Le curateur l’écrit dans `hook_title`, 12 mots et 64 caractères au plus.

Un ancien profil qui parle déjà de titre (`"no_title": false`, `title_duration` ou `title_font`) garde le sien. Sur un clip fini : `clip edit CLIP --title 'POV: …' --set overlay.title.alone=true --set overlay.title.end=5 --set overlay.title.top=null`.

### Personnes à montrer d’abord

Étape facultative, pour un brief qui ne veut voir que certaines personnes. Sans elle, le cadre suit celui qui parle, quel qu’il soit.

Mets leurs noms dans le profil : `"people_first": ["Mads", "Benny"]`. Au premier lancement, `campaign run` lit la vidéo une fois et donne dans `people.board` une planche numérotée des visages. Regarde-la, puis nomme chacun. Une même personne peut avoir plusieurs numéros, de face et de profil.

~~~powershell
& ./.venv/Scripts/python.exe shorty.py people VIDEO --name 12=Mads --name 1=Benny --name 8=Benny
~~~

Si des noms manquent quand le plan est prêt, le lot s’arrête sur `people_requested`. Hors campagne, `shorty.py people VIDEO` fait la planche et `--first Mads,Benny` choisit. Tous les montages de cette vidéo en tiennent compte, `--first ''` arrête.

Une personne privilégiée passe avant une autre, même si l’autre parle. Entre privilégiées, celle qui parle l’emporte. Trop petite au fond, elle ne prend pas le cadre. Si seule une autre personne est à l’image, elle reste montrée. Un visage que Shorty ne reconnaît pas, de profil ou flou, garde le cadre s’il parle et qu’aucune personne privilégiée ne parle : c’est souvent l’une d’elles.

Le modèle est [SFace](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface), sous [licence Apache 2.0](models/face_recognition_sface.LICENSE.txt), dans `models/face_recognition_sface_2021dec.onnx` (SHA256 0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79). Tout reste sur l’ordinateur, dans `campaigns/.people/`.

### Acquérir une vidéo à partir d’une URL

~~~powershell
$shortyPython = '.\.venv\Scripts\python.exe'
$shortyUrl = 'https://www.youtube.com/watch?v=ID'
$shortyDownload = & $shortyPython shorty.py download $shortyUrl --json
if ($LASTEXITCODE -ne 0) { throw ($shortyDownload -join "`n") }
$shortySource = ($shortyDownload | ConvertFrom-Json).video_path
~~~

Le téléchargement utilise yt-dlp, Node.js lorsque nécessaire et FFmpeg pour assembler les flux. Il écrit dans `input/`. Utilise le **chemin retourné** dans `video_path`, quel que soit le conteneur. Pour une source locale, affecte simplement son chemin exact à `$shortySource`. Utilise le [guide de dépannage](TROUBLESHOOTING.md#téléchargement-youtube) en cas d’échec de téléchargement.

## Boucle de production

### 1. Préparer le pack de curation

Utilise la source retenue et le profil préparé à l’étape précédente. En l’absence de campagne, omets `--campaign`.

~~~powershell
$shortyPython = '.\.venv\Scripts\python.exe'
$shortyCampaignArgs = @()  # Exemple avec profil : @('--campaign', 'danny_grubs')
$shortyCount = 3            # Remplacer si l’utilisateur a demandé un autre nombre
$shortyAnalysis = & $shortyPython shorty.py analyze $shortySource --count $shortyCount @shortyCampaignArgs --json
if ($LASTEXITCODE -ne 0) { throw ($shortyAnalysis -join "`n") }
$shortyPack = $shortyAnalysis | ConvertFrom-Json
$shortyPlan = $shortyPack.plan_destination
~~~

- La réponse donne `request_path`, `curator_prompt_path`, `curation_view_path`, `transcript_path` et `plan_destination`. `curation_requested` signifie que le pack est prêt pour le curateur. La vidéo finale vient après `batch`.
- Le champ `genre` du profil choisit le format éditorial. Utilise `trailer` pour une bande-annonce, `comedy` pour de l’humour et `auto` pour une source mixte. Sans repère de campagne, le podcast vise environ 20 s et les autres formats ont un repère souple de 15 à 60 s. Seules les bornes demandées par le brief ou la commande limitent les coupes dans la durée disponible. Le champ `default_mode` règle séparément le cadrage.
- Dès que la clé ElevenLabs est là, Shorty envoie le son à ElevenLabs (Scribe), ce qui consomme des crédits. En cas d’échec, il essaie Groq si sa clé est là, puis la piste JSON3 de YouTube, puis Whisper local, dont le modèle doit être en cache. SHORTY_LOCAL_STT=1 ou SHORTY_ALLOW_CLOUD=0 garde tout sur l’ordinateur, sans dépense. Groq est sauté si l’audio compressé dépasse 25 Mo. La vue de curation affiche les repères sonores de Scribe quand ils sont disponibles. Utilise `--prompt` pour les noms ou termes rares et `--lang` si la langue est connue. `--use-yt-subs` est un choix explicite pour réutiliser une piste JSON3 adaptée. Le cache local dans `temp/` évite de refaire l’ASR sur la même source avec les mêmes réglages.
- Si un plan approuvé existe déjà pour cette source et ces contraintes, valide-le et saute directement au rendu ou à la reprise du clip demandé. Conserve le plan et son transcript ensemble. Utilise `curate VIDEO --transcript TRANSCRIPT` pour préparer un pack à partir d’une transcription locale choisie. `auto VIDEO` prépare également un pack.

### 2. Déléguer la sélection éditoriale

Confie au [sous-agent shortform-curator](docs/agents/shortform-curator.md) le prompt, la vue complète, le transcript, la requête et le [skill Kallaway](.agents/skills/kallaway-shortform/SKILL.md). Sol en effort moyen convient à une sélection ordinaire. L’agent lit la source dans l’ordre, vérifie les finalistes à l’image et à l’écoute, puis livre `plan.json` à la destination prévue. Le nombre est une cible. Garde les extraits qui ont une entrée autonome et une chute entière.

Pour le divertissement et les scènes où l’image donne le sens, prépare les planches avec `curation-frames REQUEST`. La commande retourne le chemin de `context.md` et les images sont dans le même dossier. Demande à Luna en effort faible de décrire les actions horodatées. Enregistre ses observations dans `observations.md` à côté du contexte. Pour chaque finaliste, relance `curation-frames REQUEST --start SECONDES --end SECONDES` et vérifie l’action et la parole avant et après les coupes. Le curateur décide du passage et du titre à partir de ces indices. Vérifie ce que chaque plan apporte au hook, à la progression ou à la dernière réaction. `title_duration` permet de retirer un titre temporaire au moment choisi.

### 3. Valider et corriger le plan

~~~powershell
& $shortyPython shorty.py curate-check $shortyPlan --video $shortySource @shortyCampaignArgs --fix
~~~

`--fix` règle les métadonnées et les ajustements de mots pris en charge. Corrige les erreurs bloquantes. Pour une alerte éditoriale, revois le passage signalé avec le curateur. Utilise `--json` pour lire les codes. Une pause dans les mots transcrits peut correspondre à une action utile à l’image. Le bon passage, la réaction complète et la parole aux bornes se vérifient sur la source.

### 4. Choisir les sous-titres

- Le rendu génère les sous-titres à partir des mots horodatés, quel que soit le style. `motion`, `kinetic`, `editorial` et `spatial` composent eux-mêmes leurs scènes. `templates` liste les styles et `formats` les modes. Sans profil, les réglages du moteur sont accessibles avec `batch --help`.
- `--source-captions complement` complète les passages sans incrustation détectée. C’est le mode par défaut, sauf préférence du profil. `preserve` conserve les incrustations détectées sur l’extrait. `detect-subs VIDEO` aide au diagnostic. Utilise `--no-subs` sur demande et `--force-subs` uniquement après avoir vérifié l’image.

### 5. Rendre les clips dans un dossier identifié

~~~powershell
$shortyOutput = Join-Path 'output' ([IO.Path]::GetFileNameWithoutExtension($shortySource))
& $shortyPython shorty.py batch $shortySource --clips $shortyPlan @shortyCampaignArgs --out-dir $shortyOutput --skip-existing
if ($LASTEXITCODE -ne 0) { throw 'Rendu Shorty incomplet. Lire le diagnostic du lot.' }
~~~

- Pour tester un style ou comparer des variantes, utilise un dossier dédié dans `experiments/previews/`. `render` sert aux essais techniques sur un passage connu. Le rendu de production passe par `batch` avec le plan validé.
- `--clip-index 1 --clip-index 5` ne reprend que les passages demandés. `--skip-existing` réutilise les exports dont le manifeste correspond à la source, au plan et aux options. Si l’encodeur matériel échoue, le moteur peut basculer sur le CPU. `--encoder cpu` permet de le choisir explicitement.
- En `full`, Shorty met le cadre sur la personne qui parle, reconnue par sa voix et son visage (`models/speaking_lr_asd.onnx`). Quand personne ne parle, il reste au centre de la source, sauf si le centre est vide ou si quelqu'un de plus proche est sur un côté. Il suit cette personne si elle sort du cadre. Il ne partage jamais l'écran de lui-même : `--duo-mode split` le demande. Les formats carrés et 4:3 suivent la même règle. `render`, `batch` et `campaign run` cadrent de la même façon. `--framing-focus scene`, ou `"framing_focus": "scene"` dans un profil, garde toute l'image. `stream_split`, `split` et `blur` gardent leur propre cadrage. Pour les jeux en direct, choisir le format streaming. Les plans approuvés gardent leurs repères. Si un passage est mal cadré, le corriger avec `--reframe`, voir l'étape 7. Pour un podcast à une voix, `--podcast-sfx` ajoute sur demande un déclencheur photo et jusqu’à trois passages de clavier calés sur le texte. Le moteur mixe ces effets sous la voix.
- `window_…` montre la source dans une forme posée sur un fond noir vertical : `window_3x4`, `window_1x1`, `window_4x3`, `window_16x9`, `window_cinema`, `window_ultrawide`, `window_stack2`, `window_stack3`, `window_slices`, `window_side`, `window_circle`, `window_film`, `window_keyhole`, `window_arch`, `window_binoculars`. Utiliser un style de sous-titres animé, placé selon le cadre.
- `card` place une carte carrée dans le 9:16 avec bandes vierges. `crop_card_title` réserve une bande pour le titre. [formats_spec.json](formats_spec.json) fait foi pour la compatibilité du cadrage, des titres et des sous-titres.

#### Split jeu et visage, ou vidéo horizontale

Une fois les extraits choisis, l'agent qui lance le montage regarde la vidéo et décide du format.

**Split avec des zones mesurées.** Extraire quelques images de chaque extrait, mesurer la zone du jeu et celle de la webcam, puis écrire un fichier à côté du plan, par exemple `edit_1.json`, et le citer dans le clip : `"edit_plan": "edit_1.json"`.

~~~json
{"schema_version": "shorty.edit/v1", "timebase": "clip_relative", "source_start": 379.35, "intervals": [
  {"start": 0, "end": 6.2, "frame": "areas", "top": [550, 210, 980, 870], "bottom": [42, 38, 416, 370]},
  {"start": 6.2, "end": 7.6, "frame": "wide"},
  {"start": 7.6, "end": 16.55, "frame": "focus", "x": 0.45}
]}
~~~

- `top` et `bottom` sont des zones `[gauche, haut, largeur, hauteur]`, en pixels de la source. Chacune remplit sa moitié. Viser une largeur de 1,125 fois la hauteur, sinon les bords qui dépassent sont coupés. Rien n'est déformé.
- `source_start` est le `start` du clip. Les temps partent de 0 et couvrent tout le clip, sans trou.
- Quand la source passe en plein écran, la webcam disparaît : mettre `focus` ou `wide` sur ce passage, sinon la moitié basse montre du décor. Regarder les images autour de chaque changement.
- `curate-check --video VIDEO` refuse une zone qui sort de l'image.
- Garder le mode `full`.

**Vidéo horizontale entière.** `--mode window_16x9` la montre avec des bords arrondis sur fond noir, sans `edit_plan`. Pour un passage seulement, ou sans arrondi, utiliser `wide` dans le plan de montage.

#### Sous-titres autour du sujet

Utiliser `--sub-template spatial` dans un rendu ou un lot, ou `"sub_template": "spatial"` dans un profil. Shorty utilise la transcription synchronisée et analyse le plan après recadrage. Chaque petit groupe reste ancré pendant que ses mots apparaissent. Le texte blanc en SF Pro est associé à une seconde ligne crème en Instrument Serif italique.

Le moteur examine plusieurs images pour éviter les visages et privilégier une zone libre au-dessus ou sur les côtés. Le bas reste disponible en plan serré. Vérifier les gestes rapides, les changements de plan, les logos et les textes déjà présents. Le modèle local nécessaire est `models/face_detection_yunet_2023mar.onnx`.

#### Ouvertures et sons facultatifs en clipping

Privilégier un passage compréhensible dès la première phrase, une vraie chute et un cadrage qui garde le sujet visible. Laisser les effets désactivés par défaut. Sur un lot, choisir les effets par extrait dans le plan, par exemple `"intro": "flash", "intro_sound": true, "text_sfx": "none"`. Ces champs existent aussi dans le profil de campagne. Le clip prime sur la commande, qui prime sur la campagne.

Le flash utilise [MODNet](https://huggingface.co/Xenova/modnet/blob/main/onnx/model.onnx) installé dans `models/modnet.onnx` (SHA256 07c308cf0fc7e6e8b2065a12ed7fc07e1de8febb7dc7839d7b7f15dd66584df9). Sans ce fichier, le modèle Selfie local prend le relais avec des contours moins fins.

- `--intro flash` illumine les silhouettes après recadrage pendant 0,6 s avec un halo, des variations irrégulières et de brefs décalages horizontaux, avec Glitch.MP3. Si le masque est incertain ou le modèle indisponible, les deux sont omis. Vérifier les contours, notamment en duo et sur les fonds floutés.
- `--intro pixel` révèle l’image en neuf paliers sur 0,72 s avec un son de synthèse progressif (pixel_resolve.wav). Éviter si un texte intégré à la source doit se lire immédiatement. Les titres ajoutés par Shorty restent nets.
- `--no-intro-sound` coupe le bruitage, `--intro none` désactive l’ouverture.
- `--text-sfx keyboard` accompagne le titre ou les sous-titres ajoutés par Shorty. Deux accents maximum, espacés de quatre secondes minimum. Le son de l’ouverture est prioritaire pendant toute la transition. Alternatives disponibles avec `click`, `pop`, `tick`. Les options actives remplacent le préréglage `--podcast-sfx` pour éviter les doublons.
- [Interface Sounds](https://kenney.nl/assets/interface-sounds) de Kenney, [miroir WAV](https://github.com/Calinou/kenney-interface-sounds/tree/4596a49), [licence CC0](assets/audio/kenney/LICENSE.txt). Trois sons de ce pack sont gardés. Cette licence ne couvre qu’eux. Le glitch, le clavier et le déclencheur proviennent du stock préexistant.

#### Sous-titres animés, sons, couleur et cadres

Pour choisir quoi mettre et où, suivre le skill `.agents/skills/shorty-habillage`. Rien n'est ajouté sans demande. Quand l'utilisateur ou le brief en demande, écrire dans le clip du plan :

~~~json
"sfx": [{"sound": "cha_ching", "at": 512.3, "word": "dollars"}],
"color": {"look": "warm"},
"windows": [{"shape": "window_keyhole", "from": 512.3, "until": 514.0}],
"captions": {"size": 1.1, "strong": [{"at": 512.3, "word": "dollars"}]}
~~~

- `captions` règle un style animé : `position`, `size`, `line`, `words`, `color`, `accent` et `strong`, les mots mis en valeur. `shorty.py effects captions.animated` liste les styles. Sans `position`, Shorty repère la personne dans l'image cadrée et garde le texte hors du visage, ou de toute la personne selon le style.
- `"sfx": "auto"` laisse Shorty placer les sons : ouverture, clics sur les premiers mots, changements de plan, mots forts. Chaque son devient un effet ordinaire, à corriger avec `clip edit`.
- Dans `color`, `"tone": "auto"` mesure l'image, adoucit les blancs et assombrit un peu pour que le texte crème ressorte. Une image déjà sombre ne change pas. Pour l'imposer : `"tone": {"darken": 0.2, "lights": 0.8}`.
- La bibliothèque a été vidée à la demande de l’utilisateur. Il reste les sons dont les effets ont besoin. Pour en ajouter, déposer les fichiers dans `assets/audio/` puis lancer `scripts/sounds.py update`. L’application les ajoute aussi, depuis sa page Sons.
- `shorty.py sounds money` cherche un son par nom ou par usage. L'attaque du son tombe sur le mot, même si le fichier commence par un silence ou une montée.
- `at` est en secondes de la vidéo source, comme `start` et `end`. `word` est facultatif : il vérifie que le bon mot est visé. `volume`, en décibels, et `length`, en secondes, le sont aussi.
- `color` accepte une ambiance, `natural`, `warm` ou `cinema`, et les réglages `contrast`, `saturation`, `warmth` et `teal_orange`. `lut` applique une table de couleurs `.cube`, cherchée à côté du plan puis depuis le dépôt, dosée par `lut_strength`. Un profil de campagne peut aussi porter `color`, pour les clips qui n'en ont pas.
- `windows` change de cadre pendant un moment du clip, puis le cadrage normal revient. Une à trois secondes, sur une bascule de l'histoire : une révélation, un échange, une chute. `from` et `until` se calent sur les mots les plus proches. `window_stack3` demande un moment où les deux personnes sont à l'image, sinon la même tête apparaît trois fois.
- Peu de sons, sur les mots qui comptent. Écouter le résultat avec `clip preview CLIP.mp4 --excerpt DEBUT DUREE`.
- Sur un clip déjà rendu, les mêmes effets sont `audio.sfx`, `image.color`, `image.lut` et `image.tone`, voir l'étape 7.

### 6. Auditer, reprendre et livrer

~~~powershell
& $shortyPython shorty.py qa $shortyOutput @shortyCampaignArgs --contact-sheets
~~~

Contrôle l’intégrité et la présence des MP4, leurs dimensions, l’audio, les légendes et les exigences campagne. Écoute un export et utilise les planches pour vérifier le début, la chute, le cadrage et la lisibilité. Si le défaut tient au titre, à un mot, à un effet ou à la coupe, corrige le clip, voir l’étape 7. Sinon, si le défaut est local, rejoue `batch --clip-index` pour le clip touché, puis relance `qa`. Si le défaut vient de la sélection, retourne au curateur. Pour un lot long, enchaîne les étapes selon leurs codes de retour et consulte le journal à la fin ou sur erreur.

### 7. Corriger un clip sans tout refaire

Chaque clip rendu garde son montage dans `.manifests/`. Un titre, un mot, un effet ou la coupe se corrigent à partir de ce montage, sans nouvelle analyse de la vidéo.

~~~powershell
& $shortyPython shorty.py clip show CLIP.mp4
& $shortyPython shorty.py clip preview CLIP.mp4 --title 'Nouveau titre' --word w12=texte
& $shortyPython shorty.py clip edit CLIP.mp4 --title 'Nouveau titre' --word w12=texte
~~~

1. `show` donne en JSON le titre, les effets avec leurs réglages, et les mots avec leur identifiant et leurs temps dans la vidéo source.
2. `preview` crée des images aux moments touchés. `--at 0.5 3.8` choisit leurs instants. Avec `--excerpt DEBUT DUREE`, il crée un court extrait avec le son.
3. `edit` rend une nouvelle version dans le sous-dossier `corrections/`, par exemple `clip_v2.mp4`. L’ancien clip reste intact et relancer la campagne ne touche pas à ce sous-dossier. C’est la version corrigée qu’il faut remettre.

- Autres corrections : `--start` et `--end` déplacent la coupe, en secondes de la vidéo source. `--set`, `--add` et `--remove` changent, ajoutent ou retirent un effet du catalogue `shorty.py effects`. `--edits FICHIER.json` applique une liste, plus simple que des guillemets dans PowerShell. Voir `shorty.py clip edit --help`.
- `clip board CLIP1 CLIP2 …` relit vite beaucoup de clips : une image par clip, avec tous ses plans numérotés et le cadre dessiné, et son texte. `--reframe '#7 x=0.66'` corrige le plan 7.
- L'agent `shorty-monteur` (`.claude/agents/`) fait ce travail : lui donner les clips, la demande mot pour mot et les règles du brief sur les personnes.
- `--drop` retire un passage au milieu du clip : `'#5-#6'` pour des plans de la planche, `w12-w20` pour des mots, `6.2-9` en secondes du clip, `pause:w11` pour resserrer un silence. Les sous-titres, les sons et le cadrage suivent. `show` et `board` listent les silences de 0,8 s ou plus : regarder l'image avant de couper, rien n'est retiré tout seul. Ce qui suivait un mot retiré est annoncé dans `lost`.
- `--copy 'PASSAGE at=PLACE'` copie un passage à un autre moment du clip, il passe alors deux fois. `--move` le déplace. Le passage s'écrit comme pour `--drop`, ou `source:1230.5-1234` en secondes de la source s'il n'est pas dans le clip : seul ce morceau est alors analysé. La place est `0`, `end`, un mot `w3`, un plan `#4` ou des secondes. L'agent `shorty-monteur` décide s'il faut s'en servir, clip par clip. Ouvrir sur un moment choc est un usage possible, pas une règle.
- `--reframe 'PASSAGE RÉGLAGES'` recadre un passage et laisse le reste du clip à l'identique. L'option se répète. Le passage est en secondes du clip, ou va d'un mot à un autre.
  - `'6-9 move=0.1 zoom=1.3'` décale le cadre vers la droite et serre. `move=-0.1` va à gauche. Le suivi de la personne est gardé.
  - `'6-9 frame=focus x=0.7'` centre sur ce point de la source, de 0 à gauche à 1 à droite. `y` fait de même de haut en bas, avec un zoom.
  - `'w12-w20 frame=split x=0.3 second_x=0.7'` montre deux personnes. `'6-9 frame=wide'` montre toute l'image.
  - `'6-9 shape=1:1'` change le format de ce passage : `full`, `4:5`, `1:1`, `4:3` ou `16:9`.
  - `'6-9 frame=auto'` rend le choix à Shorty.
- Avec un `--reframe`, `preview` met à côté du résultat l'image d'origine, le cadre dessiné, les visages avec leur `x` et des repères de 0 à 1. `--source` donne cette vue sans rien corriger : s'en servir pour lire les positions au lieu d'extraire des images à la main.
- Rallonger vers un passage jamais vu analyse seulement le morceau ajouté. Le cadrage déjà choisi ne change pas.
- Un refus donne un code stable dans `error.code`. `no_montage` : le clip date d’avant cette fonction ou a été modifié ailleurs, relancer la commande qui l’a créé. `source_missing` et `source_changed` : la vidéo source a bougé ou changé.
- `lost` et `warnings` signalent ce que la correction laisse de côté. Relancer `qa` sur le sous-dossier `corrections` avant de remettre le clip.
- Les mêmes actions existent en outils MCP : `clip-show`, `clip-preview` et `clip-edit`.

Remets les **MP4 existants**, leurs titres et durées, le dossier audité et `POSTS.md` si les légendes sont utiles. Indique les clips écartés ou les éléments de campagne encore manquants. La demande de clips couvre la préparation locale. La programmation et la publication se font sur demande distincte.

### 8. Publier et récupérer les liens

Pour une demande comme « programme les 15 clips toutes les 2 h sur l’Instagram 32tokens », confie au [sous-agent shorty-publisher](docs/agents/shorty-publisher.md) la demande mot pour mot, la campagne, le dossier des clips et le fuseau horaire. Il relit le brief, dresse les règles de chaque plateforme, corrige les textes et écrit `campaigns/<id>/publications/<date>-<sujet>/plan.json`. Il ne publie rien.

Montre ensuite à l’utilisateur le calendrier complet, les textes corrigés avec avant et après, les questions et les règles absentes du profil. Reporte ses réponses en redonnant le plan au sous-agent. Une règle s’ajoute au profil seulement après son accord.

Contrôle ensuite le plan. La commande n’envoie rien et n’appelle pas Schedchie :

```powershell
& $shortyPython shorty.py publish check campaigns/ID/publications/DATE-SUJET/plan.json
```

- `ready` vaut `true` quand rien n’empêche l’envoi. Sinon, `problems` donne chaque refus, sa raison et les posts touchés, et la commande sort avec le code 1.
- Sont refusés : fichier absent, compte manquant, plateforme non autorisée par le plan ou par le profil, mention ou hashtag manquant ou mal placé, texte trop long, date passée, clip déjà envoyé sur ce compte, règle non jugée et question bloquante sans réponse.
- `calendar` donne le calendrier à montrer, `fingerprint` l’empreinte de tout ce qui partirait : clips, comptes, textes, et dates ou rythme.
- `pace` est le rythme du plan, sans heures fixes : par défaut un post par heure sur Instagram, avec une pause la nuit à New York, et « à la main » sur YouTube (0 minute). Les heures de `calendar` sont alors celles d’un envoi immédiat : dis à l’utilisateur que le premier post part environ 5 minutes après son oui. Un post « à la main » a `held` à `true` et aucune heure : il est « En attente » dans l’application, et l’utilisateur le fait partir depuis la page Campagnes de l’application. Ne le fais jamais partir à sa place.
- `paused` dans `problems` : l’utilisateur a mis la campagne, ou les comptes des posts cités, en pause. Dis-le lui et attends. Lui seul la reprend, depuis la page Campagnes de l’application.
- `reminders` ne bloque pas : questions facultatives et hashtags du profil absents d’un post.
- Le contrôle connaît les posts envoyés par Shorty pour cette campagne, pas ceux publiés ailleurs. Le sous-agent les cherche dans Schedchie.
- Il ne vérifie la place d’une mention que si le plan la décrit dans `check`. Il ne juge ni l’image, ni le son, ni le ton.

**Programmer.** Seulement après un oui de l’utilisateur au calendrier complet, avec l’empreinte de ce calendrier :

```powershell
& $shortyPython shorty.py publish send campaigns/ID/publications/DATE-SUJET/plan.json --approved EMPREINTE
```

- Un seul oui suffit pour tout le lot. Si un texte, une date, un compte ou un clip change ensuite, l’envoi est refusé : montre le nouveau calendrier et redemande l’accord. N’utilise jamais une empreinte que l’utilisateur n’a pas acceptée.
- Avec un rythme, lance l’envoi dès le oui. Montre ensuite les heures définitives, données par `calendar` dans la réponse.
- Compte environ une minute par clip. Lance la commande en arrière-plan pour un lot.
- `done` vaut `true` quand tous les posts sont programmés. Sinon, `errors` dit pourquoi. Après une coupure, relance la même commande : les posts déjà programmés ne repartent pas. `in_doubt` demande d’attendre 5 minutes avant de relancer.
- Schedchie publie ensuite à l’heure, même PC éteint. Shorty ne supprime aucun post. L’utilisateur les déplace depuis la page Campagnes de l’application.
- Un post refusé à son heure repasse une seule fois derrière le dernier post prévu de son compte, au rythme de ce compte. L’application le fait seule. Sur un compte à la main, ou après un second échec, l’utilisateur décide.

**Relever les liens.** Quelques minutes après l’heure d’un post :

```powershell
& $shortyPython shorty.py publish links ID
```

- La commande donne l’état et le lien de chaque post, et écrit le tableau `campaigns/ID/publications/LINKS.md`. `waiting` compte les posts dont on attend encore quelque chose.
- Schedchie garde sa lecture d’un compte pendant 5 minutes. Si un lien manque, attends ce délai avant de relancer.
- L’application Shorty, même fenêtre fermée, relève les liens toute seule et prévient avec une notification.
- Un post `failed` donne sa raison. Un post `missing` n’existe plus dans Schedchie alors que son heure est passée : il compte toujours comme publié.
- `warnings` signale une étape ratée après la mise en ligne, par exemple un premier commentaire.

## Trouver l’outil adapté

| Besoin | Commande ou emplacement |
|---|---|
| Vérifier Python, FFmpeg, l’accélération et les modèles locaux | `shorty.py info` et [README](README.md) |
| Retrouver des fichiers ou une campagne | `shorty.py list --json`, `campaign list`, `campaign show ID` |
| Télécharger ou transcrire seul | `shorty.py download URL` ou `shorty.py transcribe VIDEO` |
| Comprendre un clip ou une alerte de montage | `shorty.py inspect VIDEO`, `qa --contact-sheets` et le manifeste dans `.manifests/` |
| Adapter le format ou les sous-titres | `shorty.py formats`, `templates`, `effects`, `sounds`, [tools/caption_styles/](tools/caption_styles/) et `formats_spec.json` |
| Montrer d’abord certaines personnes | `shorty.py people VIDEO` |
| Corriger un clip déjà rendu | `shorty.py clip show`, `clip preview` et `clip edit` |
| Contrôler un plan de publication | `shorty.py publish check` |
| Vérifier la censure ou recréer des légendes | `shorty.py bleep VIDEO`, `shorty.py captions CIBLE` et `--help` de chaque commande |
| Revoir la source et les exports | L'application Shorty, ou `shorty.py clip board` pour une planche par clip |
| Lire les contrats et résoudre un blocage | [Architecture](docs/ARCHITECTURE.md) et [Dépannage](TROUBLESHOOTING.md) |

Consulte `shorty.py --help` pour l’inventaire et `shorty.py COMMANDE --help` pour les options. Les MP4 de production sont dans `output/`, les essais dans `experiments/previews/` et les plans dans `campaigns/curation/`. Les polices, sons et visuels résident dans `assets/`. Les modèles locaux sont dans `models/`.
