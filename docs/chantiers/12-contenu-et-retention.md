# Chantier 12 · Contenu : hook, rétention, règles de campagne

Validée par l'utilisateur le : 24 décembre 2026, pour l'étape A, avec deux changements : la note sur 100 disparaît, et les conditions d'engagement ne sont pas suivies.

Demandé par l'utilisateur le 24 décembre 2026. Il passe avant la suite du chantier 8, mis en pause : les SFX automatiques de l'essai ne lui conviennent pas.

## But

Des clips qu'on a envie de regarder jusqu'au bout : une première phrase qui accroche, aucun passage mou, une durée juste, et toutes les règles de la campagne respectées.

## Constat du 24 décembre 2026

Mesuré sur les mots de 112 clips déjà choisis (doublons de plans compris), avec leur transcription.

- Durée médiane de 25 s. La parole commence presque toujours tout de suite. Ces deux points vont bien.
- Le hook est contrôlé par une liste de mots faibles, comme « and » ou « so ». « Let's turn on our blinkers » passe sans alerte.
- La note sur 100 mesure la propreté du plan. Elle ne dit rien de l'intérêt du clip.
- Le curateur juge son propre choix. Personne ne relit avec l'œil de quelqu'un qui découvre le clip.
- Un clip est un seul bloc continu de la source. On ne peut ni retirer un passage mou au milieu, ni ouvrir sur le moment fort.
- Les règles d'un brief sont du texte libre.

## Périmètre

**Étape A, sans toucher au rendu**

- Réécrire les règles de choix (`.agents/skills/kallaway-shortform/`, `docs/agents/shortform-curator.md`, `tools/editorial_policy.py`) : la première phrase doit poser l'enjeu sans l'aide du titre, un fait nouveau arrive régulièrement, le clip s'arrête juste après la chute.
- Retiré le 28 décembre 2026, voir Résultats : ajouter un relecteur sans contexte. Il reçoit les mots du clip, le titre et les règles de la campagne, puis dit à quelle seconde il partirait et pourquoi. Un clip refusé est recoupé ou abandonné.
- Retirer la note sur 100 du contrôle des coupes.
- Transmettre toutes les règles utiles du brief au curateur et à l'agent qui monte.
- Transformer ces règles en liste à cocher, clip par clip, avant la livraison.

**Étape B, seulement si l'étape A en montre le besoin**

- Un clip fait de plusieurs morceaux de la même source : retirer un passage mou, ouvrir sur le moment fort. Cela touche au montage et au rendu, avec sa propre validation.

## On ne touche pas

- Rendu, sous-titres, sons et couleur à l'étape A.
- Le sens des paroles : un morceau retiré ne doit jamais faire dire autre chose à la personne.

## Preuve attendue

- [ ] Chaque clip livré a sa liste de règles cochée.
- [ ] L'utilisateur regarde les clips et dit lesquels il publie.

## Résultats

Étape A codée le 24 décembre 2026, pendant que le chantier 8 restait ouvert, à la demande de l'utilisateur.

- La note sur 100 est retirée partout. Les erreurs et les alertes restent.
- `tools/campaign_rules.py` écrit toutes les règles du profil une seule fois. Le curateur, le relecteur et la réponse de `campaign run` les reçoivent, et `checklist.md` les donne à cocher clip par clip.
- `tools/reader.py` bloque le rendu d'un nouveau lot tant qu'un agent neuf n'a pas lu les clips. Les lots déjà commencés ne changent pas.
- Premier essai du relecteur sur les trois clips Caylus livrés, sans les images : clip 1 gardé, clip 2 à recouper (il part à 10 s, la même phrase revient cinq fois), clip 3 à recouper (il part à 20,9 s, après la chute). L'avis de l'utilisateur manque encore.
- Non vérifié : une campagne complète avec ces règles.

**Relecteur retiré le 28 décembre 2026**, sur demande de l'utilisateur : « il n'y a pas de second agent de vérification. Faut le retirer. […] le sous-agent qui doit choisir les trucs vérifie déjà. S'il y a quelque chose à vérifier, je le ferai moi-même. »

- `tools/reader.py` et `docs/agents/shortform-reader.md` sont supprimés. Un plan approuvé passe directement au rendu. Dans les anciens lots, la demande de relecture est ignorée.
- Les trois tests du relecteur partent avec lui. Les deux tests des règles de campagne restent, dans `tests/test_campaign_rules.py`.
- Les règles du brief et les contrôles techniques du plan ne changent pas.

Retrait maximum convenu : 3 tests
