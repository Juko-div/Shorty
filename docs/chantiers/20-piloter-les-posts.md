# Chantier 20 · Piloter les posts depuis l'application

Validée par l'utilisateur le : 29 décembre 2026. Il la place avant la fin du chantier 15 et avant la suite de la soumission automatique.

## But

Aujourd'hui, la page d'une campagne montre une liste de posts sans rien pouvoir y faire. L'utilisateur veut voir d'un coup d'œil ce qui est en ligne et ce qui part ensuite, puis décider : publier, changer l'heure, mettre en réserve, mettre la campagne en pause.

Sur YouTube, il veut choisir lui-même quand part la vidéo suivante. D'après lui, une vidéo peut mettre 3 à 5 heures à décoller, et publier par-dessus peut casser son élan. C'est son observation, pas une règle vérifiée.

## État de départ

Vérifié le 29 décembre 2026.

- La page lit le registre et n'agit pas sur Schedchie. La fiche 15 l'interdit : cette fiche change cette règle.
- Schedchie sait déplacer un post pas encore parti (`reschedule-post`). Il n'a pas de brouillon, et supprimer un post efface aussi la vidéo envoyée.
- L'outil installé, `schedchie` 0.1.1, ne documente pas de départ immédiat.
- Les posts YouTube 18, 19 et 20 ont été repoussés à la main à fin décembre 2027. La page les dit « Programmés » sans montrer l'année, et le calcul du rythme compterait ces dates.
- Les vues viennent de la commande qui sert déjà aux liens, `get-account-analytics`. Une seule demande rend tous les posts d'un compte. Mesuré une fois par compte : 6,4 s pour les 9 posts Instagram, 3,2 s pour les 7 posts YouTube.
- Pour ces 7 posts YouTube, les pages publiques donnent les mêmes chiffres : 952 vues contre 951, et 0 pour les six autres.

## Périmètre

### La page

Une bande par compte. À gauche, ce qui va partir. À droite, ce qui est en ligne, le plus récent d'abord. Les clips sont montrés en image, au format vertical.

| Endroit | Ce qu'on voit | Ce qu'on peut faire |
|---|---|---|
| En haut | Le nom de la campagne, le compte regardé | Mettre la campagne en pause ou la reprendre, choisir un compte |
| Titre de la bande | La plateforme, le compte, son rythme, le total des vues | Changer le rythme, mettre ce compte en pause, copier ses liens |
| Clip en réserve | Image, titre | Publier, donner une heure |
| Clip programmé | Son heure de départ | Publier maintenant, changer l'heure, mettre en réserve |
| Clip en ligne | Ses vues, son âge | Regarder, copier le lien |
| Clip en échec | La raison donnée par Schedchie | Publier à nouveau |
| Clips sans post | Leurs images, en bas de page | Les regarder |

### Règles

- **Publier** : le post part 3 minutes plus tard, avec un bouton « Annuler » pendant les 2 premières. Ce délai évite de dépendre d'un départ immédiat que l'outil ne documente pas.
- **Accord** : un clic vaut accord pour ce post, déjà relu et accepté avec son texte. Pour un groupe de posts, les nouvelles heures sont montrées avant d'être appliquées. Les IA de l'application n'ont pas accès à ces boutons.
- **En réserve** : le post reste dans Schedchie, à une date très lointaine, et le registre le note. La page affiche « En réserve », jamais cette date. Il ne compte pas dans le rythme. S'il reste moins de 30 jours avant cette date, l'application la repousse.
- **Rien n'est supprimé**, ni dans Schedchie ni sur le PC.
- **Rythme** : « à la main », ou un post toutes les N heures. YouTube est à la main par défaut, Instagram toutes les heures. Passer à la main met en réserve ce qui n'est pas parti.
- **Pause** : tout ce qui n'est pas parti passe en réserve. À la reprise, les comptes automatiques reçoivent de nouvelles heures, avec la nuit américaine respectée. Les comptes à la main restent en réserve.
- **Échec de Schedchie** : la page garde l'ancien état et le dit. Elle n'affiche jamais un changement que Schedchie n'a pas confirmé.

