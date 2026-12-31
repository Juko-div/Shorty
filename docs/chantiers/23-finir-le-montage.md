# Chantier 23 · Finir le montage : un seul parcours, un code propre

Validée par l'utilisateur le : 31 décembre 2026. « Je te laisse décider du plan. » Tout doit marcher sur cette branche et lui convenir avant de rejoindre `main`.

## But

Donner une vidéo et un brief, recevoir des clips décents, sans se demander à chaque campagne quelle commande sait faire quoi. Demandé par l'utilisateur : cohérence, modularité, efficience.

## Le parcours habituel

Une base, pas une règle figée. Des étapes s'ajoutent selon la campagne : ici, reconnaître les visages interdits. Chaque étape est un module indépendant, pour en ajouter d'autres plus tard sans toucher aux autres.

| Étape | Qui | Résultat |
|---|---|---|
| 1. Lire les règles | Agent | Un profil : formats, personnes à montrer, interdits, durée |
| 2. Transcrire | Shorty, ElevenLabs | Mots avec leur heure |
| 3. Repérer les personnes | Shorty, puis l'agent donne les noms | Qui est qui, qui a la priorité |
| 4. Choisir les moments | Agent | Une liste de passages, avec les morceaux à retirer |
| 5. Monter | Shorty | Format, cadre, sous-titres, titre, son |
| 6. Contrôler | Shorty | Les défauts trouvés, dits clairement |
| 7. Retoucher | Agent `shorty-monteur`, si besoin | Une correction par commande |

## Le format décide des règles

| Format | Cadre |
|---|---|
| Vertical plein écran | Celui qui parle, sinon le centre |
| Carré, 4:3 et cadres avec marge | Pareil, dans une fenêtre plus large, sur un fond |
| Jeu et webcam | Le format streaming, inchangé |
| Sans précision | Vertical plein écran |

Ordre de choix : la demande de l'utilisateur, puis le brief, puis ce que montre la vidéo, puis le défaut.

## Erreurs vues, à corriger

Test Blind Dating, cinq clips bruts, et essais Lacy du 31 décembre 2026.

| # | Erreur | Cause | État |
|---|---|---|---|
| 1 | Cadre au centre alors que deux personnes se parlent (clip 3, 5,0 et 9,5 s) | Les visages font 10 % de l'image. Le modèle de voix n'écoute qu'au-dessus de 11 %, seuil choisi par l'agent sans l'essayer. Personne n'est donc entendu | Mesurée |
| 2 | Début de clip déplacé, un mot de la phrase d'avant entre (clip 2, « comfortable. ») | Recalage des bornes approuvées, sans avertissement | Vue, cause précise à confirmer |
| 3 | Sous-titres et titre trop petits, phrases coupées au mauvais endroit | Style `simple` du profil, dont la police manque, et découpe sans tenir compte des phrases | Vue, cause en partie vérifiée |
| 4 | Sous-titre affiché environ 5 s pendant un silence (Lacy) | À chercher | Vue |
| 5 | Titre posé sur un visage ou sur le chat | Place fixe | Vue |
| 6 | Texte de l'épisode coupé au bord, avec nos sous-titres par-dessus (clip 4) | Le cadre ne connaît pas le texte incrusté | Vue |
| 7 | Personnes interdites en plein cadre (clip 2, 14,6 s) | Shorty ne reconnaît personne | Vue |
| 8 | Temps morts au milieu | Un clip est un seul bloc continu | Connue |
| 9 | Caméra qui tourne vite : le sujet est perdu un instant (Lacy, 3 s) | À chercher | Vue |
| 10 | Personne coupée au bord du cadre (Nixxi, 8 s) | À chercher | Vue |
| 11 | « Terminé, 0 erreur » malgré tout cela | Les avertissements du contrôle ne remontent pas | Lue dans le code |

## Parcours et outil

