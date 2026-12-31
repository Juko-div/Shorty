# Shorty Studio · Vision produit et contraintes d’architecture

[Tableau de bord](../README.md) · [Feuille de route](../ROADMAP.md) · [Architecture moteur](ARCHITECTURE_CIBLE_SHORTY.md)

**Statut** — Vision à long terme, hors du programme actif. Priorité à la [feuille de route](../ROADMAP.md). Les interfaces et performances ci-dessous restent à prototyper. Le Studio natif est distinct des outils web locaux déjà présents.

## Scénario de référence

Un créateur demande cinq extraits dans le chat. Il en ouvre un depuis la galerie, raccourcit son titre à la souris, ajoute une musique puis demande à l’agent de baisser la musique sous les paroles. Il compare deux variantes, annule uniquement la dernière intervention et exporte la révision choisie. Après redémarrage, il retrouve le montage et ses sources sans relire le chat.

| Espace | Première expérience utile | À préserver en changeant de vue |
|---|---|---|
| Chat | Joindre des sources, choisir un agent disponible, suivre les tâches, examiner une proposition et ses aperçus | Projet, révision de base, sélection, limites du brief |
| Éditeur | Lecteur, timeline avec pistes, poignées de durée, inspecteur des propriétés, annulation et commande en langage naturel | Position de lecture, sélection, modifications non validées |
| Galerie | Parcourir les productions et variantes par campagne, ouvrir la bonne révision, retrouver les exports | Lien export → révision → projet → médias |

La galerie commence par un index local reconstructible. Un MP4 détaché du projet reste lisible, mais ne suffit pas à reconstruire un montage. La conversation explique les choix. Le document de projet porte les opérations.

## Décisions à respecter dès la construction du moteur

| Choix | Conséquence concrète | Quand réexaminer |
|---|---|---|
| Même commande pour humain, agent et script | Cible stable, révision attendue, simulation, validation, diff et historique communs. Un geste continu produit une seule révision | Si un scénario de collaboration simultanée exige une fusion plus fine |
| Projet indépendant de l’interface | Séparer les pistes et effets durables du zoom, de la sélection et de la tête de lecture. Le montage manuel fonctionne hors ligne | Si le partage d’un espace de travail devient un besoin |
| Évaluation temporelle commune | Le lecteur et l’exporteur partagent la géométrie, les courbes et les règles de temps. Comparer leurs sorties sur les mêmes instants | Si un backend exige une approximation visible, la signaler dans l’aperçu |
| Deux chemins d’exécution | Aperçu interactif à partir de médias décodés et proxies. Export haute qualité depuis les originaux vérifiés | Mesurer erreurs de synchronisation et différences de couleur à chaque nouveau backend |
| Contrat indépendant du langage | Messages structurés versionnés pour les commandes et événements. Garder les pixels et l’audio hors JSON | Mesurer le coût du transport avant d’ajouter mémoire partagée ou liaison native |
| Intégrations facultatives | Isoler authentification, capacités, sessions et coûts par fournisseur. Ne jamais dépendre d’un compte IA pour modifier un titre | Vérifier l’interface et les droits de chaque fournisseur avant intégration |

## Trajet d’une interaction

~~~mermaid
flowchart LR
    Chat[Chat et agents] --> Cmd[Commandes validées]
    SDK[SDK et CLI] --> Cmd
    Editor[Éditeur] -->|Geste terminé| Cmd
    Cmd --> Doc[Projet et révisions]
    Doc --> Eval[Évaluation temporelle]
    Editor -->|Geste en cours| Draft[Brouillon local]
    Draft --> Eval
    Eval --> Preview[Lecture et composition rapide]
    Doc --> Export[Plan résolu et export]
    Export --> Gallery[Galerie]
    Gallery -->|Ouvrir une révision| Editor
~~~

Lors d’un glissement, afficher le brouillon sans écrire sur disque à chaque mouvement. À la fin, vérifier la révision et publier une transaction. Si l’agent a modifié la même cible, conserver le brouillon et afficher le conflit. Annuler le geste ne doit laisser aucune révision. Une réponse d’aperçu obsolète ne doit jamais remplacer l’image la plus récente.

## Capacités créatives à construire par étapes

| Besoin | Primitive partagée | Cas à tester |
|---|---|---|
| Musique et SFX | Occurrence audio, gain, fondus, enveloppe et ancrage temporel | Une musique continue franchit une coupe sans saut. Un SFX attaché à un mot suit le mot après déplacement |
| Baisse de musique sous la voix | Enveloppe calculée à partir de la parole puis modifiable | Conserver le dialogue intelligible et éviter les variations brutales |
| B-roll | Source indépendante, rectangle, ordre et politique audio explicite | L’illustration remplace l’image en gardant la voix principale |
| Titres, sous-titres et typographie cinétique | Texte, polices identifiées, temps local, courbes et styles réutilisables | Un aperçu qui commence en milieu d’animation conserve la phase |
| Motion graphics et transitions | Propriétés animables, masques, composition et marges autour des coupes | Une transition modifiée invalide aussi les images voisines nécessaires |
| Color grading | Pile ordonnée, espace couleur déclaré, intensité et références aux LUT | La correction du clip laisse le texte superposé intact. Vérifier le SDR avant tout engagement HDR |

Les assistants proposent des opérations décrites par le moteur. Ils ne génèrent pas de filtre arbitraire dans le fichier projet. Toute action payante, publication ou transmission de média doit respecter le choix explicite de l’utilisateur. MCP expose les outils Shorty. La connexion au compte d’un fournisseur relève d’un adaptateur distinct.

## Prototype technique à départager

Rust et [GPUI](https://gpui.rs/) sont les premiers candidats pour la fenêtre native. Vérifier [la cible Windows](https://gpui.rs/docs/platforms/windows/) sur l’i5-8250U, l’UHD 620 et les 8 Go de RAM. Garder Python pour les capacités déjà utiles et FFmpeg pour l’export. Tester un processus local persistant de contrôle avec messages sur entrée et sortie standard. Éviter un démarrage Python par image, un appel IA par geste et le transport des pixels en base64.

Premier essai sur une fenêtre unique, un proxy local, un titre mobile et une piste son. Relever le temps d’ouverture, les images perdues, la latence geste → affichage au 95e percentile, les copies mémoire, la dérive son/image et les pics mémoire du processus graphique et des enfants. Mesurer au repos et pendant un export. Tester également l’annulation de déplacements rapides.

Objectifs exploratoires sur ce PC, à confirmer avant de choisir la technologie :

- Interface seule au repos sous 150 Mio et 2 % CPU, démarrage à froid sous 2 s.
- Lecture proxy 360p à 720p à 24–30 i/s, interface visant 60 i/s, retour visuel sous 50 ms au 95e percentile pour un déplacement local.
- Aucun réencodage pendant un geste. Mesurer les écarts de cadence et la pression mémoire sur dix minutes de lecture.

Si la copie des images domine le coût, tester d’abord un autre chemin de présentation vidéo. Si l’interface reste le facteur limitant, comparer un second framework sur la même scène. Le prototype doit pouvoir être supprimé sans modifier le format des projets.

Pour le chat, étudier [Codex App Server](https://learn.chatgpt.com/docs/app-server) en premier. Claude, Gemini, Antigravity et les modèles locaux restent des pistes à évaluer séparément. Aucune compatibilité avec un abonnement existant n’est présumée.
