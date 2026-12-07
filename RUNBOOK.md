# Runbook Shorty AI

## Lancer ou reprendre un lot de campagne

Une fois le profil prêt, donne les vidéos et le nombre minimal au moteur.

~~~powershell
& ./.venv/Scripts/python.exe shorty.py campaign run hunter_vess hunter_vess_reels --source 'https://www.youtube.com/watch?v=aYRzWlX4kNY' --source './input/autre_video.mp4' --count 10
~~~

Au retour `curation_requested`, fais écrire le plan indiqué par le sous-agent. Il lit la vue éditoriale et obtient les mots autour de chaque coupe avec `shorty.py campaign words CHEMIN_REQUEST --start S --end E`. Pour `captions_requested`, utilise le prompt du directeur de sous-titres avancés. Relance ensuite la même opération avec le profil et l’identifiant seuls. Shorty retrouve les sources et le quota, réutilise les rendus valides, puis vérifie les exports attendus. Un lot sous le quota retourne `incomplete`. Pour ajouter des sources au lot, redonne les sources précédentes dans le même ordre, puis ajoute les nouvelles.

La réponse structurée indique le nombre de clips prêts, les chemins absolus des MP4 validés dans `exports` et les actions éditoriales attendues. Les détails sont dans `output/<lot>/.campaign.log`.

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

Quand l’appel retourne un identifiant de cellule, attends cette même cellule avec `functions.wait`, par fenêtres de 60 secondes maximum. Si la fenêtre expire, continue d’attendre la cellule. Le code dans la cellule gère lui-même les attentes du processus. Les arguments de la commande et les autorisations éventuelles suivent les règles habituelles de l’environnement.

- `awaiting_decisions` indique une demande de curation ou de sous-titres. Traite la demande dans `sources`, puis reprends le même lot.
- `failed` indique un blocage. Lis l’étape et le message dans `sources`, puis le journal si nécessaire.
- `incomplete` indique que les exports validés sont sous le quota. Cherche de nouveaux passages ou ajoute une source autorisée.
- `completed` indique que le quota est atteint. Livre les MP4 indiqués dans `exports`.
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
| Sélection, plateformes et conditions éditoriales | `rules` pour les règles utiles qui n’ont pas de champ dédié, notamment sujets autorisés, angle, exemples et musique demandée |

Utilise [le profil DannyGrubs](campaigns/danny_grubs.json) comme exemple de structure. Les règles de la campagne courante viennent de son propre brief.

### Acquérir une vidéo à partir d’une URL

~~~powershell
$shortyPython = '.\.venv\Scripts\python.exe'
$shortyUrl = 'https://www.youtube.com/watch?v=ID'
$shortyDownload = & $shortyPython shorty.py download $shortyUrl --quality 720 --json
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
- Avec une campagne, reprends son genre ou passe `--genre podcast`, `entertainment`, `tv_show` ou `talk_show` si le contenu le justifie. `auto` convient si le registre varie. Le plafond par défaut est de 30 s en podcast et de 60 s en divertissement, TV, talk-show et auto. Les bornes du profil et `--min-duration` / `--max-duration` déterminent la requête effective.
- Whisper transcrit localement sur la chronologie source. Utilise `--prompt` pour les noms ou termes rares et `--lang` si la langue est connue. `--use-yt-subs` est un choix explicite pour réutiliser une piste JSON3 adaptée. Le cache local dans `temp/` évite de refaire l’ASR sur la même source avec les mêmes réglages.
- Si un plan approuvé existe déjà pour cette source et ces contraintes, valide-le et saute directement au rendu ou à la reprise du clip demandé. Conserve le plan et son transcript ensemble. Utilise `curate VIDEO --transcript TRANSCRIPT` pour préparer un pack à partir d’une transcription locale choisie. `auto VIDEO` prépare également un pack.

### 2. Déléguer la sélection éditoriale

Confie au [sous-agent shortform-curator](docs/agents/shortform-curator.md) le prompt, la vue complète, le transcript, la requête et le [skill Kallaway](.agents/skills/kallaway-shortform/SKILL.md). Sol en effort moyen convient à une sélection ordinaire. L’agent lit la source dans l’ordre, vérifie les finalistes à l’image et à l’écoute, puis livre `plan.json` à la destination prévue. Le nombre est une cible. Garde les extraits qui ont une entrée autonome et une chute entière.

Pour le divertissement et les scènes où l’image donne le sens, prépare les planches avec `curation-frames REQUEST`. La commande retourne le chemin de `context.md` et les images sont dans le même dossier. Demande à Luna en effort faible de décrire les actions horodatées. Enregistre ses observations dans `observations.md` à côté du contexte. Pour chaque finaliste, relance `curation-frames REQUEST --start SECONDES --end SECONDES` et vérifie l’action et la parole avant et après les coupes. Le curateur décide du passage et du titre à partir de ces indices. Une scène développée tient souvent en 30 à 50 s, ou jusqu’à 60 s si elle continue de progresser vers le résultat. `title_duration` permet de retirer un titre temporaire au moment choisi.

### 3. Valider et corriger le plan

~~~powershell
& $shortyPython shorty.py curate-check $shortyPlan --video $shortySource @shortyCampaignArgs --fix
~~~

`--fix` règle les métadonnées et les ajustements de mots pris en charge. Si le plan est refusé ou si le score est inférieur à 80, transmets les diagnostics précis au curateur, puis valide sa correction. Utilise `--json` pour lire les codes. Le score signale des passages à revoir. Une pause dans les mots transcrits peut correspondre à une action utile à l’image. Le bon passage, la réaction complète et la parole aux bornes se vérifient sur la source.

