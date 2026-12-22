# Piloter Shorty 3 sur Windows

Une seule installation du moteur sert à tous les agents. Depuis la racine active, utiliser la CLI directement ou enregistrer le processus MCP local. Ne pas charger le film entier dans le contexte d’un agent pour corriger un titre.

## Cadrage d’un projet

Consulter [les opérations de cadrage](../SHORTY3_ENGINE.md#cadrage-modifiable) et la révision par `project framing list`. Privilégier une correction locale à une nouvelle analyse. Restaurer le cadrage seul avec `project framing restore`. Le centrage des sous-titres est une opération distincte.

## Sous-titres d’un projet

Consulter [le contrat](../SHORTY3_ENGINE.md#sous-titres-modifiables). Commencer par `project subtitles list PROJET --limit 20`. Utiliser la révision courante pour toute modification. Pour annuler uniquement les sous-titres, choisir `project subtitles restore`. La commande globale `project restore` rétablit aussi les autres pistes. Voir les [corrections ciblées avec MCP](../SHORTY3_ENGINE.md#corrections-ciblées-avec-un-agent).

## Prise en main

~~~powershell
$python = (Resolve-Path .venv/Scripts/python.exe).Path
$server = (Resolve-Path scripts/shorty3_mcp.py).Path
& $python shorty.py project capabilities
$film = 'output/shorty3_validation/pilote/projet.json'
& $python shorty.py project validate $film
& $python shorty.py project review $film --start 31 --duration 5 --mode preview
~~~

Le serveur utilise des entrées et sorties standard UTF-8. Fournir les deux chemins absolus ci-dessus à un client qui ne démarre pas dans ce dossier. Vérifier les outils réellement exposés par `tools/list`. Une commande CLI ne garantit pas son exposition en MCP. Le lanceur fixe le répertoire de travail et le calcul local. Il ne démarre aucun service HTTP. Il accède aux fichiers avec les permissions du processus hôte. N’utiliser que des projets et des sources de confiance.

## Connexion facultative par client

Utiliser seulement le bloc qui correspond au client voulu, après définition de `$python` et `$server`. Les commandes d’ajout enregistrent une configuration persistante dans le client concerné. Les profils de validation de ce dépôt sont isolés dans `temp/shorty3-clients`.

**Codex**

~~~powershell
codex mcp add shorty3 -- $python $server
codex mcp get shorty3 --json
~~~

**Claude Code**

~~~powershell
claude mcp add --scope local shorty3 -- $python $server
claude mcp get shorty3
~~~

**Antigravity CLI**

~~~powershell
agy mcp add --type stdio shorty3 -- $python $server
agy mcp list
~~~

**OpenCode 2**

Le fichier `opencode.json` de ce dépôt déclare le serveur dans `mcp.servers.shorty3`. Ouvrir OpenCode depuis la racine de Shorty. Contrôler sa découverte avec `opencode mcp list`. Si le client ne le signale pas, garder la CLI directe et vérifier le profil actif avec `opencode debug config`. Dans un autre dépôt sans cette configuration, l’ajout se fait par `opencode mcp add shorty3 -- $python $server`.

Si la liste est vide juste après le démarrage, attendre quelques secondes puis répéter la commande dans le même dossier en gardant le service actif. Sur le poste de validation, la seconde lecture a confirmé la connexion.

## Du scénario à un projet modifiable

L’agent écrit un [storyboard JSON](../../demos/dernier_pourcent/story.json). Chaque scène comporte un titre court et peut préciser un texte à dire, une couleur, une durée minimale et une image locale. Pour une image, renseigner aussi `origin` et `usage`. La durée finale est calculée à partir des prises réelles et du temps de lecture.

~~~powershell
& $python shorty.py story demos/dernier_pourcent/story.json output/exemple/film.json
& $python shorty.py project preview output/exemple/film.json --output output/exemple/aperçu.mp4
~~~

L’outil MCP `story` prend les chemins `script` et `project`. Le modèle vocal français Kokoro utilise les ressources du [guide d’installation](../../demos/dernier_pourcent/README.md). Les valeurs `sapi` et `none` permettent respectivement d’essayer la voix Windows ou de composer un film sans voix. Le projet produit utilise les mêmes pistes qu’un montage manuel. Conserver le répertoire de prises voisin du JSON. Prévoir un nom de sortie neuf pour une nouvelle création et passer par `apply` pour les révisions.

## Déroulement d’une production

- Lire la [direction éditoriale](DIRECTION.md). Pour une campagne historique, suivre le [runbook](../../RUNBOOK.md). Pour un montage multipiste, lire le [contrat de projet](../SHORTY3_ENGINE.md).
- Idée seule ou script fourni. Écrire le récit et ses repères de mise en scène. Chercher les faits et les ressources avec les outils de l’agent qui sont autorisés. Préparer les graphiques et la voix localement. Le [pilote](../../demos/dernier_pourcent/README.md) montre comment assembler une fiction sans vidéo en entrée.
- Vidéo existante. Transcrire localement, relever les plages utiles avec les commandes de curation et contrôler leurs bornes. Pour réutiliser les plages d’un ancien plan approuvé, lancer `& $python scripts/shorty3_import.py ancien.json nouveau.json --clips 2 1`. Les indices partent de 1. Cette copie réordonne les plages et les mots. Le cadrage, les titres et les sous-titres avancés de l’ancien plan restent à revoir. Le chemin historique reste disponible pour une restitution à l’identique.
- Écrire les décisions de montage en JSON dans une copie de travail à côté du projet. L’agent fait les choix créatifs et appelle les outils. Les renseignements nécessaires au prochain agent doivent se trouver dans le projet. Éviter d’envoyer au modèle distant les médias originaux par défaut.
- Exécuter `validate`, puis `review` avec une fenêtre de 30 secondes maximum. Employer `words` pour les mots horodatés fournis par les éléments de piste, `frame` pour une image, `audio` pour le mix et `preview` pour le raccord. Le cache local est régénérable. Il n’intervient pas dans l’export depuis les originaux.
- Pour une révision, appeler `open` sur le projet, relever sa révision et appliquer la copie avec `apply`. En cas de conflit, rouvrir la révision récente avant de modifier. Pour un rendu long, utiliser `start` puis conserver le chemin de tâche pour `status`. L’agent suivant peut suivre le travail dans un nouveau chat.
- Livrer le MP4 vérifié et son dossier de projet. Une connexion au protocole ne prouve ni l’écoute de la bande-son ni la qualité éditoriale. Consigner les contrôles effectués.

## Essai de passage de relais

Travailler sur une copie du JSON dans le même dossier pour garder les chemins relatifs. Un agent prépare une nouvelle entrée. Un autre vérifie seulement la coupe concernée, puis annule la modification. Le troisième confirme que les pistes correspondent à l’état de départ. Le quatrième demande le rendu avec un nouveau nom de fichier.

~~~powershell
& $python shorty.py project open $film
& $python shorty.py project history $film
# Exemple sur un projet à la révision 0 avec une proposition déjà vérifiée
& $python shorty.py project apply $film proposition.json --revision 0 --summary 'Ajuster le premier plan'
& $python shorty.py project review $film --start 0 --duration 5 --mode audio
& $python shorty.py project restore $film 0 --revision 1
~~~

Un fichier de tâche conserve son état sur disque. Une reprise d’encodage repart du début. Conserver les originaux et les médias générés. Une restauration du plan ne peut pas rétablir un fichier effacé.
