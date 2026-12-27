# Chantier 15 · Publier une campagne et récupérer les liens

Validée par l'utilisateur le : 27 décembre 2026.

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

Le registre des publications vit dans le dossier de la campagne, pas dans `output/`. Il sert à la reprise, aux doublons et aux liens.

Le code tient dans un nouveau module et sa commande. Le runbook explique le parcours.

## Règles de sécurité

- Aucun post sans l'accord de l'utilisateur sur le calendrier complet. Un plan modifié après l'accord redemande un accord.
- Une règle ambiguë est posée à l'utilisateur, jamais devinée. Une légende corrigée est montrée avant et après.
- Shorty ne lit, n'affiche et n'enregistre aucun identifiant. L'utilisateur se connecte lui-même à Schedchie.
- Shorty ne supprime aucun post.

## Limites connues

- Un lien n'existe qu'une fois le post en ligne. Il faut relancer `publish links` après, à la demande ou par une tâche programmée de Claude.
- Schedchie annonce que certains posts TikTok n'auront jamais de lien public. Ils sont marqués « à copier depuis TikTok ».
- TikTok et Instagram ont des réglages de partenariat rémunéré. L'étape 0 dit si Schedchie les propose. Sinon, le sous-agent signale les clips à régler à la main.

## On ne touche pas

- Le rendu, les clips et les légendes que Shorty génère.
- `POSTS.md` : les corrections vont dans le plan, pas dans ce fichier.
- L'application du chantier 13. Un bouton « Publier » viendra plus tard si besoin.
- Le dépôt des liens sur le site de la campagne, les réponses aux commentaires et les statistiques.

## À trancher par l'utilisateur

| Question | Proposition |
|---|---|
| Visibilité des posts | Publique partout, sauf les essais |
| Rythme sans consigne | 3 posts par jour et par compte, heures proposées dans le calendrier |
| Fuseau horaire | Le PC est réglé sur UTC : l'utilisateur donne le sien |
| Premier essai réel | Les 20 clips Caylus |

## Preuve attendue

- [x] Étape 0 : un clip local envoyé par commande, publié en privé, son état relu.
- [ ] Des tests pour chaque refus de `publish check`, sans appeler Schedchie.
- [ ] Un test coupe l'envoi au milieu d'un lot : la reprise ne crée aucun doublon.
- [ ] Un plan modifié après l'accord est refusé.
- [ ] Sur les 20 clips Caylus, le sous-agent répartit « première moitié TikTok, l'autre Instagram » : 10 et 10, sans oubli.
- [ ] Trois fautes glissées dans une copie du `POSTS.md` Caylus (mention absente, hashtag absent, mention YouTube au mauvais endroit) sont toutes trouvées.
- [ ] Un même clip The Iced Coffee Hour préparé pour YouTube et Instagram : deux textes, chacun avec ses mentions, aucune de l'autre plateforme.
- [ ] Une règle propre à une plateforme l'emporte sur la règle commune, et une plateforme sans règle propre est signalée.
- [ ] Un vrai post par plateforme reliée, accepté par l'utilisateur, et son lien ouvert dans un navigateur.
- [ ] Le tableau des liens d'une vraie campagne, validé par l'utilisateur.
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
