# Chantier 25 · Un clip en plusieurs morceaux

Validée par l'utilisateur le : 1 janvier 2027, dans la conversation (« Il ne suffit pas que ça marche. Il faut que ça marche en cohérence avec l'outil […] Tu peux commencer. »).

Demandé par l'utilisateur, point 7 de [À régler](../A_REGLER.md).

## But

Aujourd'hui, un clip est un seul bloc de la vidéo source. On doit pouvoir **retirer** un passage mou au milieu, **ajouter** un autre passage de la même vidéo et **déplacer** un passage, par exemple pour ouvrir sur le moment fort.

## Ce qu'on a mesuré

Lecture des mots de 34 clips déjà montés, 850 s en tout, le 1er janvier 2027. Sans regarder les images :

- 25 clips ont au moins un trou de 0,8 s ou plus entre deux mots.
- En gardant 0,3 s à chaque trou, cela fait environ 100 s, soit 12 % de la durée.
- Le plus long trou dure 7 s (Caylus, lot 3, clip 5).

Un trou sans parole n'est pas toujours un temps mort. Dans un jeu, c'est souvent l'action. Dans Blind Dating, c'est parfois la réaction qui fait rire.

## Périmètre

**Étape 1 : retirer un passage**

- Une correction de plus dans `clip edit` : retirer de tel mot à tel mot, ou de telle seconde à telle seconde.
- `clip show` et `clip board` signalent les trous entre les mots. Ils proposent, l'agent ou l'utilisateur décide.

**Étape 2 : ajouter et déplacer**

- Ajouter un passage de la même vidéo source, et changer l'ordre des morceaux.
- Un même passage peut passer deux fois : ouvrir sur un moment clé, revenir au début normal, puis retrouver ce moment.
- Précisé par l'utilisateur le 1er janvier 2027 : Shorty donne la **capacité** de couper un passage, de le copier et de le placer ailleurs. L'agent monteur décide, vidéo par vidéo. Ouvrir sur un moment choc n'est pas une règle, et ce moment revient ensuite à sa place.
- Retiré le 1er janvier 2027, avec l'accord de l'utilisateur : des morceaux écrits dans le plan du curateur. Le monteur s'en occupe après le premier rendu.

**Pour les deux étapes**

- Les sous-titres, les sons, le titre et les retouches suivent leurs mots. Ce qui disparaît avec un passage retiré est annoncé.
- Le cadrage des morceaux gardés ne change pas. Un morceau ajouté est cadré comme un clip normal.
- Aucun sous-titre n'est à cheval sur deux morceaux. Le son est fondu très brièvement à chaque raccord, pour éviter un clic.
- Le clip d'origine n'est jamais modifié : chaque correction crée une version, comme aujourd'hui.
- Les consignes du monteur et le runbook expliquent quand s'en servir.

## Choix proposés

1. **Rien n'est retiré automatiquement.** Shorty montre les trous, l'agent choisit après avoir vu l'image.
2. **Raccord net**, sans transition ni zoom ajouté.
3. **Les durées minimum et maximum** de la campagne se comptent sur le clip final.
4. **Le sens est protégé.** Un montage ne doit pas faire dire à quelqu'un autre chose que ce qu'il a dit : on ne colle pas une réponse à une autre question.

## On ne touche pas

- Les clips en un seul bloc : même image et même son qu'aujourd'hui.
- Les 13 styles de sous-titres, les titres et les règles de cadrage.
- Les morceaux venant d'une autre vidéo, les transitions et la page Montage de l'application.

## Risques

- **Saut d'image** au raccord quand la personne a bougé. À juger à l'œil, c'est courant en clipping.
- **Point technique à trancher en premier** : coller les morceaux dans une vidéo intermédiaire, comme le fait déjà `tools/silence_cutter.py`, ou les lire directement au rendu. Tranché : ils sont lus directement dans la source, pour n'encoder qu'une fois. Le montage garde la liste des morceaux, et chaque décision y retrouve sa place.

## Preuve attendue

- [x] Étape 1 : sur un clip Blind Dating et un clip de jeu, un passage retiré en une commande. Images et son vérifiés au raccord, mots calés.
- [x] L'utilisateur regarde ces deux clips, avant et après, avant l'étape 2.
- [x] Étape 2 : un clip qui ouvre sur son moment fort, et un clip fait de deux passages éloignés.
- [x] Une retouche de titre et de cadrage marche ensuite sur un clip en morceaux.
- [x] Les images de référence ne changent pas.
- [x] `scripts/check.py full` réussit, une seule fois à la fin. Il sert aussi à clore le [chantier 24](24-menage-sous-titres.md).
- [x] Relecture par un agent sans contexte.

## Résultats

Étape 1, le 1er janvier 2027. L'utilisateur a reçu les clips avant et après, puis a demandé l'étape 2 :

- Blind Dating (`source_01_001`) : 1,5 s retirée avec `--drop '#5-#6'`, de 45,4 à 43,9 s.
- GTA (lot Caylus 3, clip 5, rendu à nouveau avec le style `duo`) : 5,5 s retirées avec `--drop 26.1-31.6`, de 42,3 à 36,8 s.
- `tests/test_pieces.py` vérifie les mots, les effets, les cadres et les refus. `tests/test_recut_render.py` mesure sur de vraies vidéos un passage retiré et un passage entendu deux fois.
- Au raccord, mesuré sur ces deux clips : pas de clic, aucun sous-titre à cheval, son et image calés à moins d'une image.
- Étape 2, le même jour : `--copy` et `--move`. Blind Dating (`source_01_001_v4`) ouvre sur « I am very fertile. I'm ready to breed. », reprend au début, et la phrase revient à 24 s. Un passage pris 140 s plus loin dans la source a été vérifié en aperçu : seules ses 2,5 s ont été analysées.
- Deux passages éloignés (`source_01_001_v6`) : la fin vient de 30 s plus loin dans la source. Titre et cadrage changés ensuite sur un clip en morceaux (`source_01_001_v5`).
- Relecture par un agent sans contexte : huit défauts trouvés, tous corrigés avec un test. Le plus grave faisait disparaître des sous-titres quand le dernier morceau venait du début de la source.
- Limite : un recadrage vaut pour toutes les fois où un passage est joué. Shorty le signale.
- Refusé sur un clip en morceaux : un son remplacé et des sous-titres faits pour le clip entier.
- `scripts/check.py full` réussi le 1er janvier 2027 : 580 tests, images de référence inchangées.
