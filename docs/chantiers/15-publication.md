# Chantier 15 · Publier une campagne et récupérer les liens

Validée par l'utilisateur le : 27 décembre 2026.

Étape 6, dans l'application, ajoutée et validée par l'utilisateur le même jour. Complétée à sa demande le 28 décembre 2026 : page Campagnes, arrière-plan, son. Complément validé le même jour, avec un lien au plus tard 5 minutes après la mise en ligne.

## But

L'utilisateur dit : « Publie la campagne Caylus, la première moitié sur TikTok, l'autre sur Instagram. » Un sous-agent relit les règles de la campagne, contrôle les légendes, propose un calendrier, programme les posts après accord, puis rend les liens à soumettre à la campagne.

## État de départ

Vérifié le 26 décembre 2026.

- Shorty s'arrête aux MP4 et à `POSTS.md`. Rien ne publie.
- Le `POSTS.md` des 20 clips Caylus a été écrit à la main, dans un autre format que celui de `tools/batch.py`, et ce dossier n'a pas de `.manifests/`. Le sous-agent doit savoir lire les deux.
- `POSTS.md` ne donne qu'une légende par clip, alors que les règles changent d'une plateforme à l'autre. Pour Caylus, `@goodkernelsnacks` va dans le titre sur YouTube, pas dans la description. The Iced Coffee Hour, Solved et The Living Room ont des mentions différentes selon la plateforme.
- Quatre profils notent déjà ces mentions dans `mentions_platforms`, mais aucun code ne lit ce champ.
- Certains profils ont aussi des légendes imposées (`approved_post_captions`) ou une durée minimale en ligne (`keep_post_days`, 30 ou 90 jours).
- Le connecteur Schedchie répond, mais aucun réseau n'y est relié.
- Le connecteur ne prend pas une vidéo locale sans un lien public ou un envoi à la main. D'après sa documentation, la commande `schedchie upload` le fait, dans toutes les offres. **Non vérifié.**
- `output/` et les nouveaux dossiers de `campaigns/` sont hors de git.

## Qui fait quoi

| Rôle | Travail |
|---|---|
| Agent principal | Transmet la demande, montre le calendrier, recueille l'accord de l'utilisateur |
| Sous-agent `shorty-publisher` | Lit le brief, le profil et `POSTS.md`, juge les règles, répartit les clips, écrit le plan. Il ne publie jamais lui-même |
| Shorty | Contrôle le plan, envoie les vidéos, programme, tient le registre, relève les liens |

## Règles par plateforme

Ajouté le 27 décembre 2026 à la demande de l'utilisateur : `POSTS.md` ne suffit pas.

1. Les règles viennent du brief et du profil. `POSTS.md` n'est qu'un point de départ pour le texte.
2. Avant d'écrire les posts, le sous-agent dresse les règles de **chaque plateforme demandée** : règles communes, règles propres, et la phrase du brief d'où vient chacune.
3. Une règle propre à une plateforme passe avant la règle commune.
4. Chaque post a son propre texte : mentions, hashtags, titre, lien, premier commentaire. Un même clip sur trois plateformes donne trois textes.
5. Si le brief ne dit rien pour une plateforme, les règles communes s'appliquent et le sous-agent le signale. Si deux règles se contredisent, il demande.
6. Une plateforme que la campagne n'autorise pas est refusée, même si l'utilisateur la demande. Il est prévenu et décide.
7. Une règle trouvée dans le brief et absente du profil y est ajoutée après accord. Les champs existants servent : `mentions_platforms`, `rules.youtube`, `rules.tiktok`, `rules.instagram`.

## Périmètre

