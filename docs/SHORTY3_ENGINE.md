# Moteur de projet local

Le contrat expérimental est `shorty.project/v1`. Les commandes `shorty.py project` retournent du JSON `shorty.api/v1`. Les anciens parcours restent disponibles. Les chemins de média sont résolus relativement au fichier projet. Les intervalles sont en secondes et leur fin est exclue.

## Coupe et titre depuis la CLI et Python

**Vérifié sur coupe synthétique avec son, titre et historique.** Les deux exemples sont des alternatives. Utiliser un nouveau nom de projet, une source locale d’au moins 45 secondes et des destinations libres.

```powershell
$py = "./.venv/Scripts/python.exe"
& $py shorty.py project from-clip coupe.json input/interview.mp4 --start 15 --end 45 --title "Le déclic" --title-duration 3
& $py shorty.py project render coupe.json --output coupe-v1.mp4
& $py shorty.py project update-title coupe.json --target title --revision 0 --text "Le premier déclic" --duration 5
& $py shorty.py project render coupe.json --output coupe-v2.mp4
& $py shorty.py project restore coupe.json 0 --revision 1
```

Pour automatiser ce parcours, contrôler le code de sortie de chaque commande. Utiliser la révision reçue dans la réponse JSON. Les valeurs 0 et 1 supposent un projet neuf et une seule modification effective. Après un conflit, relire le projet. La restauration concerne le document entier et écrit une nouvelle révision. Les fichiers exportés restent indépendants.

```python
from tools.shorty_sdk import LocalProject

local = LocalProject("coupe.json")
cut = local.from_source("input/interview.mp4", 15, 45)
draft = cut.with_title("title", "Le déclic", duration=3)
local.create(draft)
local.export("coupe-v1.mp4")

# Dans une autre session, réimporter LocalProject.
local = LocalProject("coupe.json")
current = local.open()
edited = local.update_title(
    "title", revision=current.revision, text="Le premier déclic", duration=5
)
local.export("coupe-v2.mp4")
local.restore(current.revision, revision=edited.revision)
```

### Responsabilités et limites

- Le SDK résout le chemin local, relève la présence du son et identifie le média par empreinte. Les bornes 15 et 45 sont en temps source. La coupe commence à zéro sur la timeline et dure 30 secondes. Les mots facultatifs de `from_source(..., words=...)` sont en temps source et ne créent aucune incrustation.
- `Project.from_clip`, `with_title` et `update_title` travaillent en mémoire. Une modification produit un autre projet à la même révision. `to_document()` renvoie une copie du document. Le stockage et le rendu relèvent de `LocalProject`. Seul un changement enregistré incrémente la révision lors de la mise à jour du titre.
- La CLI crée un titre facultatif identifié par `title`, dès la première image, pendant trois secondes au plus par défaut. En Python, `start` se mesure à partir du début du montage. Choisir une durée positive qui ne dépasse pas la fin vidéo. Un identifiant ambigu ou une modification de durée sur un titre animé, fondu ou extrait d’une fenêtre est refusé. Conserver les opérations v1 pour ces cas.
- La création du JSON nécessite un volume acceptant les liens physiques. Un JSON existant ou un historique homonyme contenant des instantanés bloque cette création. Les projets créés avec `from_source` référencent le chemin absolu de la source. Conserver ce fichier et le dossier d’historique associé au JSON.
- Le rendu utilise la composition v1 et son style de texte par défaut. Ni recadrage automatique du locuteur, ni habillage de campagne, ni garantie de mise en page des titres longs. Vérifier la lisibilité et les marges avant diffusion. MCP expose `update-title` pour modifier le texte ou la durée sur une révision donnée. La création depuis une source reste en CLI ou en Python.

## Reprendre une coupe de campagne dans un projet

**État** — Import strict vérifié sur une fixture à métadonnées simulées. Un brouillon réel de campagne a été rouvert et exporté. La commande est volontaire et vise une seule sélection approuvée, conservée sur la machine. Le chemin de production des campagnes reste disponible.

```powershell
$py = "./.venv/Scripts/python.exe"
& $py shorty.py batch input/interview.mp4 --campaign PROFIL --clips plan.json --clip-index 1 --save-project coupe.json --json
```

Utiliser le même média, le même profil et les mêmes options que pour le lot, avec un nom de projet neuf. Le numéro commence à 1. La préparation repart du plan approuvé et des réglages actuels. Elle ne lit pas les décisions d’un ancien MP4. Un profil modifié peut donc donner une coupe différente.

