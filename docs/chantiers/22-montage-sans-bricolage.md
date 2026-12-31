# Chantier 22 · Du volume et de la qualité : Shorty voit et monte, l'agent choisit

Validée par l'utilisateur le : 30 décembre 2026, carte blanche donnée avant la lecture de cette version.

Demandé par l'utilisateur le 30 décembre 2026, après la campagne Blind Dating.

> Ancienne fiche 21, déplacée le 30 décembre 2026. Le cadrage passe d'abord, dans le [chantier 21](21-un-seul-cadreur.md). À relire avant de commencer : la partie « Cadre » de l'étape 3 et la retouche d'une zone seront déjà faites, et la reconnaissance des personnes (étape 2) reste à décider.

## But

L'agent choisit les plans et les cadres, Shorty fait tout le montage. Et chaque campagne laisse l'outil meilleur qu'avant.

## Décision de l'utilisateur, 30 décembre 2026

« Je te donne carte blanche. » Le but : utiliser l'IA le moins possible sans sacrifier la qualité. L'agent garde le choix des moments et le jugement final. Shorty fait tout ce qui se répète.

| Travail | Qui | Fréquence |
|---|---|---|
| Transcrire, lister les plans, suivre les visages et les voix | Shorty | Une fois par vidéo |
| Donner un nom aux personnes, dire qui est autorisé | Agent | Une fois par vidéo |
| Choisir les moments, l'ordre des phrases, le titre | Agent | Une fois pour tout le lot |
| Choisir les plans, cadrer, coller, sous-titrer | Shorty | Chaque clip |
| Contrôler le clip rendu | Shorty | Chaque clip |
| Trancher les plans douteux seulement | Agent | Quand Shorty hésite |

## Constat du 30 décembre 2026

Trois clips faits, avec ces interventions à la main :

| Ce que l'agent a fait à côté | Ce que Shorty sait déjà faire | Ce qui manque |
|---|---|---|
| Script `campaigns/blind_dating/montage/monte.py` : 20 à 22 morceaux de l'épisode collés dans l'ordre voulu | Un clip est un seul bloc continu. C'était l'étape B du [chantier 12](12-contenu-et-retention.md) | Un clip fait de plusieurs morceaux |
| Cadre choisi plan par plan, parfois resserré ou mobile | `edit_plan` : cadre centré, cadre qui suit, deux zones (`areas`), 24 intervalles au plus | Serrer le cadre, bouger une zone, plus de 24 plans |
| Image d'un autre moment sous la même voix | Rien | Une image de remplacement tirée de la source |
| Texte corrigé puis redonné comme transcription | `clip edit --word`, sans pouvoir retirer un mot | Corriger, ajouter et retirer des mots dans le plan |
| Style `duo` et hauteur fixe demandés à la main | Les deux options existent | Les prévoir dans le profil de campagne |

Essai du 30 décembre 2026, fait après coup : `shorty.py render --mode full` sur l'épisode d'origine, trois passages continus (32, 20 et 23 s), sans zone donnée à la main. Une image par seconde, jugée à l'œil : environ 63 sur 78 sont bien cadrées. L'agent avait écrit son script sans faire cet essai.

- Défauts vus : personne de profil coupée au bord, cadre posé entre deux personnes, visage de derrière choisi à la place du bon.
- Shorty suit les coupes de l'épisode : il montre donc aussi les autres filles, interdites par le brief. Il ne sait pas qui il doit montrer.
- Un seul des modèles d'image et de voix prévus est présent, `face_detection_yunet_2023mar.onnx`. Manquent `silero_vad.onnx`, `speaker_embedding.onnx`, `yolov8n.onnx` et le paquet `mediapipe`. Shorty s'en passe sans le dire.

Mesures de faisabilité du même jour, sur cet épisode, un essai chacune :