| Problème | Preuve |
|---|---|
| L'ancien cadrage sert encore à 18 profils sur 19 | `former_framing` dans `campaign_render.py` |
| Quatre décideurs de cadrage, trois façons de savoir qui parle | `reframer.py` (1 593 lignes) est encore importé par 12 fichiers |
| Les cadres ajoutés un moment utilisent toujours l'ancien cadrage | `windows.py`, `_framed(..., former=True)` |
| `campaign run` n'a pas les options de `batch` et `render` | Trois commandes pour monter, trois jeux d'options |
| Transcription locale par défaut, contre l'avis de l'utilisateur | `transcriber.py`, `SHORTY_ALLOW_CLOUD` |
| Un changement dans la publication fait refaire tous les clips | `manifest.py`, `render_library_digest` |
| Le journal reste vide pendant la transcription | Vu pendant le test |
| Texte à lire pour choisir : 1 920 lignes, heure écrite deux fois | Rapport du curateur, 167 000 tokens pour cinq clips |
| Au moins neuf fonctions sans aucun appelant, 225 lignes | Recherche par nom, le 31 décembre 2026. À confirmer une par une |

## Périmètre

**Sur la branche actuelle, avant de rejoindre `main`**

1. Un seul cadreur pour `render`, les lots et les campagnes. Retrait de l'ancien et du code mort.
2. Un seul jeu de réglages, compris partout de la même façon. ElevenLabs par défaut.
3. Erreurs 1 à 6, 9 et 10. Les défauts trouvés remontent dans la réponse (11).
4. Le même lot Blind Dating, refait avec le même plan, comparé au premier. Puis `check.py full`, relecture, et passage sur `main`.

**Ensuite, une branche par sujet**

5. Personnes : donner la priorité à un visage, écarter les autres quand c'est possible (7).
6. Clips en plusieurs morceaux : retirer, ajouter, déplacer un passage (8).
7. Cadres avec marge et zoom arrière sur un fond.

## Ce qui est retiré

Aucun des 19 profils n'utilise ces fonctions. Leurs tests partent avec elles :

- l'ancien cadrage : `tools/reframer.py`, `tools/podcast.py`, `tools/diarization.py`, `tools/vision_models.py`, `tools/engine/face_observations.py` ;
- le banc `podcast-studio`, remplacé par l'application ;
- `preserve_illustrations` et `framing_focus: speaker`. Celui qui parle est maintenant suivi partout ;
- les fonctions sans aucun appelant.

## On ne touche pas

Le format streaming, les clips déjà rendus, les posts.

## Preuve attendue

- [ ] Les cinq mêmes extraits, sans intervention, aucun des défauts 1 à 6.
- [ ] Une même demande donne le même cadre par `render`, `batch` et `campaign run`.
- [ ] Plus aucun appel à l'ancien cadrage.
- [ ] Temps et tokens par clip, comparés au premier test : 16 minutes pour l'épisode.
- [ ] `scripts/check.py full` réussit.

## Résultats

Provisoires, 31 décembre 2026. Étapes 1 à 4 codées, à valider par l'utilisateur à l'image et au son.

- Même lot Blind Dating, même plan, sans retouche, `output/blind_dating_test_2`. Regardé en images : les erreurs 1, 2, 3, 6 et 9 ne se voient plus, 10 corrigée sur l'extrait Nixxi. Erreur 4 couverte par un test, clip Lacy pas refait. Erreur 5 : le titre évite les visages, pas le chat d'un live.
- Montage des cinq clips : 4 min 42, contre 5 min 53 au premier essai.
- Personnes à montrer d'abord (7), demandé le 31 décembre 2026 : étape facultative, `shorty.py people` et `people_first` dans le profil. Choix de l'utilisateur : préférer certains visages, pas en interdire.
  - Essai à part sur les cinq extraits, 87 plans, 277 visages : 252 nommés, environ 8 confusions entre personnes comptées à l'œil, presque toutes entre deux visages collés ou de profil. Sur trois vidéos de Lacy tenues à la main, chaque groupe regardé montre une seule personne.
  - Lot `output/blind_dating_test_3`, même plan : 5 plans changent. L'interdite quitte le cadre sur 4 (clip 1 à 25,9 et 26,4 s, clip 2 à 15,6 s, clip 5 à 21,9 s).
  - Défaut restant : clip 2 à 31 s, Clarus parle de profil sans être reconnue, le cadre montre Benny.
  - Écart avec la règle dite à l'utilisateur : un visage non reconnu qui parle peut garder le cadre devant une personne privilégiée muette. C'est souvent l'une d'elles, de profil.
  - Lecture de l'épisode de 45 min : 2 min 32, une fois par vidéo.