Le projet conserve les bornes approuvées et les bornes issues de la préparation. Par exemple, le témoin de campagne déjà documenté se terminait à 9,79 s après ajustement d’une fin proposée à 10,04 s. L’import avec `--framing-focus scene` a retrouvé la plage 2,22 à 9,79 s sur le même témoin. Cette option demande expressément la scène entière. Elle ne rejoue pas le choix automatique du cadre.

- Par défaut, tout écart identifié bloque l’écriture. Le cas visé est une coupe verticale native en 1080 × 1920 à cadence entière, avec audio, sans rotation, habillage ni effets. `ready` et `decisions_only` indiquent un projet créé, sans engagement sur l’identité des images ou du mixage, ni validation de livraison.
- Ajouter `--allow-draft` pour autoriser un brouillon si le passage reste simple. Lire `campaign_import.differences` avant utilisation. Un titre actif devient un texte statique modifiable avec la cible `title`. Les mots sont conservés sans incrustation par défaut. Avec `--allow-draft --project-subtitles`, une piste modifiable est créée dès la révision zéro si les sous-titres sont activés et les mots exploitables. Une correction locale de minutage non reprise provoque un refus. Le regroupement, les incrustations déjà dans la source et les styles de campagne demandent un contrôle. Le son d’origine garde ses fondus de coupe sur une piste séparée. Attention, les traitements de volume, la censure audio et les bruitages demandés peuvent manquer. Ne pas publier ce brouillon.
- La commande refuse les révisions duo, les montages complexes, les sources muettes, les références externes non prises en charge et les cadrages qui nécessiteraient une vidéo d’analyse. Conserver alors la commande de campagne habituelle. `project import-selection` garde son rôle d’import des bornes initiales.
- Le projet enregistre l’origine, les réglages retenus et les écarts au moment de la conversion. Ces informations historiques ne sont pas actualisées quand on modifie le titre. Aucun MP4 n’est demandé par cette commande. Le projet dépend encore des fichiers locaux.

## Cadrage modifiable

**Statut** — Trajectoires, changements de vue et restauration vérifiés sur source synthétique. Un aperçu réel a été contrôlé sur cinq secondes. Le suivi représente des positions, sans identification des personnes. Utiliser une copie avec un plan continu, caméra fixe, deux personnes assises et séparées pour le duo. Le pipeline historique de campagne reste disponible. La nouvelle opération ne convertit pas automatiquement une révision duo de campagne.

Le suivi est attaché à la vidéo identifiée par `cut` par défaut. Pour une autre vidéo du montage, passer son identifiant explicite avec `--target`. Les secondes sont relatives au début de cette vidéo dans le montage. La fin de chaque intervalle est exclue. Sans bornes, la modification porte sur toute la coupe.

Exemple pour une coupe de plus de 12 secondes, projet neuf en sortie verticale. Adapter les révisions aux réponses reçues. Le changement à la seconde 5 affiche la personne de gauche seule. Le duo revient à la seconde 9.

```powershell
$py = "./.venv/Scripts/python.exe"
& $py shorty.py project framing track coupe.json --mode duo --revision 0
& $py shorty.py project framing layout coupe.json --mode left --start 5 --end 9 --revision 1
& $py shorty.py project framing lock coupe.json --subject right --start 10 --end 12 --x 0.74 --y 0.38 --revision 2
& $py shorty.py project framing list coupe.json
```

- `track --mode solo` suit un visage. En présence de plusieurs personnes, le premier choix privilégie le visage le plus grand. Pour alterner entre deux interlocuteurs, commencer par `track --mode duo`. Une nouvelle analyse d’un suivi existant exige `--replace` et remplace aussi les choix manuels de ce cadrage.
- `layout` choisit `duo`, `left` ou `right` sur une analyse duo. Le changement est une coupe franche programmée. La voix ne commande pas l’alternance. La personne de gauche est en haut du duo, celle de droite en bas. Les deux vues sont jointives.
- `lock` fixe le point à suivre en coordonnées de la source, de 0 à 1 de gauche à droite et de haut en bas. Préciser `--subject solo`, `left` ou `right`. `unlock` avec le même sujet et la même plage reprend la trajectoire automatique. Les bords de l’image limitent le déplacement possible.
- `list` renvoie les plages, les corrections, le nombre de points et les échantillons sans détection retenue. Les absences de détection appellent une vérification visuelle.
- Pour placer une piste de sous-titres existante à la jonction sans bande, utiliser `project subtitles style coupe.json --position center --outline 4 --revision N`. Cette position reste celle de la piste entière, y compris durant un passage en solo. Le cadrage ne modifie pas la piste de texte.
- `project framing restore coupe.json 1 --revision N` restaure le cadrage de la version 1 sur la coupe actuelle. La source et les bornes doivent correspondre. Une révision sans suivi permet de retirer le cadrage. Les fichiers déjà exportés sont indépendants.