### Vues

- Une demande par compte à l'ouverture de la page, puis toutes les 10 minutes tant qu'elle est affichée. Aucune quand la page ou la fenêtre est cachée.
- Avec deux comptes, cela fait 12 demandes par heure sur les 300 permises.
- Les derniers chiffres sont gardés sur le PC : la page s'ouvre sans attendre, puis se met à jour.
- L'heure du dernier relevé est visible au survol.

### Retours de l'utilisateur, 29 décembre 2026

Il garde la disposition de la page et demande :

- **Liste des campagnes** : une barre de proportions, comme celle des contrôles de GitHub. Elle dit combien de clips a la campagne, et quelle part est postée, programmée, en réserve ou encore sans post.
- **Menus** : dessinés pour l'application, pas ceux de Windows.
- **Beaucoup de comptes** : choisir un compte et voir ce qui y est programmé. Il aura bientôt plusieurs comptes par plateforme.
- **Clip en ligne** : un seul petit bouton au survol, copier le lien. « Ouvrir » disparaît. Le bouton « Copier tous les liens » devient lui aussi une petite icône au survol.
- **Lien collé à la main** : retiré de la page. C'est au système de trouver les liens.
- **Pause d'un seul compte**, en plus de celle de la campagne.
- **Post raté** : il passe derrière le dernier post prévu de son compte, au rythme de ce compte. Exemple donné : dernier post le lendemain à 17 h, toutes les 2 heures, donc 19 h.

Cette remise en file se fait sans clic : l'utilisateur l'a demandée. Choix de Claude, à confirmer : une seule fois par post, 5 minutes au moins après l'échec, et jamais si une vidéo inconnue est apparue sur le compte à l'heure du post. Un compte à la main n'a pas de file : le post reste « À vérifier ».

### Étapes

| Étape | Contenu |
|---|---|
| 1 | Le moteur : réserve, changement d'heure, publication, rythme par compte. Les posts 18, 19 et 20 passent en réserve |
| 2 | La nouvelle page avec ses boutons |
| 3 | Pause et reprise d'une campagne |
| 4 | Les vues |
| 5 | Les retours de l'utilisateur sur la page, demandés le 29 décembre 2026 |
| 6 | Son deuxième retour : flèche, ordre, mots et contraste, demandé le même jour |
| 7 | Un seul bouton « Publier », qui demande maintenant ou à quelle date, demandé le même jour |
| 8 | La carte se retourne : le choix du départ est à son dos, demandé le même jour |
| 9 | La carte grandit en se retournant, avec un calendrier ; cartes un peu plus larges ; « Tout voir » retiré, demandé le même jour |
| 10 | La discussion connaît la campagne ouverte, et sait la préparer et la programmer. Demandé et validé le même jour |

Chaque étape finit par un commit local.

## On ne touche pas

- Au rendu des clips et aux textes déjà acceptés.
- À la soumission sur Content Rewards, qui reste dans la fiche 19.
- Au relevé des liens et aux notifications de la fiche 15.
- Changer le texte ou la vidéo d'un post, créer un post depuis un clip qui n'en a pas, être prévenu qu'une vidéo ralentit : plus tard.

## Preuve attendue

- [x] Des tests avec un faux Schedchie pour chaque bouton : accepté, refusé, sans réponse, post déjà parti entre-temps.
- [x] Un double clic sur « Publier » ne crée ni doublon ni second départ.
- [x] Un post en réserve ne change pas l'heure des posts suivants du même compte.
- [x] Pause puis reprise : aucun post perdu, aucun post pendant la pause, intervalles et nuit respectés.
- [x] Les demandes de vues sont comptées : une par compte toutes les 10 minutes, aucune page cachée.
- [x] Un vrai clip YouTube publié par l'utilisateur depuis la page, avec l'heure réelle de mise en ligne et son lien. Clip 18, le 29 décembre 2026.
- [x] Un vrai post déplacé puis remis en réserve, relu dans Schedchie. Clip 19, le 29 décembre 2026.
- [x] L'utilisateur regarde la page et dit ce qu'il garde. Il accepte de clore le 29 décembre 2026, page gardée comme elle est.
- [x] Relecture par un agent sans contexte : étapes 1 à 4, puis 5 à 10.
- [x] `scripts/check.py full` réussit. Fait sur `ff7833f`, puis sur `0e329dd` après l'étape 5, et sur `3e7ab47`, version close : 443 tests, 1 ignoré, 391 s. Dossier propre, le 29 décembre 2026.