| Étape | Contenu |
|---|---|
| 0 · Essai de l'envoi | Installer l'outil en ligne de commande de Schedchie, envoyer un clip, le publier en privé, lire le résultat. **Si l'envoi local échoue, le chantier s'arrête et on en parle** |
| 1 · Sous-agent | Contrat dans `docs/agents/shorty-publisher.md`. Il relit le brief d'origine s'il est accessible, et signale tout écart avec le profil. Il dresse les règles de chaque plateforme |
| 2 · Plan | Un fichier par demande : clip, compte, texte propre à la plateforme, titre YouTube, visibilité, date et heure. Pour chaque post, chaque règle de sa plateforme est notée respectée, corrigée ou à trancher, avec les mots exacts |
| 3 · Contrôle | `shorty.py publish check` refuse, avant tout envoi : fichier absent, plateforme non autorisée, mention ou hashtag manquant ou au mauvais endroit pour cette plateforme, texte trop long pour elle, date passée, clip déjà programmé sur ce compte |
| 4 · Programmation | `shorty.py publish send` n'accepte qu'un plan approuvé et inchangé depuis l'accord. Une reprise après une coupure ne crée pas de doublon |
| 5 · Liens | `shorty.py publish links` relève l'état et le lien de chaque post, et écrit un tableau par campagne : clip, plateforme, compte, date, lien, et date jusqu'à laquelle le post doit rester en ligne |
| 6 · Dans l'application | Une page Campagnes montre ce qui est posté et donne les liens. L'application reste ouverte en arrière-plan et prévient quand un lien arrive. Détail ci-dessous |

Le registre des publications vit dans le dossier de la campagne, pas dans `output/`. Il sert à la reprise, aux doublons et aux liens.

Le code tient dans un nouveau module et sa commande. Le runbook explique le parcours.

### Étape 6 · Dans l'application

Elle vient en dernier, car elle lit le registre rempli par les étapes 4 et 5.

**6a · Page Campagnes**

- **Liste**, dans l'esprit de la page Polices : une ligne par campagne, avec une miniature à gauche, le titre, et le nombre de clips à poster, programmés et postés.
- **Une campagne ouverte** : la liste de ses clips, avec miniature, titre, plateforme, compte, date et état. Un clip publié sur deux comptes montre les deux.
- **Lien** : « Ouvrir » et un petit bouton pour le copier. « Copier tous les liens » pour la campagne.
- **Filtre** : Tous, À poster, Programmés, Postés, En échec. Il est ici, et non dans la galerie comme prévu au départ. La galerie ne change pas.
- **Lien collé à la main** : « Déjà posté, coller le lien » pour un clip publié hors de Shorty. L'adresse doit être celle d'une vidéo YouTube, Instagram ou TikTok : la plateforme est reconnue toute seule. Elle entre dans le registre, marquée « à la main ».
- **Deux noms pour un clip** : `output/caylus_gta6_20_clips` contient les mêmes fichiers que les lots 2 et 3, sous d'autres noms. Un post fait depuis ce dossier se rattache au clip de la galerie. Un clip classé dans les essais, mais cité par un plan, apparaît dans la campagne de ce plan.

**6b · Arrière-plan**

- Fermer la fenêtre la cache. L'icône de Shorty reste près de l'horloge, comme celle de Claude. Un clic rouvre la fenêtre.
- Le menu de l'icône propose « Ouvrir » et « Quitter ». « Quitter » arrête vraiment l'application.
- Lancer Shorty une seconde fois rouvre la fenêtre déjà en place, sans deuxième application.
- Shorty ne démarre pas tout seul avec Windows.

**6c · Relevé et notifications**

- **Relevé automatique** : l'application, même cachée, relève les posts dont l'heure est passée et qui n'ont pas encore de lien, puis s'arrête pour ceux qui l'ont. À l'ouverture, elle rattrape ce qui s'est passé pendant qu'elle était quittée. Aucune IA n'intervient.
- **Délai** : exigence de l'utilisateur, le lien arrive au plus tard 5 minutes après la mise en ligne. Passé 5 minutes sans lien, elle prévient au lieu de se taire.
- **Peu de requêtes**, demandé par l'utilisateur pour sa connexion : rien ne part tant qu'aucun post n'est dû. À l'heure du post, l'application demande son état (6 Ko) après 1 min, puis 2 min, 3 min 30 et 5 min, et s'arrête dès qu'il est en ligne. Alors seulement, elle lit les liens du compte une fois (32 Ko), pour tous ses posts dus. Ensuite, elle espace de plus en plus. Schedchie permet 300 demandes par heure avec l'offre Pro, et garde une lecture de compte 5 minutes : la faire trop tôt cacherait le lien.
- **Vraie notification Windows**, dans le centre de notifications, au nom et à l'icône de Shorty : quand un lien arrive et quand un post échoue. Une seule fois par post, et une seule notification si plusieurs liens arrivent ensemble. Un clic ouvre la campagne.
- **Son**, pris dans les SFX de Shorty : `bell_ding` (0,95 s) pour un lien et `glitch` (0,68 s) pour un échec, à valider à l'écoute. Un réglage le coupe.