- Plans et visages, deux images par seconde : 44,6 s pour 240 s de vidéo, avec trois fils. Environ 8 minutes pour les 45, une seule fois.
- Reconnaître les personnes à la couleur des cheveux et des vêtements : échec. Un seul groupe réunit 421 des 499 visages.
- Un tatouage de visage a été pris pour une personne.
- Modèle à essayer : SFace, `face_recognition_sface_2021dec.onnx`, 38,7 Mo, dépôt officiel d'OpenCV. L'OpenCV installé sait déjà le lire. Non téléchargé, résultat inconnu.
- `tools/silence_cutter.py` colle déjà des morceaux et recale les mots. La base du montage en morceaux existe.

Aucune police ni aucun style n'a été modifié. Le profil demandait `simple`, dont la police Rubik est absente : une autre la remplace sans prévenir. L'agent est ensuite passé au style `duo`, tel quel.

## Périmètre

**Étape 1 · Style et titres**

- `duo` : lettres plus serrées, ombre plus marquée. Essai 3 choisi par l'utilisateur le 30 décembre 2026 : espacement de -5 % de la taille.
- Titres : Advercase n'est plus la police par défaut. Nouvelle police et couleur choisies sur la planche. Les styles de sous-titres qui portent le nom Advercase restent.
- Un style dont la police manque le dit au lieu d'en prendre une autre en silence.

**Étape 2 · Shorty voit**

- Une commande lit la source une fois et garde le résultat : plans, personnes, taille et position des visages, qui parle, réactions, texte déjà incrusté.
- Une personne garde le même numéro dans toute la vidéo. L'agent reçoit une planche, une vignette par personne, et leur donne un nom.
- Chaque modèle ajouté doit améliorer une mesure, sinon il n'entre pas. Shorty annonce les modèles absents.

**Étape 3 · Shorty monte**

- Le plan de l'agent contient des phrases, leur ordre et la personne mise en avant. Aucune coordonnée.
- Pour chaque phrase, Shorty prend le meilleur plan : celle qui parle, ou la réaction de l'autre. Il écarte les plans avec une personne interdite et en prend un autre au même moment ou juste à côté.
- Cadre : visage entier, marge du côté du regard, serré si quelqu'un gêne derrière, écran partagé si deux personnes comptent, corps suivi quand le visage disparaît.
- Morceaux collés à l'image près, son fondu aux raccords, sous-titres recalés. Mots modifiés, ajoutés ou retirés depuis le plan.

**Étape 4 · Shorty se contrôle**

- Il relit le clip rendu : visage coupé ou absent, personne interdite, texte sur un visage, blanc, raccord au milieu d'un mot.
- Il essaie d'abord un autre cadre ou un autre plan. S'il hésite encore, il envoie à l'agent une seule planche avec les plans douteux de tout le lot.

**Étape 5 · Volume et bilan**

- Un lot de dix clips d'une même vidéo, sans script à côté.
- Journal des interventions, puis relecture par un sous-agent : trois améliorations au plus, avec leur preuve. L'utilisateur choisit.

## On ne touche pas

- Les autres styles de sous-titres.
- Les clips déjà rendus et les posts.
- Le sens des paroles : un morceau retiré ne fait jamais dire autre chose à la personne.

## Preuve attendue

- [ ] Étape 1 : anciens et nouveaux clips montrés à l'utilisateur, puis références de rendu remplacées avec son accord.
- [ ] Étape 2 : sur les trois passages de l'essai, au moins 95 % des visages nets rattachés à la bonne personne.
- [ ] Étape 3 : les trois clips refaits sans `monte.py` ni coordonnées. Au moins 95 % des images bien cadrées, contre environ 81 % (63 sur 78) aujourd'hui.
- [ ] Étape 3 : même mesure sur un stream et un podcast déjà dans le dépôt, sans recul.
- [ ] Étape 4 : des défauts placés exprès sont tous trouvés.
- [ ] Étape 5 : dix clips d'une vidéo, avec le temps, les tokens et le nombre d'interventions. L'utilisateur les valide à l'image et à l'écoute.
- [ ] `scripts/check.py full` réussit, et une relecture par un agent sans contexte.

Si l'étape 2 n'atteint pas son seuil après deux essais, on s'arrête et on en parle avant de construire dessus.

## Résultats

À remplir.