## Résultats

### Étape 1 · Réserve, heure et publication, 29 décembre 2026

Le code est dans `tools/publication_steer.py`. L'application pourra demander `rhythm` (les heures proposées), `steer` (déplacer) et `steered` (où ça en est). Les boutons arrivent à l'étape 2 : rien ne change encore à l'écran.

- **Coupure** : ce qui est voulu est noté dans le registre avant la demande à Schedchie. Si la réponse se perd, l'application redemande l'état réel 4 minutes plus tard.
- **Relevé en cours** : une information lue avant un clic ne peut plus effacer ce clic.
- **Post échoué** : le publier à nouveau efface l'ancien échec, et ses nouvelles sont annoncées comme pour un premier départ.
- **Plan d'une campagne** : un rythme de 0 minute veut dire « à la main ». Les posts partent alors directement en réserve. Le contrat du sous-agent sera mis à jour à l'étape 2, quand le bouton « Publier » existera.
- **TikTok** : toutes les 2 heures par défaut, la valeur déjà proposée par le sous-agent. L'utilisateur ne l'a pas choisie.

| Vérifié | Résultat |
|---|---|
| Tests avec un faux Schedchie | 25 dans `tests/test_publication_steer.py`, réussis |
| Les tests servent-ils ? | 12 protections neutralisées dans des copies, avec une copie intacte comme témoin : 11 vues par un test. La dernière, un tri inutile, a été retirée |
| Vrai Schedchie, un essai | Les posts 18, 19 et 20 mis en réserve en 1,2 à 1,9 s chacun, puis relus : mêmes dates des deux côtés. Le clip 10 n'a pas bougé |

Un ancien test refusait un rythme de 0 minute, qui a maintenant un sens. Il refuse à la place une valeur négative.

**Non vérifié** : publier pour de vrai, et relancer un vrai post en échec.

### Étape 2 · La page et ses boutons, 29 décembre 2026

L'intérieur d'une campagne est dans `app/ui/posts.js` : une bande par compte, puis les clips sans post. Le filtre par état a disparu, les bandes le remplacent.

- **Saisie gardée** : une heure ou un lien en cours d'écriture reste à l'écran pendant qu'un autre post bouge.
- **Rythme** : les nouvelles heures s'affichent avant « Appliquer ». « Ne rien changer » n'envoie rien.
- **Annuler** : le post reprend son heure d'avant, ou retourne en réserve si cette heure est trop proche.
- **Liste des campagnes** : les posts en réserve ont leur propre compte, à part des programmés.
- **Sous-agent** : YouTube est à la main par défaut dans son contrat et dans le runbook. L'accord dépose alors les posts en réserve.

| Vérifié | Résultat |
|---|---|
| Chaque bouton, dans l'application compilée, avec une copie des données et un faux Schedchie | 23 essais réussis : publier, annuler, donner et changer une heure, réserve, republier, rythme, panne, post déjà parti, liens, lecture |
| Triple clic sur « Publier » | Un seul départ demandé |
| Largeurs 720 et 1000, thèmes sombre et clair | Rien ne dépasse |

Un premier passage sur l'application compilée a échoué sur au moins 8 essais : quand deux lectures du registre se croisaient, la page remontrait un instant l'ancien état. Corrigé, puis les 23 essais refaits sur la version finale, avec une lecture en plus toutes les 1,2 s.

**Non vérifié** : publier un vrai clip depuis la page. C'est à l'utilisateur de le faire.

### Étape 3 · Pause et reprise, 29 décembre 2026