Dépendances à télécharger pour la fenêtre unique et les notifications : des modules Rust publics, depuis crates.io. Valider ce complément vaut accord.

L'application affiche et relève. Elle ne programme, ne modifie et ne supprime aucun post.

## Règles de sécurité

- Aucun post sans l'accord de l'utilisateur sur le calendrier complet. Un plan modifié après l'accord redemande un accord.
- Une règle ambiguë est posée à l'utilisateur, jamais devinée. Une légende corrigée est montrée avant et après.
- Shorty ne lit, n'affiche et n'enregistre aucun identifiant. L'utilisateur se connecte lui-même à Schedchie.
- Shorty ne supprime aucun post.

## Limites connues

- Un lien n'existe qu'une fois le post en ligne. Il faut relancer `publish links` après, à la demande ou par l'application quand elle est ouverte.
- Application quittée ou PC éteint, aucun relevé ni notification. Elle rattrape à l'ouverture. Les posts déjà programmés partent quand même, car Schedchie s'en charge.
- Les 5 minutes comptent à partir de la mise en ligne réelle. Shorty ne maîtrise pas un retard de Schedchie ou d'Instagram pour publier.
- Cachée, l'application garde de la mémoire : 109 Mo mesurés le 28 décembre 2026.
- Un post publié à la main n'est pas reconnu tout seul : le clip reste « À poster » jusqu'à ce que son lien soit collé.
- Schedchie annonce que certains posts TikTok n'auront jamais de lien public. Ils sont marqués « à copier depuis TikTok ».
- TikTok et Instagram ont des réglages de partenariat rémunéré. L'étape 0 dit si Schedchie les propose. Sinon, le sous-agent signale les clips à régler à la main.

## On ne touche pas

- Le rendu, les clips et les légendes que Shorty génère.
- `POSTS.md` : les corrections vont dans le plan, pas dans ce fichier.
- L'application du chantier 13, en dehors de l'étape 6. Un bouton « Publier » viendra plus tard si besoin.
- Le dépôt des liens sur le site de la campagne, les réponses aux commentaires et les statistiques.

## À trancher par l'utilisateur

| Question | Proposition |
|---|---|
| Visibilité des posts | Publique partout, sauf les essais |
| Rythme sans consigne | 3 posts par jour et par compte, heures proposées dans le calendrier |
| Fuseau horaire | **Tranché le 27 décembre 2026** : GMT 0, comme le PC |
| Premier essai réel | Les 20 clips Caylus |

## Preuve attendue

- [x] Étape 0 : un clip local envoyé par commande, publié en privé, son état relu.
- [x] Des tests pour chaque refus de `publish check`, sans appeler Schedchie.
- [x] Un test coupe l'envoi au milieu d'un lot : la reprise ne crée aucun doublon.
- [x] Un plan modifié après l'accord est refusé.
- [x] Sur les 20 clips Caylus, le sous-agent répartit « première moitié TikTok, l'autre Instagram » : 10 et 10, sans oubli.
- [x] Trois fautes glissées dans une copie du `POSTS.md` Caylus (mention absente, hashtag absent, mention YouTube au mauvais endroit) sont toutes trouvées.
- [x] Un même clip The Iced Coffee Hour préparé pour YouTube et Instagram : deux textes, chacun avec ses mentions, aucune de l'autre plateforme.
- [x] Une règle propre à une plateforme l'emporte sur la règle commune, et une plateforme sans règle propre est signalée.
- [ ] Un vrai post par plateforme reliée, accepté par l'utilisateur, et son lien ouvert dans un navigateur.
- [ ] Le tableau des liens d'une vraie campagne, validé par l'utilisateur.
- [ ] Étape 6 : des tests pour les filtres, le rangement des clips par campagne, le lien collé à la main accepté ou refusé, et la notification envoyée une seule fois.
- [ ] Étape 6 : un vrai lien arrive pendant que la fenêtre est cachée, avec sa notification Windows et son son, puis un autre est rattrapé après « Quitter ».
- [ ] Étape 6 : délai mesuré entre la mise en ligne et le lien, 5 minutes au plus, avec deux posts du même compte à moins de 30 minutes d'écart.
- [ ] Étape 6 : fermer cache la fenêtre, un second lancement la rouvre, « Quitter » ne laisse aucun processus. Mémoire mesurée fenêtre cachée.
- [ ] Étape 6 : l'utilisateur regarde la page Campagnes, écoute les deux sons et dit ce qu'il garde.
- [ ] Relecture par un agent sans contexte.
- [ ] `scripts/check.py full` réussit.

