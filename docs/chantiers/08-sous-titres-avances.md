# Chantier 8 · Sous-titres avancés et effets de texte

Validée par l'utilisateur le : 24 décembre 2026, avec les trois ajouts ci-dessous et le choix A.

En pause depuis le 26 décembre 2026, à la demande de l'utilisateur, pour le [chantier 15](15-publication.md).

## But

De nouveaux sous-titres animés, dignes des meilleurs clips, que l'IA peut choisir et régler : position, taille, couleurs, mots mis en valeur. Ajouter un style doit demander un seul fichier.

## État de départ

Mesuré le 23 décembre 2026 sur un extrait de 3 s de la campagne Caylus, un essai chacun.

- 48 noms de styles. Les 37 simples n'en font que 20 distincts, les 11 avancés forment 4 familles : Spatial, Editorial, Kinetic, Motion.
- Pas de lueur, de dégradé ni de texte derrière la personne.
- La hauteur vient du style. Le texte peut couvrir un visage ou se perdre sur un fond clair.
- Un aperçu prend 3 à 6 s avec un style simple, 14 à 31 s avec un avancé.
- Un nouveau style avancé touche environ dix endroits du code. Voir la [critique](../archives/CRITIQUE_DECEMBRE_2026.md).

## Périmètre

| Étape | Contenu |
|---|---|
| 1 · Socle | Un style par fichier. Il déclare comment grouper les mots, les placer, les animer et les dessiner. Le reste est commun. Rendu en une seule passe |
| 2 · Réglages | Position, taille, couleurs, mots mis en valeur, contour ou fond, modifiables avec `clip edit` et dans le plan d'un clip |
| 3 · Placement sûr | Le texte évite les visages, le logo, le titre et les zones couvertes par TikTok, Reels et Shorts. Le contour ou le fond se renforce si l'image dessous est trop claire |
| 4 · Nouveaux styles | Les propositions ci-dessous, montrées sur une vraie vidéo. Seuls ceux que l'utilisateur garde entrent dans Shorty |
| 5 · Effets de texte | Les mêmes animations servent au titre et à un mot isolé, choisi par l'IA |
| 6 · Tri | Les doublons disparaissent des listes. Leurs anciens noms marchent encore dans les campagnes existantes. Informations fausses de `templates` corrigées, police du style `simple` et trait d'union du titre réglés |

## Ajouts validés le 24 décembre 2026

1. **Deux niveaux.** Un style prêt à l'emploi, ou un style où l'IA dirige les mots. Les temps sont ancrés aux mots.
2. **Même système rapide que les styles simples** pour les nouveaux styles. Le dessin par Chrome, les SVG et les scènes libres sont reportés à la demande de l'utilisateur, le même jour. Voir [Plus tard](../PLUS_TARD.md).
3. **Style « Escalier » en priorité**, inspiré des vidéos de référence : grands mots en escalier qui passent du flou au net. Une image fixe est montrée à l'utilisateur avant toute animation.

Les fichiers en 16:9, 4:3 et 4:5 feront un petit chantier séparé, juste après celui-ci.

4. **Quinze cadres**, demandés par l'utilisateur en cours de chantier d'après une publication de @harrisonniap. L'image passe dans une forme posée sur un fond noir vertical. Un seul effet, `frame.window`, et un seul catalogue, `tools/engine/windows.py`. Les cadres sont dessinés par Shorty, aucun fichier du pack d'origine n'est utilisé. Un cadre dure tout le clip, ou seulement des moments ancrés aux mots : champ `windows` du plan, ou `frame.window` avec `clip edit`. Les sous-titres suivent le cadre, et l'auteur peut imposer la hauteur, la taille, `line` et `words`. Non vérifiés : campagne avec `framing_focus`, anciens styles de sous-titres dans ces cadres.

