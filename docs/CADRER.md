# Cadrer un clip

Shorty cadre seul. Cette fiche sert quand on veut autre chose, ou pour un stream.

## Ce que fait Shorty

Le cadre va sur la personne qui parle, reconnue par sa voix et son visage. Si personne ne parle, il reste au centre de la source, sauf si le centre est vide ou si quelqu'un de plus proche est sur un côté. Les personnes privilégiées passent avant les autres, voir le [runbook](../RUNBOOK.md#montrer-dabord-certaines-personnes). Il n'y a jamais d'écran partagé ni de bandes noires sans demande.

| Demande | Réglage |
|---|---|
| Garder toute l'image (cuisine, produit) | `"framing_focus": "scene"` dans le profil |
| Écran partagé entre deux personnes | `--duo-mode split` |
| Jeu en direct avec webcam | zones mesurées, ci-dessous |
| Vidéo horizontale entière, bords arrondis sur fond noir | `--mode window_16x9` |
| Une forme (cercle, pellicule, serrure…) | `--mode window_…`, liste avec `shorty.py formats` |
| Carte carrée, avec ou sans bandeau de titre | `--mode crop_card_title` ou `card` |

## Corriger un passage d'un clip fini

`clip board CLIP` numérote les plans et dessine le cadre. Puis `clip edit CLIP --reframe 'PASSAGE RÉGLAGES'`, qui se répète :

- `'#7 x=0.66'` centre le plan 7 sur ce point, de 0 à gauche à 1 à droite. `y` et `zoom` serrent sur un visage.
- `'6-9 move=0.1'` décale le cadre de 6 à 9 s, en gardant le suivi.
- `'w12-w20 frame=split x=0.3 second_x=0.7'` montre deux personnes, `frame=wide` toute l'image, `frame=auto` rend le choix à Shorty.
- `'6-9 shape=1:1'` change la forme : `full`, `4:5`, `1:1`, `4:3`, `16:9`.

## Mesurer des zones, pour un stream

Extraire quelques images de chaque extrait, mesurer la zone du jeu et celle de la webcam, puis écrire un fichier à côté du plan, par exemple `edit_1.json`, et le citer dans le clip : `"edit_plan": "edit_1.json"`.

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