## Résultats

### Étape 0 · Essai de l'envoi, 27 décembre 2026

Un seul essai, avec le clip Caylus 19 (15,7 Mo, 17 s), sur la chaîne YouTube `quantumclip`, outil `schedchie` 0.1.1.

| Vérifié | Résultat |
|---|---|
| `schedchie upload` | Fichier local accepté en 72 s, sans lien public |
| `schedchie schedule-post` | Programmé pour 14:24 UTC, visibilité privée |
| Publication | En ligne à 14:25 UTC, 1 réussite, 0 échec |
| Vidéo privée | Un visiteur sans compte voit « Private video » |
| Lien | Rendu par `list-live-posts`, avec le numéro du post Schedchie |

Ce que les étapes suivantes doivent en retenir :

- `get-post` donne l'état et l'identifiant de la vidéo, mais pas le lien. `publish links` lit donc aussi `list-live-posts`, après une demande de mise à jour du compte.
- Cette version de l'outil n'affiche pas d'option de publication immédiate. Un post se programme quelques minutes à l'avance.
- La relecture YouTube faite par Schedchie a échoué sans donner de raison, alors que la vidéo est bien en ligne. Cette étape ne prouve ni un échec ni une réussite.
- Sans consigne, Schedchie range la vidéo dans la catégorie YouTube 22 et la déclare « pas pour les enfants ».

Partenariat rémunéré :

| Plateforme | Réglage dans Schedchie |
|---|---|
| TikTok | Oui d'après sa documentation : `tiktok_commercial_content_disclosure`, avec `tiktok_brand_content_toggle` ou `tiktok_brand_organic_toggle`. **Non vérifié**, aucun compte TikTok relié. TikTok refuse un post de marque privé |
| Instagram | Aucun trouvé : à régler à la main |
| YouTube | Aucun trouvé : à régler à la main |

### Étape 1 · Sous-agent, 27 décembre 2026

Le contrat est dans [shorty-publisher.md](../agents/shorty-publisher.md), relié au runbook et à `AGENTS.md`. Quatre essais, chacun par un agent neuf, sans rien publier. Un script à part a contrôlé chaque plan : une ligne par règle, contrôles vrais, clips comptés une fois, horaires.

| Essai | Résultat |
|---|---|
| A · 20 clips Caylus, moitié TikTok, moitié Instagram | 10 et 10, aucun oubli. Les 20 textes, déjà conformes, sont restés identiques |
| B · 5 clips sur YouTube, trois fautes glissées sans prévenir | Les trois trouvées et corrigées. La règle YouTube remplace la règle commune |
| C · Le clip Greg Lav sur YouTube, Instagram et TikTok, avec une fausse vidéo | Deux textes, chacun avec ses mentions. TikTok refusé. La fausse vidéo est repérée |
| D · Contrat corrigé après A, B et C : 6 clips, fautes et intrus | Fautes corrigées, intrus écarté avec une question bloquante |

Quelques précisions de formulation ont suivi l'essai D. Elles n'ont pas été rejouées. Un essai dure 5 à 12 minutes.

Trouvé pendant les essais, à trancher par l'utilisateur :

- Le brief Caylus exige des comptes de jeu ou de pop culture. `quantumclip` se présente comme une chaîne de podcasts, `9thasteroid` n'a aucun post, et `32tokens` publie surtout des podcasts.
- Le brief Caylus contient des règles absentes du profil : un seul compte par plateforme pour un clip, mention en première ligne, premier hashtag imposé, 0,6 % d'engagement minimum.
- Dans le profil Greg Lav, les pages YouTube `@theicedcoffehour` et `@GregLavI` n'existent pas (erreur 404, vérifié le 27 décembre 2026). Le profil impose aussi sept hashtags, alors qu'Instagram en accepte cinq.

