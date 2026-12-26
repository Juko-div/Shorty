---
name: shorty-habillage
description: Habiller un clip Shorty - choisir le style de sous-titres animés, placer les effets sonores, régler couleur et lumière, changer de cadre un moment. À utiliser quand on demande des sous-titres stylés, des SFX, une LUT, ou de rendre un clip plus dynamique.
---

# Habiller un clip

Tout se demande dans le plan du clip (voir le RUNBOOK, « Sous-titres animés, sons, couleur et cadres »), puis se corrige avec `clip edit`. Lister ce qui existe avec `shorty.py effects captions.animated` et `shorty.py sounds`. Ne pas travailler de mémoire.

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
- `duo` : deux mots sur une seule ligne, un mot long seul, sans effet ni accent. À prendre pour un écran partagé visage et jeu, avec `"position": 0.54` quand le jeu est en bas.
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
