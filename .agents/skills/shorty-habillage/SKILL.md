---
name: shorty-habillage
description: Habiller un clip Shorty - choisir le style de sous-titres animés, placer les effets sonores, régler couleur et lumière, changer de cadre un moment. À utiliser quand on demande des sous-titres stylés, des SFX, une LUT, ou de rendre un clip plus dynamique.
---

# Habiller un clip

Tout se demande dans le plan du clip (voir « Écrire la demande », en bas), puis se corrige avec `clip edit`. Lister ce qui existe avec `shorty.py effects captions.animated` et `shorty.py sounds`. Ne pas travailler de mémoire.

## 1. Lire le texte avant de décorer

Repérer dans la transcription, avec leurs secondes : l'accroche (3 premières secondes), deux à quatre mots forts, les bascules de l'histoire, la chute. Un mot fort porte le sens : un chiffre, un nom, un retournement. Pas plus d'un par phrase.

## 2. Sous-titres

- Choisir selon la place libre autour de la personne :

| Image | Styles |
|---|---|
| La personne remplit le cadre | `net`, `kinetic`, `editorial`, `rebond`, `pastille`, `impact` : ils évitent le visage |
| Vide au-dessus ou sur un côté | `motion`, `spatial`, `cinema`, `escalier` : ils cherchent une place hors de la personne, sinon hors du visage |

- Laisser `position` vide : Shorty regarde l'image et place le bloc. Une valeur écrite est respectée, même sur un visage.
- `motion`, `kinetic`, `editorial` et `spatial` composent eux-mêmes leurs scènes : tailles, retours à la ligne et mots forts. `strong` ajoute les tiens. `motion` peut couvrir l'image d'une carte rouge.
- `duo` est le style habituel : deux mots sur une ligne, un mot long seul, sur une grande ombre douce. Prendre un autre style seulement sur demande. En écran partagé avec un jeu en bas, `"position": 0.54`.
- `background` change ce qu'il y a derrière les mots : `shadow`, `box` ou `none`.
- `net`, `cinema`, `escalier`, `impact`, `rebond` et `pastille` : deux mots par ligne, trois au plus, un seul accent.
- Le bloc évite aussi le titre, le logo, les fonds blancs et le bord d'une image large entre deux bandes noires.

## 3. Sons

Commencer par `"sfx": "auto"`. Shorty pose un glitch à l'ouverture, une montée vers le premier événement, des clics sur les mots de la première phrase, un son à chaque changement de plan, un coup grave rare, puis un retour des clics.

Écouter, puis corriger. À respecter :

- le moment utile du son tombe sur le mot ou la coupe, pas le début du fichier ;
- jamais des clics tout du long : ils ouvrent, s'arrêtent, reviennent une fois ;
- deux changements de plan qui se suivent n'ont pas le même son ;
- le son reste sous la voix. Trop présent : baisser `volume` de 3 à 6 dB.

## 4. Lumière et couleur

`"color": {"lut": "…", "lut_strength": 0.7, "tone": "auto"}`. `tone` adoucit les blancs et assombrit un peu pour que le crème ressorte. Vérifier une image : la peau reste naturelle, les noirs gardent du détail. Trop sombre : baisser `darken` de 0,1.

## 5. Cadres

Une à trois secondes, sur une bascule. Deux ou trois par clip au plus.

## 6. Vérifier avant de montrer

1. Une planche d'images : aucun mot sur un visage, aucun texte coupé, lecture immédiate.
2. `clip preview CLIP --excerpt DEBUT DUREE` sur l'accroche et sur une bascule.
3. Dire ce qui n'a pas été écouté ou regardé.

## 7. Écrire la demande

Rien n'est ajouté sans demande. Dans le clip du plan :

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
- Sur un clip déjà rendu, les mêmes effets sont `audio.sfx`, `image.color`, `image.lut` et `image.tone`.

## 8. Ouvertures

Facultatives, dans le plan : `"intro": "flash", "intro_sound": true, "text_sfx": "none"`.

- `--intro flash` illumine les silhouettes après recadrage pendant 0,6 s avec un halo, des variations irrégulières et de brefs décalages horizontaux, avec Glitch.MP3. Si le masque est incertain ou le modèle indisponible, les deux sont omis. Vérifier les contours, notamment en duo et sur les fonds floutés.
- `--intro pixel` révèle l’image en neuf paliers sur 0,72 s avec un son de synthèse progressif (pixel_resolve.wav). Éviter si un texte intégré à la source doit se lire immédiatement. Les titres ajoutés par Shorty restent nets.
- `--no-intro-sound` coupe le bruitage, `--intro none` désactive l’ouverture.
- `--text-sfx keyboard` accompagne le titre ou les sous-titres ajoutés par Shorty. Deux accents maximum, espacés de quatre secondes minimum. Le son de l’ouverture est prioritaire pendant toute la transition. Alternatives disponibles avec `click`, `pop`, `tick`. Les options actives remplacent le préréglage `--podcast-sfx` pour éviter les doublons.

Les sons viennent en partie du pack [Interface Sounds](https://kenney.nl/assets/interface-sounds) de Kenney, [licence CC0](../../../assets/audio/kenney/LICENSE.txt). Le flash utilise [MODNet](https://huggingface.co/Xenova/modnet/blob/main/onnx/model.onnx), dans `models/modnet.onnx` (SHA256 07c308cf0fc7e6e8b2065a12ed7fc07e1de8febb7dc7839d7b7f15dd66584df9). Sans ce fichier, les contours sont moins fins.