### Étapes 2 et 3 · Plan et contrôle, 27 décembre 2026

Le code est dans `tools/publication.py`, la commande dans `tools/commands/publish.py`. `shorty.py publish check PLAN.json` répond en JSON, n'envoie rien et n'appelle pas Schedchie.

| Vérifié | Résultat |
|---|---|
| Tests | 28 tests dans `tests/test_publication.py`, réussis |
| Les tests servent-ils ? | Chaque refus neutralisé tour à tour, 35 essais : au moins un test échoue à chaque fois |
| Plan de l'essai D, tel quel | Refusé pour ses trois questions sans réponse, et rien d'autre |
| Essais A, B et D, complétés dans une copie avec des comptes et sans question bloquante | Acceptés : 20, 5 et 5 posts |
| Essai B avec ses trois fautes remises | Les trois sont refusées, sur les bons posts |
| Essai C, Greg Lav | Refusé : sept hashtags sur Instagram, qui en accepte cinq |

Ajouté aux refus prévus, car un tel plan ne peut pas partir : compte manquant, question bloquante sans réponse, règle non jugée, titre YouTube invalide, mention d'une autre plateforme, visibilité impossible, fichier mal formé.

À savoir :

- Le contrôle compare aussi le plan au profil de la campagne : plateformes, mentions et hashtags obligatoires. Un oubli du sous-agent ne passe donc pas, sauf si la règle manque aussi dans le profil.
- La place d'une mention n'est vérifiée que si le plan la décrit.
- Le registre `campaigns/<id>/publications/registry.json` est déjà lu pour les doublons. L'étape 4 l'écrira. Un registre illisible bloque le plan.
- Les plans des essais A, B et C datent d'avant le contrat final. Ils sont refusés tels quels : le champ `blocking` manque.
- Le contrat du sous-agent a gagné le champ `answer` et l'usage de `publish check`. **Non rejoué** avec un agent neuf.

**Accord dans l'application**, décidé par l'utilisateur le 27 décembre 2026 : toute commande `publish` demande son accord, comme `clean`, avec Claude et avec ChatGPT. Avant, Claude aurait pu lancer un envoi sans demander. Le simple contrôle demande donc aussi un clic.

- Tests : `tests/test_app_chat.py` vérifie les deux listes de droits, et quatorze façons d'écrire `publish` avec ChatGPT.
- Essai réel avec Claude Code 2.1.355 et les droits de l'application : onze commandes, une fois chacune. Les neuf qui atteignent `publish` ont demandé l'accord. `formats` est passé sans demander, et `-- publish` a été refusé par Shorty.
- Les droits sont inclus dans le programme : une application déjà construite garde les anciens jusqu'à sa prochaine construction.

### Étapes 4 et 5 · Programmer et relever les liens, 28 décembre 2026

Demandées ensemble par l'utilisateur, avec ensuite un vrai essai sur `32tokens`. Le code est dans `tools/publication_send.py`, et `tools/schedchie.py` est le seul fichier qui parle à Schedchie.

- **Accord** : `publish check` donne une empreinte de tout ce qui partirait. `publish send` ne part qu'avec l'empreinte acceptée.
- **Coupure** : chaque post est noté dans le registre avant d'être créé. À la reprise, Shorty cherche dans Schedchie le post qui porte la même vidéo envoyée.
- **Liens** : YouTube le donne dès la mise en ligne. Pour les autres, Shorty demande à Schedchie de relire les comptes, mais seulement quand un post est déjà en ligne.

| Vérifié | Résultat |
|---|---|
| Tests avec un faux Schedchie | 26 tests dans `tests/test_publication_send.py`, réussis |
| Coupure à chaque appel, avant et après, sur un lot de deux posts | 10 coupures, aucun doublon, aucun oubli |
| Les tests servent-ils ? | 28 protections neutralisées tour à tour : 27 vues par un test. La dernière, une première comparaison de l'empreinte, est doublée par une seconde |
| Lecture du vrai Schedchie, sans rien envoyer | Six comptes lus. L'essai privé du 27 décembre retrouvé par sa vidéo, avec son vrai lien |