En Python, sur un projet neuf contenant déjà une vidéo `cut` et une piste de sous-titres, utiliser la révision retournée à chaque étape.

```python
from tools.shorty_sdk import LocalProject

local = LocalProject("coupe.json")
before = local.open()
duo = local.track_faces(revision=before.revision, duo=True)
solo = local.edit_framing(revision=duo.revision, start=5, end=9, mode="left")
styled = local.style_subtitles(revision=solo.revision, position="center", outline=4)
local.restore_framing(duo.revision, revision=styled.revision)
```

**Limites** — Le suivi repose sur la position des visages dans le plan, sans reconnaissance de l’identité. Les changements de place ou de caméra, un invité de passage et les occultations prolongées peuvent fausser la sélection. Une source déjà au ratio de sortie offre peu de latitude de déplacement en solo. Les sources avec rotation signalée et les mouvements de calque combinés au suivi ne sont pas pris en charge. Les vues ne corrigent pas automatiquement une collision entre le texte et un visage.

Le type `framed_video` conserve les champs vidéo et ajoute une décision de cadrage versionnée. Les anciens lecteurs refusent ce type au lieu d’ignorer le suivi. Le cache de scènes est contourné pour les projets suivis. Les corrections locales et les dispositions réutilisent les trajectoires sans nouvelle détection. L’export complet reste nécessaire.

## Sous-titres modifiables

La piste de sous-titres appartient au projet. Ses corrections n’altèrent ni les mots source ni la légende de publication. Elle est superposée après la composition vidéo, sans bande réservée au texte. Un export vidéo reste nécessaire pour produire un nouveau MP4. Rendu, masquage, restauration et reprise du fondu en milieu de phrase sont vérifiés sur coupe synthétique. Le regroupement des mots reste à relire sur chaque vidéo réelle.

### Reprendre une coupe

Pour une coupe importée contenant des mots horodatés, commencer par créer la piste. Pour un projet qui en possède déjà une, commencer par la consulter. Exemple depuis la racine du dépôt, en supposant une révision initiale 0 et un premier élément identifié par `sub-1`.

```powershell
$py = "./.venv/Scripts/python.exe"
& $py shorty.py project subtitles generate coupe.json --revision 0
& $py shorty.py project subtitles list coupe.json --limit 5
& $py shorty.py project subtitles edit coupe.json --target sub-1 --text "Le vrai déclic" --revision 1
& $py shorty.py project subtitles style coupe.json --preset bold --position center --animation pop --color "#FFFFFF" --outline-color "#111111" --outline 4 --revision 2
& $py shorty.py project subtitles restore coupe.json 1 --revision 3
```

Lire la réponse de chaque commande avant la suivante. Remplacer les identifiants et les révisions par les valeurs reçues. Une modification sans effet peut laisser le numéro inchangé. Une révision obsolète impose de relire le projet. La dernière ligne remet uniquement les sous-titres de la révision 1. Pour retrouver tout le montage, utiliser la commande distincte `project restore`.

- **Synchronisation** — `edit` accepte `--start` et `--end` en secondes depuis le début du montage. La fin est exclue. Éviter les chevauchements. Pour redécouper plusieurs phrases en une fois, préparer une liste complète puis la remplacer.
- **Présentation** — `style` règle l’ensemble de la piste. Préréglages `simple` et `bold`, positions `top`, `center`, `bottom`, animations `none`, `fade`, `pop`. Police par nom de famille installé avec `--font`, taille avec `--size`. Couleurs entre guillemets au format `#RRGGBB`. Une police absente peut être remplacée au rendu.
- **Visibilité** — `hide` et `show` requièrent le projet et `--revision`. Les phrases restent enregistrées.
- **Sans transcription intégrée** — Une coupe créée avec `project from-clip` sans mots peut recevoir une liste préparée. Utiliser `project subtitles replace coupe.json phrases.json --revision 0` avec un fichier UTF-8 de la forme suivante.

```json
[
  {"id":"intro","start":0.2,"end":1.8,"text":"Le vrai déclic"},
  {"id":"suite","start":1.9,"end":3.5,"text":"est venu plus tard."}
]
```

Le fichier décrit la piste entière. Une fois importé, le projet contient son propre texte. Les effets des modèles de campagne et les fichiers ASS ne sont pas importés automatiquement. Les versions antérieures à cette extension peuvent refuser les projets contenant des éléments `subtitle`.

### Pilotage Python et historique

```python
from tools.shorty_sdk import LocalProject

local = LocalProject("coupe.json")
base = local.open()
subtitled = local.generate_subtitles(revision=base.revision)
page = local.list_subtitles(limit=5)
cue = page["items"][0]
edited = local.update_subtitle(cue["id"], text="Le vrai déclic", revision=subtitled.revision)
styled = local.style_subtitles(revision=edited.revision, position="center", animation="fade")
local.restore_subtitles(subtitled.revision, revision=styled.revision)
```

