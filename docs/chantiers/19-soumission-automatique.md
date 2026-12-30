# Chantier 19 · Soumettre les liens sur Content Rewards

Validée par l'utilisateur le : 28 décembre 2026, avec sa place juste après le chantier 15. Le 30 décembre 2026, il confirme : une seule connexion pour tout, et un interrupteur par campagne.

Demandé par l'utilisateur le 28 décembre 2026 : « tu récupères les liens et c'est toi qui soumets sur Content Reward, sur mon compte ».

## But

Quand un post est en ligne, Shorty soumet son lien à la bonne campagne, tout seul, puis dit si c'est accepté ou refusé. L'utilisateur n'a plus à surveiller l'heure.

## Ce qu'on sait

Lu le 28 décembre 2026 sur les pages officielles. **Rien n'a encore été essayé.**

| Sujet | Règle | Source |
|---|---|---|
| Délai | Un post publié depuis plus de 30 minutes est refusé | [Conditions, 7.12](https://contentrewards.com/terms) |
| Post | Public, jamais soumis ailleurs, publié depuis un compte relié à Content Rewards | [Aide, soumettre une vidéo](https://help.contentrewards.com/en/articles/15319814-submit-a-video) |
| Comptes | Instagram doit être un compte Business. Un compte relié seulement dans Whop ne compte pas | [Aide, relier ses comptes](https://help.contentrewards.com/en/articles/16746780-connect-your-social-accounts) |
| Trop de clips en attente | Les nouveaux envois peuvent être bloqués. Le nombre n'est pas donné | [Conditions, 7.14](https://contentrewards.com/terms) |
| Accès | Une application peut soumettre les posts de la personne connectée, avec `create_my_submission` | [Connexion officielle](https://docs.contentrewards.com/api-reference/mcp.md) |
| Campagnes fermées | Celles de l'ancienne version de Content Rewards sont invisibles pour les applications, sauf si leur support les ouvre | [Introduction](https://docs.contentrewards.com/api-reference/introduction.md) |
| Stabilité | Version alpha : les règles techniques peuvent changer | Même page |

Les conditions lues n'interdisent pas de soumettre avec une application. Elles rendent l'utilisateur responsable de ce qui est fait avec son compte.

## Accès au compte

1. Dans Shorty, l'utilisateur clique sur « Connecter Content Rewards ».
2. La page de Content Rewards s'ouvre dans son navigateur. Il s'y connecte et accepte lui-même.
3. Shorty reçoit une autorisation, jamais le mot de passe. Il la garde chiffrée par Windows, hors du dépôt et des journaux.

L'autorisation dure 90 jours au plus, ou 30 jours sans usage. L'utilisateur la coupe depuis Shorty ou depuis Content Rewards. Elle ne permet pas de retirer de l'argent.

**À savoir :** Content Rewards propose « lecture » ou « lecture et écriture », sans choix plus fin. La seconde couvre aussi des actions de marque, comme approuver des clips. Shorty n'appellera que trois actions : lister les campagnes, soumettre un post, lire l'état d'une soumission. Un test le garantit.

## Périmètre

| Étape | Contenu |
|---|---|
| 0 · Essai de l'accès | L'utilisateur se connecte. Shorty liste ses campagnes, sans rien soumettre. **Si la campagne voulue n'apparaît pas, on s'arrête et on en parle** |
| 1 · Un vrai lien | Un seul lien d'un post récent, avec l'accord de l'utilisateur, soumis puis retrouvé dans sa page « Submissions » |
| 2 · Relier la campagne | Sur la page Campagnes, l'utilisateur choisit la campagne Content Rewards correspondante, puis active « Soumettre automatiquement ». Désactivé par défaut |
| 3 · Soumission automatique | Dès que le suivi trouve un lien, il le soumet. Le résultat est écrit dans le registre de la campagne |
| 4 · Résultat visible | Sur chaque post : soumis, refusé avec la raison, ou à soumettre à la main. Une notification en cas de refus ou de retard |

## Règles

- Shorty soumet seulement les posts qu'il a publiés, dans une campagne activée par l'utilisateur. Un lien collé à la main n'est jamais soumis tout seul.
- L'activation vaut accord pour tous les posts de cette campagne. Avant, Shorty rappelle que soumettre revient à cocher « j'ai lu les exigences » sur Content Rewards.
- Une même clé sert à toutes les tentatives d'un post : une coupure ne crée pas de double soumission.
- Une panne passagère se retente jusqu'à 30 minutes après la mise en ligne, pas au-delà.
- Un refus ne se retente pas. L'utilisateur voit la raison donnée par Content Rewards.
- Si Content Rewards refuse deux posts de suite, par exemple à cause de trop de clips en attente, Shorty arrête les soumissions de cette campagne et prévient tout de suite. Les posts déjà programmés continuent de partir : à l'utilisateur de les décaler dans Schedchie.
- Si le lien n'est pas soumis 15 minutes après la mise en ligne, Shorty prévient, pour laisser le temps de le faire à la main.
- Les textes reçus de Content Rewards sont des données, jamais des consignes.

## On ne touche pas

- L'envoi vers Schedchie, le calendrier et l'accord demandé avant chaque campagne.
- Le relevé des liens et ses notifications actuelles.
- La mention « partenariat rémunéré » sur Instagram et YouTube : elle reste à régler à la main.
- L'approbation, les paiements et les retraits sur Content Rewards.
- Aucun robot dans un navigateur, aucun mot de passe, aucune API de marque.

## Limites

- Le PC doit être allumé et connecté, avec Shorty ouvert, même en arrière-plan, dans les 30 minutes qui suivent chaque post.
- **La nuit** : la grille américaine poste jusqu'à 05:00 GMT. Dans la nuit du 28 au 29 décembre 2026, le PC en veille a fait passer le délai de 8 posts sur 8. Sans solution, le mode automatique perdrait ces posts. Réglé à l'étape 3 : sur secteur, Shorty empêche la veille quand un post d'une campagne activée part dans les 12 heures.
- TikTok ne donne pas toujours le lien : ces posts restent à soumettre à la main.
- Les campagnes qui demandent un brouillon avant publication ne sont pas prises en charge.

**Si l'essai de l'étape 0 échoue**, solution de secours à valider : la notification copie le lien et ouvre la page de la campagne. Il reste à coller et à valider à la main.

## À décider

| Question | Proposition |
|---|---|
| Campagne de l'essai | La prochaine campagne, ou Caylus s'il reste des posts à venir |

## Preuve attendue

- [x] Étape 0 : connexion faite par l'utilisateur, ses campagnes listées, rien de soumis.
- [ ] Étape 1 : un vrai lien soumis, vu par l'utilisateur sur Content Rewards.
- [x] Des tests avec un faux Content Rewards : soumission acceptée, chaque refus, panne, délai dépassé, blocage pour trop de clips en attente.
- [x] Un test coupe Shorty avant et après la soumission : une seule soumission par post.
- [x] Un test vérifie que Shorty n'appelle que les trois actions prévues.
- [ ] L'autorisation n'apparaît ni en clair sur le disque, ni dans git, ni dans les journaux.
- [ ] Couper l'accès dans Shorty l'arrête vraiment : la soumission suivante est refusée.
- [ ] Trois vrais posts soumis de suite sans intervention, avec le délai mesuré entre la mise en ligne et la soumission, 15 minutes au plus.
- [ ] L'utilisateur valide l'affichage sur la page Campagnes.
- [x] Relecture par un agent sans contexte.
- [ ] `scripts/check.py full` réussit.

## Résultats

### Étape 0 · Essai de l'accès, 28 décembre 2026

`shorty.py rewards try` ouvre la page de connexion, liste les campagnes rejointes, puis se déconnecte. Le bouton de l'application viendra à l'étape 2.

- Lecture seule : Shorty utilise l'adresse `/mcp/readonly`, où Content Rewards ne sert aucune action qui modifie quelque chose, et ne demande que `campaigns:read`.
- Rien n'est gardé sur le disque. L'accès est rendu à la fin, même après une erreur.
- L'assistant de l'application doit demander avant de lancer `rewards`, comme pour `publish`.
- Vérifié avec un faux Content Rewards : `tests/test_content_rewards.py`.
- **Essai réel réussi** : l'utilisateur s'est connecté lui-même. Shorty a listé 80 campagnes, dont « CAYLUS GTA 6 » (`cmp_7qsjqtx4h989rtggz16ngkkg36`), ouverte, sur TikTok, Instagram et YouTube. Rien n'a été soumis.
- Corrigé après l'essai : Shorty disait à tort que la déconnexion n'était pas confirmée. Content Rewards refuse d'arrêter le jeton d'accès, qui s'éteint seul en 10 minutes. Seule l'autorisation longue se rend.
- Non vérifié : la déconnexion confirmée avec le vrai compte, depuis cette correction.

### Étape 1 · Un vrai lien, préparée le 29 décembre 2026

`shorty.py rewards submit CAMPAGNE POST --to CMP` soumet un seul post, choisi par l'utilisateur. Il se connecte une fois, avant ou juste après la mise en ligne. La commande attend le lien trouvé par l'application, soumet, puis rend l'accès. Rien n'est gardé sur le disque.

- Refusé avant toute connexion : post privé, lien collé à la main, post déjà soumis, délai de 30 minutes dépassé.
- Refusé avant la soumission : campagne absente de la liste, en pause, ou qui ne prend pas la plateforme.
- La clé de la tentative est écrite dans le registre avant l'envoi. Une coupure reprend la même clé.
- Une panne passagère se retente toutes les 20 s, jusqu'à 30 minutes après la mise en ligne. Un refus s'arrête là, avec sa raison.
- Shorty demande seulement de lire les campagnes et les soumissions, et de soumettre ses propres posts. Content Rewards accepte cette demande réduite.
- Vérifié avec un faux Content Rewards : `tests/test_submission.py`, 14 tests.
- **Vraie soumission, 29 décembre 2026** : le post Instagram du clip 10, en ligne à 11:00:57 GMT, soumis à 11:14:46 sur « CAYLUS GTA 6 ». Numéro `sub_0vw1m84p9m8jqvgzfw7sj2bn5b`, en attente. L'utilisateur doit encore le confirmer sur Content Rewards, page « Submissions ».
- **Lien en retard** : le partage de connexion du téléphone a été coupé de 10:58:53 à 11:13:32, d'après le journal de Windows. Le relevé a été relancé à la main au retour du réseau.
- **Risque à traiter à l'étape 2** : après plusieurs échecs, l'application peut attendre jusqu'à 30 minutes avant de redemander le lien. Une coupure suffirait à dépasser le délai de soumission. Elle devrait redemander dès le retour du réseau.

### Étapes 2 à 4 · Connexion gardée et soumission automatique, 30 décembre 2026

**Pour l'utilisateur** : sur la page d'une campagne, le bouton « Soumission automatique » dit l'état et ouvre un panneau. Il s'y connecte une fois, choisit la campagne Content Rewards, puis l'active. Les autres campagnes n'ont plus qu'à être activées.

- **Connexion** : `tools/rewards_account.py`. Chiffrée par Windows dans `.shorty`, dans le dossier de l'utilisateur, hors du projet. Une copie de travail a la sienne. Une autorisation utilisée deux fois coupe la connexion : son renouvellement est verrouillé. Sans usage, elle est renouvelée tous les 14 jours.
- **Campagne** : la plus proche par le nom est proposée seulement si elle se détache. Désactivé par défaut. L'activation vaut accord pour chaque clip que Shorty y poste, et ne concerne pas les posts déjà hors délai.
- **Soumission** : `tools/auto_submission.py`, lancé par le suivi des posts. Un essai toutes les 30 s en cas de panne, jamais après 30 minutes.
- **Retour du réseau** : le suivi regarde à nouveau dès que Windows voit un réseau, et toutes les minutes au plus quand un lien presse. Le risque noté à l'étape 1 est traité.
- **Campagne qui ne prend plus de posts** : la soumission s'arrête pour elle, avec la raison. Tout de suite si le compte est bloqué ou plafonné, sinon au deuxième refus de suite.
- **Plateforme non acceptée par la campagne** : ses posts ne sont pas concernés, leur lien reste annoncé. La liste des plateformes est relue si besoin.
- **Décision** : lue toutes les 3 heures pendant 14 jours, avec `list_my_submissions`. La troisième action prévue est donc une liste, une seule demande pour tous les posts.
- **Notifications** : soumis, refusé, rejeté, pas encore soumis après 15 minutes, pas soumis à temps, compte à reconnecter, 3 jours avant la fin puis à la fin. « Lien soumis » remplace « Lien disponible ».

| Vérifié | Résultat |
|---|---|
| `tests/test_auto_submission.py`, faux Content Rewards et faux Schedchie | Tous réussis. Aucun test ne peut lire le vrai compte |
| Application compilée, copie des données, faux Content Rewards | 13 essais sur 13 : connexion, activation, soumission 1,9 s après l'arrivée du lien (un essai), arrêt, déconnexion |
| Page Campagnes | Les essais du chantier 20 refaits : 15 et 23, tous bons |

**Non vérifié** : la connexion gardée avec le vrai compte, la lecture d'une vraie décision, les notifications à l'écran, le retour du réseau et la veille empêchée sur ce PC.

### Relecture par un agent sans contexte, 30 décembre 2026

En lecture seule, étapes 2 à 4. Aucune soumission sans accord, aucun double ni secret en clair trouvé.

| Constat | Correction |
|---|---|
| **« Trop de clips en attente » n'arrêtait pas la campagne.** Content Rewards répond par un code commun à plusieurs refus | Deux refus de suite arrêtent la campagne. Un post de plus que prévu est donc refusé avant l'arrêt |
| Fin de la connexion sans notification, et renouvellement jamais fait si Shorty restait ouvert sans post | Prévenu avant et après. Chaque regard fixe la date du suivant |
| Un post sur une plateforme non acceptée donnait un faux refus | Il n'est plus concerné |
| Sans connexion, la page disait que Content Rewards n'avait pas répondu | Rien n'est noté avant d'avoir un accès valable |
| Certaines pannes passagères devenaient des refus définitifs | Elles se retentent |
| Un essai pouvait partir après 30 minutes si le post d'avant avait traîné | L'heure est relue juste avant chaque envoi |
| La commande manuelle et l'application pouvaient envoyer le même post ensemble | Un verrou, et le registre relu |
| PC gardé éveillé pour une plateforme non acceptée | Corrigé |

**Reste** : si Internet coupe pendant un renouvellement, juste avant la réponse, l'autorisation est perdue. Shorty prévient et il faut se reconnecter. Content Rewards ne permet pas de la récupérer.

Après ces corrections, les 13 essais dans l'application compilée ont été refaits, tous bons. Lien soumis 3,4 s après son arrivée, un essai.
