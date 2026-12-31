# Publier et récupérer les liens

Rien ne part sans l’accord de l’utilisateur.

Pour une demande comme « programme les 15 clips toutes les 2 h sur l’Instagram 32tokens », confie au [sous-agent shorty-publisher](agents/shorty-publisher.md) la demande mot pour mot, la campagne, le dossier des clips et le fuseau horaire. Il relit le brief, dresse les règles de chaque plateforme, corrige les textes et écrit `campaigns/<id>/publications/<date>-<sujet>/plan.json`. Il ne publie rien.

Montre ensuite à l’utilisateur le calendrier complet, les textes corrigés avec avant et après, les questions et les règles absentes du profil. Reporte ses réponses en redonnant le plan au sous-agent. Une règle s’ajoute au profil seulement après son accord.

Contrôle ensuite le plan. La commande n’envoie rien et n’appelle pas Schedchie :

```powershell
& ./.venv/Scripts/python.exe shorty.py publish check campaigns/ID/publications/DATE-SUJET/plan.json
```

- `ready` vaut `true` quand rien n’empêche l’envoi. Sinon, `problems` donne chaque refus, sa raison et les posts touchés, et la commande sort avec le code 1.
- Sont refusés : fichier absent, compte manquant, plateforme non autorisée par le plan ou par le profil, mention ou hashtag manquant ou mal placé, texte trop long, date passée, clip déjà envoyé sur ce compte, règle non jugée et question bloquante sans réponse.
- `calendar` donne le calendrier à montrer, `fingerprint` l’empreinte de tout ce qui partirait : clips, comptes, textes, et dates ou rythme.
- `pace` est le rythme du plan, sans heures fixes : par défaut un post par heure sur Instagram, avec une pause la nuit à New York, et « à la main » sur YouTube (0 minute). Les heures de `calendar` sont alors celles d’un envoi immédiat : dis à l’utilisateur que le premier post part environ 5 minutes après son oui. Un post « à la main » a `held` à `true` et aucune heure : il est « En attente » dans l’application, et l’utilisateur le fait partir depuis la page Campagnes de l’application. Ne le fais jamais partir à sa place.
- `paused` dans `problems` : l’utilisateur a mis la campagne, ou les comptes des posts cités, en pause. Dis-le lui et attends. Lui seul la reprend, depuis la page Campagnes de l’application.
- `reminders` ne bloque pas : questions facultatives et hashtags du profil absents d’un post.
- Le contrôle connaît les posts envoyés par Shorty pour cette campagne, pas ceux publiés ailleurs. Le sous-agent les cherche dans Schedchie.
- Il ne vérifie la place d’une mention que si le plan la décrit dans `check`. Il ne juge ni l’image, ni le son, ni le ton.

**Programmer.** Seulement après un oui de l’utilisateur au calendrier complet, avec l’empreinte de ce calendrier :

```powershell
& ./.venv/Scripts/python.exe shorty.py publish send campaigns/ID/publications/DATE-SUJET/plan.json --approved EMPREINTE
```

- Un seul oui suffit pour tout le lot. Si un texte, une date, un compte ou un clip change ensuite, l’envoi est refusé : montre le nouveau calendrier et redemande l’accord. N’utilise jamais une empreinte que l’utilisateur n’a pas acceptée.
- Avec un rythme, lance l’envoi dès le oui. Montre ensuite les heures définitives, données par `calendar` dans la réponse.
- Compte environ une minute par clip. Lance la commande en arrière-plan pour un lot.
- `done` vaut `true` quand tous les posts sont programmés. Sinon, `errors` dit pourquoi. Après une coupure, relance la même commande : les posts déjà programmés ne repartent pas. `in_doubt` demande d’attendre 5 minutes avant de relancer.
- Schedchie publie ensuite à l’heure, même PC éteint. Shorty ne supprime aucun post. L’utilisateur les déplace depuis la page Campagnes de l’application.
- Un post refusé à son heure repasse une seule fois derrière le dernier post prévu de son compte, au rythme de ce compte. L’application le fait seule. Sur un compte à la main, ou après un second échec, l’utilisateur décide.

**Relever les liens.** Quelques minutes après l’heure d’un post :

```powershell
& ./.venv/Scripts/python.exe shorty.py publish links ID
```

- La commande donne l’état et le lien de chaque post, et écrit le tableau `campaigns/ID/publications/LINKS.md`. `waiting` compte les posts dont on attend encore quelque chose.
- Schedchie garde sa lecture d’un compte pendant 5 minutes. Si un lien manque, attends ce délai avant de relancer.
- L’application Shorty, même fenêtre fermée, relève les liens toute seule et prévient avec une notification.
- Un post `failed` donne sa raison. Un post `missing` n’existe plus dans Schedchie alors que son heure est passée : il compte toujours comme publié.
- `warnings` signale une étape ratée après la mise en ligne, par exemple un premier commentaire.