Un bouton en haut de la campagne la met en pause, puis la reprend. La pause est notée dans `campaigns/<id>/publications/pause.json`.

- **Pendant la pause** : tout ce qui avait une heure est en réserve. Les boutons de départ et le rythme sont retirés, et le moteur refuse aussi. Un plan ne peut pas être envoyé.
- **Reprise** : les nouvelles heures s'affichent avant d'être appliquées. Les clips gardent leur ordre. Ce qui était déjà en réserve avant la pause y reste.
- **Compte à la main** : ses posts restent en réserve à la reprise, même ceux à qui l'utilisateur avait donné une heure.
- **Schedchie ne répond pas** : la page dit combien de posts ont encore leur heure, et l'application réessaie seule. Si la panne dure, l'attente entre deux essais s'allonge jusqu'à 30 minutes. Un post dont l'heure arrive avant part quand même.
- **Un post déjà en train de partir** ne peut plus être arrêté.
- **Heures trop vieilles** : si le choix a trop attendu, la page en propose de nouvelles. Corrigé aussi pour le changement de rythme de l'étape 2.

| Vérifié | Résultat |
|---|---|
| Tests avec un faux Schedchie | 15 nouveaux tests : ordre, intervalle, nuit américaine, coupure, panne, envoi en cours |
| Application compilée, copie des données, faux Schedchie | 17 essais de la pause, et les 23 de l'étape 2 refaits |
| Panne pendant la pause, puis réseau revenu | Pause terminée sans clic en 58 s, un essai |

Un nom utilisé deux fois empêchait toute la page de se charger. Un test vérifie maintenant que deux fichiers de l'interface ne prennent pas le même nom.

**Non vérifié** : mettre en pause de vrais posts programmés. Il n'y en a aucun en ce moment.

### Étape 4 · Les vues, 29 décembre 2026

Chaque clip en ligne montre ses vues, et chaque bande le total de la campagne sur ce compte. Le code est dans `tools/publication_views.py`. Les derniers chiffres sont gardés dans `campaigns/.views/views.json`.

- **Dix minutes par compte** : le moteur tient ce délai. Fermer puis rouvrir la page ne redemande rien, et un compte présent dans deux campagnes n'est lu qu'une fois.
- **Le lien passe d'abord** : Schedchie répète la même réponse pendant 5 minutes. Les vues d'un compte attendent donc quand un de ses posts part dans les 5 minutes, ou attend son lien depuis moins de 30 minutes. Si les vues viennent d'être lues, la recherche du lien attend une réponse neuve.
- **Schedchie ne répond pas** : les anciens chiffres restent, et le survol dit pourquoi.
- **Fenêtre réduite** : la page se croit encore visible. L'application demande donc son état à la fenêtre elle-même.

| Vérifié | Résultat |
|---|---|
| Tests avec un faux Schedchie | 9 dans `tests/test_publication_views.py`. Deux comptes suivis pendant une heure simulée : 12 demandes |
| Les tests servent-ils ? | 8 protections neutralisées dans des copies, avec une copie intacte comme témoin : 8 vues par un test |
| Application compilée, copie des données, faux Schedchie | 11 essais : ouverture 2 demandes pour 2 comptes ; réouverture, fenêtre réduite, fenêtre fermée, autre page : aucune. Les 23 essais de l'étape 2 et les 17 de l'étape 3 refaits |
| Vrai Schedchie, une lecture | 17 posts sur 17 ont leurs vues, en 3,4 s pour les deux comptes. Le registre n'a pas changé |

**Non vérifié** : une heure réelle avec la page ouverte. Le compte d'une heure vient du test, avec une horloge simulée.

### Relecture par un agent sans contexte, 29 décembre 2026

L'agent a comparé le code à la fiche, sans rien modifier. Il n'a trouvé aucun envoi sans clic. Il a trouvé neuf défauts, dont un sérieux. Huit sont corrigés.