La génération regroupe les mots déjà disponibles. Elle conserve une piste existante pour ne pas effacer les retouches. Pour reprendre entièrement la segmentation, utiliser `replace`. La consultation renvoie la révision, les phrases, le style et `next_offset`. Une restauration depuis une version antérieure à la création de la piste la retire. Les instants restaurés doivent rester compatibles avec la durée actuelle.

Une seule piste est prise en charge. Le préréglage règle la graisse, la taille et le contour. Les réglages explicites de taille et de contour ont priorité. Le rendu ASS arrondit les instants au centième de seconde. Une phrase trop brève peut disparaître. Contrôler notamment les textes longs et les collisions avec les visages. Le positionnement est manuel. Le cache de scènes est écarté en présence de la piste, y compris masquée.

## Corrections ciblées avec un agent

Commencer par `inspect` sur une courte fenêtre ou `subtitles-list` avec `offset` et `limit`. Conserver la révision reçue. `update-title` accepte la cible et le nouveau texte, la nouvelle durée ou les deux. Les commandes `subtitles-generate`, `subtitles-edit`, `subtitles-style`, `subtitles-hide`, `subtitles-show` et `subtitles-restore` utilisent les mêmes opérations Python que la CLI. La dernière ne restaure que les sous-titres. Après un conflit, relire la zone avant de préparer une nouvelle correction.

## Exemple de document v1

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

Les types sont `video`, `framed_video`, `audio`, `image`, `shape`, `text` et `subtitle`. Les éléments `subtitle` appartiennent à la piste dédiée `subtitles`, superposée en dernier. Les champs `fade_in` et `fade_out` définissent en secondes les fondus image et audio ; le chevauchement se règle avec `start`. Les calques image et texte acceptent `move: {x, y, duration}` pour une interpolation linéaire vers une position finale. Les aperçus conservent la phase des fondus et mouvements. Les éléments audio indépendants utilisent `media`, `source_start`, `start`, `duration` et `volume`. Les formes acceptent `x`, `y`, `width`, `height` et `color`; les images acceptent `x`, `y`, `width` et `height` (dimensions natives par défaut). Les pistes et éléments sont superposés dans l’ordre fourni. Une vidéo inclut son audio seulement avec `audio: true`; utiliser une piste audio indépendante pour décaler son entrée. Les dimensions sont des entiers pairs. `encoder` accepte `cpu`, `qsv` ou `auto` : un échec matériel entraîne un nouvel essai logiciel.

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

`project start projet.json --output film.mp4` démarre une tâche détachée et retourne le chemin JSON de la tâche. `project status CHEMIN`, `cancel CHEMIN` et `resume CHEMIN` permettent de la suivre. Une demande identique retrouve la tâche existante. La reprise après annulation relance l’encodage et peut réutiliser les scènes admissibles déjà validées si le cache est activé. Après arrêt brutal, un fichier `.partial` empêche la reprise : vérifier que son processus FFmpeg est arrêté avant de le retirer. Les tâches ne sont pas un système de files garantissant l'exécution après redémarrage.

MCP local : exécuter `python -B -m tools.shorty3_mcp` avec le répertoire du dépôt actif comme cwd. Les réponses et journaux de protocole restent sur stdout en JSON-RPC, consulter tools/list pour les opérations exposées. Les outils inspect et set-text partagent le service Python avec la CLI. La commande project import-selection reste accessible par la CLI et le SDK. Les modèles de transcription doivent être présents localement. `SHORTY_ALLOW_CLOUD=1` active explicitement les services distants historiques et peut entraîner des frais; ne pas le définir pour une exécution sans dépense.

Limites : les fondus et mouvements sont linéaires ; aucun masque ou courbe personnalisée. Le cache du rendu final est facultatif via `output.scene_cache=true`. Le [découpage](../tools/shorty3_cache.py#L16) exige notamment des scènes contiguës alignées sur les images et les millisecondes, sans élément traversant une frontière. En cas d’incompatibilité, le moteur utilise le rendu direct. Les titres sont rasterisés localement. La synchronisation des flux à timestamps initiaux différents et la consommation sur de longs montages multipistes demandent une validation supplémentaire. Les décisions éditoriales, la voix de synthèse et la vérification humaine restent externes au moteur.

## Repères pour les révisions

Consulter [les exemples et mesures](ENGINE_MIGRATION.md), [la feuille de route](ROADMAP.md) et [le tableau de bord](README.md). La commande set-text ne change que le texte. La modification ciblée de durée reste à développer.