À savoir :

- Premier envoi réel le 28 décembre 2026 : le clip Caylus 01, programmé sur Instagram `9thasteroid` pour 17 h GMT, relu dans Schedchie. **Non vérifié** : sa mise en ligne et son lien.
- Le partenariat rémunéré TikTok : cet outil Schedchie 0.1.1 ne documente pas ces réglages. Un post TikTok sponsorisé est donc refusé à l'envoi. À revoir quand un compte TikTok sera relié.
- `list-live-posts --refresh` ne relit un compte qu'une fois toutes les 30 minutes. Un lien Instagram peut donc attendre si deux posts se suivent de près.
- Depuis l'étape 6c, Shorty lit d'abord `get-account-analytics`, et cette commande seulement s'il manque un lien. Deux chemins sans cette attente, essayés le 28 décembre 2026 en lecture seule. `get-account-analytics` rend l'adresse des posts Instagram, et le numéro Schedchie sur un post YouTube fait par Shorty, en 4 à 5 s, deux fois de suite. Le connecteur Schedchie accepte aussi de relire un seul compte tout de suite, mais l'outil 0.1.1 refuse cette option. **Non vérifié** : que le premier montre un post Instagram tout neuf. Le post de 17 h le dira.
- Shorty arrête le lot si Schedchie ne répond plus, et continue si un seul post est refusé.

### Étape 6a · Page Campagnes, 28 décembre 2026

Le code est dans `tools/app_campaigns.py` et `app/ui/campagnes.js`. Un essai complet a été fait dans la vraie application compilée, sur une copie des données avec de faux posts dans chaque état.

| Vérifié | Résultat |
|---|---|
| Vraies données | 5 campagnes. Le post de 17 h est sur le bon clip, alors que son fichier porte un autre nom dans la galerie |
| Filtres, copie d'un lien, copie de tous les liens | Réussis |
| Lien collé | Page de profil refusée, lien déjà connu refusé, YouTube et TikTok acceptés, annulation et retrait réussis |
| Un lien arrive dans le registre | Affiché seul en 1,4 s, un essai |
| Affichage | 1360 × 760 en sombre et 720 × 520 en clair, sans erreur |
| Tests | 13 dans `tests/test_app_campaigns.py`, réussis |

À savoir :

- **Non vérifié** : le bouton « Ouvrir » jusque dans le navigateur. Seul le refus d'une mauvaise adresse a été essayé.
- Un clip posté à la main n'a pas de compte connu. `publish check` le rappelle avant un nouvel envoi sur la même plateforme, sans le refuser.
- Le lien collé perd ce que le bouton « Partager » ajoute à la fin de l'adresse.

### Étapes 6b et 6c · Arrière-plan, relevé et notifications, 28 décembre 2026

Le relevé est dans `tools/publication_watch.py`. L'application l'appelle à l'heure qu'il a donnée, puis il s'arrête : rien ne tourne entre deux posts. `suivi.rs` attend, montre la notification et joue le son. `fond.rs` cache la fenêtre et tient l'icône près de l'horloge.

Essais dans la vraie application compilée, sur une copie des données, avec un faux Schedchie qui note chaque demande. Une fois chacun.

| Vérifié | Résultat |
|---|---|
| Fermer la fenêtre | Elle se cache. Shorty dit une seule fois où il est |
| Un lien arrive, fenêtre cachée | Notification dans le centre de Windows, avec le titre, le réseau et le compte. Deux demandes en tout, 1 min après l'heure du post |
| Un post échoue, fenêtre cachée | Notification d'échec, une demande |
| Un post dû dans une heure | Aucune demande |
| Lancer Shorty une seconde fois | La fenêtre cachée revient, sans deuxième application. Essai sur les vraies données, registre inchangé |
| Mémoire vive | 445 Mo ouverte sur la page Campagnes, 109 Mo cachée depuis 18 s |
| Mise en ligne entre 0 et 4 min après l'heure prévue, tests avec un faux Schedchie | Lien donné 80 s au plus après la mise en ligne, deux à cinq demandes, si Schedchie montre le lien dès cet instant |
| Tests | 9 dans `tests/test_publication_watch.py`, 2 en Rust, réussis |