| Défaut | Correction |
|---|---|
| **Sérieux.** « Publier » dont la réponse se perd, puis une pause : le post partait quand même, et la page disait que rien ne partait | Un post dans le doute compte comme prêt à partir. La pause le remet en réserve |
| Un changement que Schedchie exécute en retard était oublié | L'ancienne date n'est crue qu'après 4 minutes. D'ici là, la carte dit « Schedchie n'a pas encore confirmé » |
| Un rythme s'affichait même quand Schedchie n'avait pas confirmé | Il est gardé seulement après la confirmation |
| Une reprise coupée au milieu laissait la moitié des posts sans heure | La pause continue, et tout revient en réserve |
| « Republier » pouvait remettre un clip déjà renvoyé sur le même compte | Refusé, avec la raison |
| Deux campagnes sur un même compte : les vues de la plus ancienne manquaient | La lecture remonte au plus vieux post des deux |
| Une lecture faite pendant un déplacement pouvait l'effacer du registre | Elle est ignorée |
| Le suivi pouvait remettre en pause juste après une reprise, et un fichier ouvert ailleurs pouvait arrêter un lot | Pause revérifiée ; nouvel essai pendant 1,6 s |

**Laissé tel quel** : si l'application est fermée pendant les 2 minutes d'« Annuler », le post retourne en réserve au lieu de reprendre son heure d'avant. Le message le dit.

| Vérifié | Résultat |
|---|---|
| Tests avec un faux Schedchie | 13 nouveaux, dont chaque bouton accepté, refusé, sans réponse et déjà en ligne |
| Les tests servent-ils ? | 13 corrections neutralisées dans des copies, avec une copie intacte comme témoin : 13 vues par un test |
| Application compilée, copie des données, faux Schedchie | 7 essais avec des réponses perdues. Après une reprise sans réponse, tout revient en réserve sans clic en 2 s, un essai. Les 51 essais des étapes 2, 3 et 4 refaits |

**Non vérifié** : si le vrai Schedchie exécute parfois un changement en retard. La page cachée n'a pas de test automatique, seulement les essais dans l'application.

### Étape 5 · Retours de l'utilisateur, 29 décembre 2026

- **Barre** : dans la liste, chaque clip compte une fois, à son étape la plus avancée. Les parts font donc toujours le total. Les nombres restent écrits dessous. Au survol d'une part, les autres s'effacent, et son pourcentage apparaît, avec le prochain départ pour les programmés.
- **Menus** : un seul menu, dans `app/ui/choix.js`, sert au rythme, au jour et au compte. Il marche aussi au clavier.
- **Comptes** : le choix du compte est sous le titre, rangé par plateforme. Chaque compte y dit ce qui est programmé, en réserve, en échec et en ligne. Une recherche apparaît quand la liste dépasse 9 lignes.
- **Liens** : une icône au survol du clip, une autre au survol de « En ligne » pour tous les liens du compte. L'ouverture du post et la saisie d'un lien ont quitté l'application. `add_link` et `remove_link` restent dans le moteur, avec leurs tests.
- **Pause d'un compte** : notée dans le même `pause.json`. Elle survit à la pause et à la reprise de la campagne.
- **Post raté** : remis en file par `tools/publication_watch.py`, avec une notification sans son. Sa carte dit « Deuxième essai ». Un échec vieux de plus d'un jour attend l'utilisateur. Un second échec aussi.

Un PC éteint ou sans Internet n'empêche pas un post déjà programmé de partir : Schedchie publie depuis ses serveurs. La remise en file sert quand Schedchie ou la plateforme refuse le post. Elle se fait dès que Shorty est ouvert et connecté.

| Vérifié | Résultat |
|---|---|
| Tests du moteur | 10 nouveaux, réussis, dont l'exemple de l'utilisateur : dernier post à 17 h, toutes les 2 heures, remis à 19 h |
| Les tests servent-ils ? | 14 protections neutralisées dans des copies : 11 vues, puis 14 après correction de 3 tests |
| Application compilée, copie des données, faux Schedchie | 10 essais sur neuf comptes. Un post raté remis en file, page à jour en 1,9 s, un essai. Les 58 essais des étapes précédentes refaits, ceux des liens adaptés |