5. **Texte hors de la personne, sons et lumière**, demandés par l'utilisateur le 24 décembre 2026, à la voix, après étude de ses références Instagram. Cet ajout avance une partie des chantiers sur la couleur et les sons.
   - Shorty repère le visage et la silhouette dans l'image cadrée, puis place chaque groupe de mots. Chaque style dit ce qu'il évite : le visage ou toute la personne. La hauteur donnée par l'auteur est toujours respectée.
   - `"sfx": "auto"` place les sons selon des règles écrites en tête de `tools/decide/sound_design.py`. Le résultat est fait d'effets ordinaires, modifiables un par un.
   - `image.tone` calme une image trop claire pour que le texte crème `#EDDFD0`, mesuré sur la référence, ressorte.
   - `motion`, `kinetic`, `editorial` et `spatial` gardent leur nom et leurs compositions d'origine. Seul le dessin est refait dans le moteur. Exception demandée par l'utilisateur le 24 décembre 2026 : `kinetic` compose lui-même ses lignes. Les petits mots vont par deux, un mot long reste seul, et le pinceau va au mot qui porte le sens. Depuis le 26 décembre 2026, avec l'accord de l'utilisateur, ces quatre noms et leurs variantes utilisent ce dessin dans les campagnes, sans plan à écrire. Un plan de sous-titres déjà écrit garde l'ancien dessin. `net` reprend les sous-titres simples de la référence. Le champ `captions` du plan règle le style dès le premier rendu.
   - Le skill `.agents/skills/shorty-habillage` dit quoi choisir et comment vérifier.

## Styles proposés

| Style | Ce qu'on voit |
|---|---|
| Rebond | Le mot prononcé grossit et change de couleur, avec un léger rebond |
| Pastille | Un fond coloré glisse d'un mot à l'autre |
| Lueur | Texte lumineux, comme un néon, plus fort sur le mot clé |
| Impact | Un mot clé géant qui tape à l'écran, avec une courte secousse |
| Derrière | Un grand mot passe derrière la personne |
| Dégradé | Lettres épaisses en dégradé, avec relief |
| Cinéma | Lettres fines, apparition lente avec un flou |
| Machine | Lettre par lettre, avec un curseur |

Les vidéos déposées par l'utilisateur dans `input/references_sous_titres/` passent avant cette liste.

## Choix fait par l'utilisateur : A

Que faire des styles avancés actuels ?

| Choix | Effet |
|---|---|
| **A · Les garder tels quels, construire les nouveaux à côté** (conseillé) | Aucun clip existant ne change. Les nouveaux styles arrivent plus vite. Les anciens passent sur le socle plus tard, si besoin |
| B · Tout refaire sur le socle | Un seul système, mais bien plus long, et le rendu actuel de Kinetic, Editorial et Motion risque de changer |

## On ne touche pas

- Le rendu des styles actuels, sauf la police de `simple` et le trait d'union du titre, montrés avant et après.
- Couleur et LUT : chantier 9. Sons : chantier 10. B-roll et motion graphics : chantier 11.

## Preuve attendue

- [ ] Ajouter un style ne modifie aucun autre fichier du code. Vérifié avec un style d'essai.
- [ ] Chaque mot s'anime à une image près de sa voix, mesuré dans la vidéo.
- [ ] Sur trois vraies vidéos (visage, jeu avec webcam, fond clair), le texte ne couvre ni les yeux ni la bouche, et reste dans les zones sûres.
- [ ] Position, taille, couleurs et mot clé changés avec `clip edit`, sans refaire l'analyse.
- [ ] Durée du rendu mesurée face à Kinetic, sur le même extrait.
- [ ] Un agent sans contexte choisit un style et le règle avec la seule aide.
- [ ] Les clips de référence passent. Une référence n'est remplacée qu'avec l'accord de l'utilisateur.
- [ ] L'utilisateur voit les styles en mouvement et choisit ceux qu'il garde.
- [ ] `check.py full` réussi.

## Résultats

À remplir.