### 4. Préparer les sous-titres si le style le demande

- Avec un style simple, le rendu génère les sous-titres à partir des mots horodatés. `templates` liste les styles et `formats` les modes. Sans profil, les réglages du moteur sont accessibles avec `batch --help`.
- Pour une composition contrôlée en Editorial, Cinétique ou Motion, exécute `prepare-captions PLAN --style editorial|kinetic|motion` en choisissant une seule valeur. Le pack `captions_handoff/` contient le prompt, la charte et les mots en temps relatif au clip. Délègue au [sous-agent shorty-editorial-director](docs/agents/shorty-editorial-director.md), ajoute la référence `editorial_plan` à chaque clip concerné et valide avec `curate-check ... --require-editorial`. Si la coupe change, régénère le plan de sous-titres correspondant.
- `--source-captions complement` complète les passages sans incrustation détectée. C’est le mode par défaut, sauf préférence du profil. `preserve` conserve les incrustations détectées sur l’extrait. `detect-subs VIDEO` aide au diagnostic. Utilise `--no-subs` sur demande et `--force-subs` uniquement après avoir vérifié l’image.

### 5. Rendre les clips dans un dossier identifié

~~~powershell
$shortyOutput = Join-Path 'output' ([IO.Path]::GetFileNameWithoutExtension($shortySource))
& $shortyPython shorty.py batch $shortySource --clips $shortyPlan @shortyCampaignArgs --out-dir $shortyOutput --skip-existing
if ($LASTEXITCODE -ne 0) { throw 'Rendu Shorty incomplet. Lire le diagnostic du lot.' }
~~~

- Pour tester un style ou comparer des variantes, utilise un dossier dédié dans `experiments/previews/`. `render` et `render-editorial` servent aux essais techniques sur un passage connu. Le rendu de production passe par `batch` avec le plan validé.
- `--clip-index 1 --clip-index 5` ne reprend que les passages demandés. `--skip-existing` réutilise les exports dont le manifeste correspond à la source, au plan et aux options. Si l’encodeur matériel échoue, le moteur peut basculer sur le CPU. `--encoder cpu` permet de le choisir explicitement.
- Le cadrage automatique suit le visage principal quand il est seul. Si plusieurs personnes participent, ou si aucun visage n’est visible, Shorty centre la composition source dans le format de sortie avec des bandes noires. Les plans approuvés gardent leurs repères. Pour un podcast à une voix, `--podcast-sfx` ajoute sur demande un déclencheur photo et jusqu’à trois passages de clavier calés sur le texte. Le moteur mixe ces effets sous la voix.
- `card` place une carte carrée dans le 9:16 avec bandes vierges. `crop_card_title` réserve une bande pour le titre. [formats_spec.json](formats_spec.json) fait foi pour la compatibilité du cadrage, des titres et des sous-titres.

### 6. Auditer, reprendre et livrer

~~~powershell
& $shortyPython shorty.py qa $shortyOutput @shortyCampaignArgs --contact-sheets
~~~

Contrôle l’intégrité et la présence des MP4, leurs dimensions, l’audio, les légendes et les exigences campagne. Écoute un export et utilise les planches pour vérifier le début, la chute, le cadrage et la lisibilité. Si le défaut est local, rejoue `batch --clip-index` pour le clip touché, puis relance `qa`. Si le défaut vient de la sélection, retourne au curateur. Pour un lot long, enchaîne les étapes selon leurs codes de retour et consulte le journal à la fin ou sur erreur.

Remets les **MP4 existants**, leurs titres et durées, le dossier audité et `POSTS.md` si les légendes sont utiles. Indique les clips écartés ou les éléments de campagne encore manquants. La demande de clips couvre la préparation locale. La programmation et la publication se font sur demande distincte.

## Trouver l’outil adapté

| Besoin | Commande ou emplacement |
|---|---|
| Vérifier Python, FFmpeg, l’accélération et les modèles locaux | `shorty.py info` et [README](README.md) |
| Retrouver des fichiers ou une campagne | `shorty.py list --json`, `campaign list`, `campaign show ID` |
| Télécharger ou transcrire seul | `shorty.py download URL` ou `shorty.py transcribe VIDEO` |
| Comprendre un clip ou une alerte de montage | `shorty.py inspect VIDEO`, `qa --contact-sheets` et le manifeste dans `.manifests/` |
| Adapter le format ou les sous-titres | `shorty.py formats`, `templates`, [styles/](styles/) et `formats_spec.json` |
| Vérifier la censure ou recréer des légendes | `shorty.py bleep VIDEO`, `shorty.py captions CIBLE` et `--help` de chaque commande |
| Revoir la source et les exports localement | `shorty.py podcast-studio`, [galerie locale](http://127.0.0.1:8765/gallery) et onglet Shorty des builds Overclip qui l’intègrent |
| Lire les contrats et résoudre un blocage | [Architecture](docs/ARCHITECTURE.md) et [Dépannage](TROUBLESHOOTING.md) |

Consulte `shorty.py --help` pour l’inventaire et `shorty.py COMMANDE --help` pour les options. Les MP4 de production sont dans `output/`, les essais dans `experiments/previews/` et les plans dans `campaigns/curation/`. Les polices, sons et visuels résident dans `assets/`. Les modèles locaux sont dans `models/`.