**Non vérifié** : un vrai post raté remis en file, une vraie pause d'un compte, et la notification de la remise en file à l'écran.

### Étape 6 · Deuxième retour de l'utilisateur, 29 décembre 2026

- **Flèche** : une vraie flèche, juste après le nom de la campagne. Elle ne quitte jamais le dernier mot.
- **Ordre** : le compte qui a posté en dernier est en tête. La liste des campagnes suit la même règle. Sans post en ligne, les campagnes suivent, celle du clip le plus récent d'abord.
- **Mots** : quatre états, avec les mêmes noms partout.

| Avant | Maintenant | Sens |
|---|---|---|
| Postés, En ligne | Postés | En ligne |
| Programmés, Prochains | Programmés | Une heure de départ est prévue |
| En réserve | En attente | Envoyé à Schedchie, sans heure. Le clip porte « Sans heure » |
| À poster, Sans post | Pas programmés | Rien n'est prévu |

Le bouton « En réserve » devient « Retirer l'heure ». Dans le code et cette fiche, « réserve » désigne toujours « En attente ».

- **Contraste** : textes et boutons moins blancs en sombre, moins noirs en clair, et couleurs des étapes moins vives. Le changement vaut pour toute l'application. Niveau choisi par Claude, gardé par l'utilisateur le 29 décembre 2026 : le texte principal passe de 14,3 à 10,4 en sombre et de 15,4 à 9,9 en clair. Le texte gris reste au-dessus de 4,5, le minimum de lisibilité des règles WCAG.

| Vérifié | Résultat |
|---|---|
| Application compilée, copie des données, faux Schedchie | Les 68 essais des boutons refaits avec les nouveaux noms : 23, 17, 11, 7 et 10 |
| Retour à la liste au clavier | Se plaçait sur la mauvaise campagne avec le nouvel ordre. Corrigé, 5 campagnes sur 5 |
| Vrai registre, lecture seule | Instagram en tête (11 h), puis YouTube (5 h) |

L'essai des vues a échoué une fois sur la fenêtre réduite puis rouverte : la page n'affichait plus la campagne. Il est passé aux quatre autres passages sur cette étape. Cause non prouvée.

### Première vraie publication depuis la page, 29 décembre 2026

L'utilisateur a cliqué sur « Publier » pour le clip 18, sur YouTube. Départ prévu à 16:02:55 GMT. Shorty avait le lien à 16:03:56 : `https://www.youtube.com/watch?v=7H1mEt9awNI`. Schedchie, relu ensuite, confirme la publication. Un essai.

### Étape 7 · Un seul bouton, 29 décembre 2026

« Publier » ouvre le choix sous le clip : « Publier maintenant », ou un jour et une heure puis « Programmer ». Un clip programmé a « Modifier », avec le même choix et « Retirer l'heure ». Un clip en échec a « Republier ». Le menu au survol a disparu.

Un double clic sur « Publier » ne fait rien partir : « Publier maintenant » ne répond qu'après 0,4 s.

Vérifié dans l'application compilée, avec une copie des données et un faux Schedchie : 58 essais refaits, 23, 17, 11 et 7. Le style du menu retiré touchait aussi le bouton « + » de la page Sons : il est à sa place, relu à l'écran.

### Un vrai post déplacé puis remis en attente, 29 décembre 2026

L'utilisateur a donné une heure au clip 19 depuis la page, puis l'a retirée. Remis en attente à 19:02:08 GMT. Relu à 19:05 : même date dans Shorty et dans Schedchie pour les clips 19 et 20.

### Étape 8 · La carte se retourne, 29 décembre 2026

« Publier », « Modifier » et « Republier » retournent la carte. Au dos : « Maintenant », ou un jour et une heure puis « Programmer », et « Retirer l'heure » s'il y en a une. La page ne bouge plus : la bande garde sa hauteur, 435 px avant et après. Le mouvement joue même si Windows coupe ses animations, ce qui est le cas sur ce PC.

Vérifié dans l'application compilée, avec une copie des données et un faux Schedchie : 47 essais refaits, 23, 17 et 7. Bouton « Fermer », touche Échap et clics au dos essayés.