- Critique indépendante transmise le 31 décembre 2026, étapes 1 et 2 corrigées :
  - La limite de 48 plans ne vaut plus que pour un plan écrit à la main. 80 plans sur 20 s de l'épisode : 824 Mo pour FFmpeg, contre 593 Mo avec 12.
  - Un clip qui échoue, quelle que soit l'erreur, n'arrête plus le lot. `batch` écrit `POSTS.md` pour les clips faits et rend le code 1.
  - Téléchargement en 1080p pour une campagne, au lieu de 720p.
  - Plan d'une autre caméra de moins de 0,3 s au début ou à la fin : l'image du plan voisin est tenue et le son reste entier. Déplacer la borne aurait coupé un mot dans les trois cas mesurés.
  - Zoom qui écarte le texte de la source : le cadre se déplace pour garder le visage entier, sinon le texte reste.
  - Trouvé en regardant le lot refait : le cadre changeait une image après la caméra à la plupart des coupes, donc un éclair mal cadré. La lecture et le rendu n'avaient pas la même horloge. Clips 3 et 4 refaits sans texte : 0 éclair sur 18 changements, contre 16 dans `blind_dating_test_4`.
  - Coupe de la source dans les quatre premières images d'un clip : elle était ignorée, donc mal cadrée. Vu au début du clip 4 de `blind_dating_test_5`, corrigé, couvert par un test.
- Titre choisi par l'utilisateur le 31 décembre 2026 : Advercase, plus grand, lettres serrées, jaune beurre, sans bordure. Sous-titres `duo` sur une grande ombre douce, préférée à une boîte sur le clip 3 de `blind_dating_test_6`. Se change par clip avec `captions.animated.background` : `none`, `box` ou `shadow`.
- Titres facultatifs, demandé par l'utilisateur le 31 décembre 2026 : aucun par défaut, `title_style` `hook` ou `pov` sur demande. Les cinq clips de `blind_dating_test_6` refaits en `pov` par `clip edit`, en 2 min environ. Le passage par `campaign run` est couvert par des tests, pas encore par un lot.
- Réglage par défaut, demandé par l'utilisateur : sous-titres `duo` et pas de titre, pour toute commande et toute campagne qui ne dit rien. Avant, une campagne neuve recevait `karaoke`. Vérifié sur un rendu sans réglage.
- Consignes des agents revues, demandé par l'utilisateur le 31 décembre 2026. Une consigne est écrite à un seul endroit, chez l'agent qui s'en sert.
  - Choix des passages, même vidéo de 45 min, cinq clips, un essai chacun : 62 000 tokens et 59 s, contre 167 000 et 6 min 20. L'ancien curateur était un agent général, qui en chargeait 67 000 avant de commencer. Il relisait aussi la transcription et regardait 20 planches. Le nouveau lit seulement le texte, passé de 142 000 à 60 000 caractères. Le monteur regarde les images après le rendu.
  - Titres : une phrase qui dit de quoi parle la vidéo, avec la casse de l'auteur, 12 mots et 64 caractères au plus. Avant, 6 mots et une majuscule à chaque mot donnaient des étiquettes.
  - Fausses alertes retirées, vues sur des clips acceptés : début sur « so » ou « but », fin sur « that? », titre contenant « part » ou « video ». Une coupe qui effleure le mot voisin ne le fait plus entrer dans le clip.
- Restent : temps morts (8), textes de l'épisode en haut de l'image, encore coupés.
- Six références d'image attendent l'accord de l'utilisateur : nouveau titre et cadre au centre. `check.py full` échoue d'ici là.