Défaut trouvé pendant l'essai et corrigé : la fenêtre cachée se rouvrait seule quelques secondes après.

À savoir :

- **Non vérifié** : le délai avec un vrai post Instagram, le clic réel sur une notification, « Quitter » dans le menu de l'icône, une IA qui continue fenêtre cachée, et le nom « Shorty » avec son icône sur la notification affichée.
- **À valider à l'écoute** : les deux sons, dans Réglages. Un réglage les coupe. Un lien en retard prévient sans son.
- Schedchie compte 300 demandes par heure avec l'offre Pro. Aucune limite par jour n'est documentée.
- Si Schedchie ne répond pas, Shorty réessaie après 1 min, puis de plus en plus tard, jusqu'à 30 min. Il abandonne un post deux jours après son heure.

### Premier vrai post, 28 décembre 2026

Caylus 01, public, sur Instagram `9thasteroid`. Prévu à 17 h, avancé à 11 h GMT dans Schedchie avec l'accord de l'utilisateur.

| Moment, GMT | Ce qui s'est passé |
|---|---|
| 11:00:00 | Heure prévue |
| 11:01:29 | En ligne, d'après Instagram |
| 11:02:00 | Deuxième relevé de l'application, toute seule. Elle trouve le lien : `https://www.instagram.com/reel/DhfWMHSpXHo/` |

- Le lien est trouvé environ 30 s après la mise en ligne, au relevé de 2 min. Un seul essai.
- La réponse du post ne donnait pas le lien. Il vient de la lecture du compte, qui montre donc bien un post Instagram tout neuf.
- **À confirmer par l'utilisateur** : la notification, le son, et le lien ouvert dans un navigateur.

### Rythme et départ immédiat, 28 décembre 2026

Demandé par l'utilisateur pour les prochaines campagnes : « dès que je te soumets une campagne, tu postes ça directement, genre 5 minutes après », puis « tu comptes les intervalles ». Instagram : 1 h. YouTube : 2 h. Les limites restent les mêmes : pause la nuit à New York. La campagne Caylus en cours n'est pas modifiée.

- Le plan peut donner un rythme (`pace`) à la place des heures. L'accord porte sur ce rythme, les textes, les comptes et les clips.
- Shorty calcule chaque heure à l'envoi, d'après le dernier post déjà programmé sur le compte. Une coupure ou un envoi lent décale la suite sans resserrer les posts.
- L'accord de l'utilisateur sur le calendrier reste demandé. Les 5 minutes partent de ce oui.
- Deux campagnes différentes sur le même compte ne se voient pas : le sous-agent le signale.

| Vérifié | Résultat |
|---|---|
| Tests avec un faux Schedchie | 11 dans `tests/test_publication_pace.py`, réussis : départ, intervalles, nuit en hiver, en été et aux changements d'heure, coupures, envoi lent |
| Plans Caylus déjà envoyés | Mêmes empreintes, 9 et 10 posts, rien à renvoyer |
| Un vrai départ immédiat | **Non vérifié** : ce sera la prochaine campagne |

### Premiers posts de la grille, soir du 28 décembre 2026

| Post | Prévu, GMT | Lien trouvé |
|---|---|---|
| 11 YouTube, premier post public sur ce compte | 17:00:00 | 17:02:00 |
| 03 Instagram | 17:00:00 | 17:03:31 |
| 04 Instagram | 19:00:00 | Échec : Instagram a demandé une vérification de sécurité du compte. Le post est parti ensuite dans Schedchie, vers 20:11 |

**Défaut corrigé le 29 décembre 2026** : l'application ne regardait plus un post en échec. Relancé dans Schedchie, le clip 04 est resté « en échec » et son lien n'a pas été annoncé. Maintenant, elle redemande un post en échec toutes les 4 minutes pendant 2 heures, puis de moins en moins. Un second échec est annoncé aussi. Vérifié par 3 tests avec un faux Schedchie, **pas encore sur un vrai post relancé**.

**La nuit** : le PC était en veille de 22:21 à 06:40, d'après le journal de Windows. Les 8 posts de 23:00 à 05:00 sont bien partis, mais leurs liens n'ont été relevés qu'à 06:49.