### Étape 9 · Un vrai réglage de la date, 29 décembre 2026

L'utilisateur garde le retournement mais refuse le formulaire de l'étape 8, trop serré dans une carte de 128 px. La carte grandit maintenant en se retournant, au-dessus de la page (`app/ui/quand.js`).

- Le jour et l'heure choisis en grand. L'heure s'écrit, « 0745 » suffit, ou avance par demi-heure.
- Quatre semaines d'un coup. Un point marque les jours où ce compte a déjà un départ, toutes campagnes confondues, et leurs heures s'affichent.
- « Publier maintenant », « Programmer », et « Retirer l'heure » ou « Mettre en attente ». Une heure trop proche est refusée sur place.
- Fermer : la croix, Échap ou un clic ailleurs.

Cartes : 148 px au lieu de 128. « Tout voir » est retiré, les listes défilent sur le côté. Les clips « Pas programmés » étaient des vignettes sans nom que seul « Tout voir » agrandissait : ils ont maintenant la taille des autres.

### Relecture des étapes 5 à 10, 29 décembre 2026

Un agent neuf a comparé le code à la fiche, en lecture seule. Rien de bloquant.

| Constat | Suite |
|---|---|
| Un échec découvert plusieurs jours après, PC éteint entre-temps, repartait sans l'utilisateur | Corrigé : l'âge compte aussi depuis l'heure du post. Un test, vu en échec sur l'ancien code |
| La discussion d'une campagne se perdait en passant par une autre | Corrigé. 5 essais dans l'application compilée |
| Post pas encore confirmé par Schedchie : « Programmer » pouvait ne rien envoyer, et « Retirer l'heure » manquait | Corrigé, non essayé à l'écran |
| Un clip retiré de Schedchie n'était pas dit « pas programmé » à l'IA | Corrigé, avec un test |
| Une remise en file ne regarde que les posts de sa campagne, pas ceux d'une autre sur le même compte | Noté dans [Plus tard](../PLUS_TARD.md). Une seule campagne a des posts aujourd'hui |
| Un clip ouvert depuis une campagne peut envoyer la demande dans la dernière discussion | Noté dans Plus tard. La boîte affiche laquelle |
| « Une vidéo est-elle déjà sortie ? » peut s'appuyer sur une lecture de moins de 5 minutes | Noté dans Plus tard. Supposé par l'agent, pas reproduit |

Une relecture de sécurité automatique a aussi fait resserrer l'accord demandé pour les commandes : seul le Shorty de son propre dossier est reconnu, et le résumé affiché vient de la vraie commande.

Après la relecture, les essais de la page ont été refaits dans l'application compilée : 15 et 23, tous bons.

### Étape 10 · Programmer en discutant, 29 décembre 2026

Depuis la page d'une campagne, la boîte affiche « Programmer cette campagne… ». Le message part avec l'identifiant de la campagne, ses clips et où en est chacun. Chaque campagne a sa discussion. La consigne de l'IA renvoie au contrat `shorty-publisher`, demande le compte s'il manque, montre le calendrier complet et n'envoie rien avant un oui écrit. L'application redemande ensuite l'accord pour la commande d'envoi, avec des mots clairs.

Essayé avec le vrai Claude, dans l'application compilée, sur une copie des données et un faux Schedchie. Mon essai n'acceptait que des lectures :

- « programme cette campagne, la moitié sur quantumclip et le reste sur overclip », Hey Girls, 3 clips : comptes trouvés, plan écrit, calendrier et légendes montrés, une seule question. Après « oui », elle demande l'envoi. Refusé par l'essai : elle s'arrête et le dit.
- « prépare le reste de cette campagne à être publié », Caylus : 10 clips sur 13 reconnus comme des doublons de posts existants, puis une question sur le compte.
- **Non vérifié** : un envoi réel depuis la discussion, et la même demande avec ChatGPT.
- Lire Schedchie, le brief ou contrôler le plan demande à chaque fois un accord dans l'application. Laissé tel quel.
