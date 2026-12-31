# Audit d’ingénierie de Shorty AI

> Document historique. Shorty 3 a été retiré le 23 décembre 2026, voir le [chantier 7](../chantiers/07-moteur-unique.md). Son code reste dans l’historique Git.

## Décision proposée

Je conserverais les deux produits dans un seul dépôt et un seul processus de pilotage local. Une campagne cherche les meilleurs extraits parmi des sources, un projet Shorty 3 révise un montage explicite. Ils ont besoin de décisions différentes, puis des mêmes garanties sur le temps, les médias et les exports.

La première chose à reconstruire est le passage entre « ce qu’on a décidé de monter » et « le fichier qu’on livre ». Aujourd’hui la CLI prend encore des décisions métier, le rendu en prend d’autres et le manifeste reconstitue une partie de ces décisions. Chaque nouvel effet multiplie les endroits où il faut penser à le reporter. Le coût se voit surtout à la deuxième demande du client, quand une modification locale peut déclencher un travail beaucoup plus large.

**Critère de succès principal** — minutes de calcul et minutes humaines par clip accepté après revue. Mesurer aussi le délai jusqu’au premier clip accepté. Un moteur qui exporte plus vite des extraits à refaire peut dégrader les deux.

## Trois cas qui orientent la refonte

### 1. Trois clips demandés, dix-huit décisions ouvertes

Dans chacun des lots locaux `gentle_monster_lacy_local` et `gentle_monster_lacy_v2`, le quota vaut 3 et il existe 18 requêtes pour 18 empreintes source distinctes par lot. Les états consultés attendent la curation. Cela ne prouve ni 18 transcriptions neuves ni 15 analyses inutiles. Explorer tout le catalogue peut être le bon choix éditorial.

L’explication est dans [campaign_run.py](../../tools/commands/campaign_run.py#L270). Chaque source passe dans la boucle, le reste est borné à au moins un et les décisions en attente passent avant le quota atteint. Avec 3 clips prêts et une quatrième source en attente, le lot peut donc rester en attente.

**Changement proposé.** Séparer le quota livrable, la couverture demandée et le budget d’exploration. Conserver par défaut le comportement exhaustif des campagnes existantes. Offrir un mode rapide qui classe les sources à partir des informations déjà disponibles, ouvre une petite vague de demandes puis élargit la recherche si la revue rejette des candidats. Exposer séparément `quota_met`, les sources restantes et les erreurs. Une source obligatoire manquante reste bloquante. Comparer les deux modes sur les mêmes briefs avec revue à l’aveugle pour quantifier la perte éventuelle de bonnes scènes tardives.

### 2. Trois exports prêts et trois autres versions à revoir

Le lot `hey_girls_kevin_vertical` déclare trois MP4 dans `source_01/clips`. Le script local `finish.py` aux lignes 73–84 assemble deux recadrages superposés, des sous-titres ASS personnalisés et l’audio des clips. Trois autres fichiers existent dans `review`. Je ne sais pas quelle version a été retenue. Ce cas montre qu’une variante utile peut sortir du suivi dès qu’un montage spécifique est nécessaire.

**Changement proposé.** Faire de cette variante le premier cas de migration. Une révision référence le clip parent, les plages source, deux rectangles de cadrage, les corrections de texte et le décalage audio. Elle possède un identifiant, une prévisualisation, une QA et une décision de sélection. La livraison pointe vers la révision approuvée. On doit pouvoir recréer les trois variantes depuis les données du projet, sans script dédié et sans retraiter la source entière. Vérifier d’abord ce que le plan de montage actuel sait déjà exprimer.

### 3. Une option explicite peut disparaître au dernier encodage

Dans [cutter.py](../../tools/cutter.py#L529), la base des styles composés utilise libx264 ultrafast CRF 14. Le choix d’encodeur demandé est transmis dans l’autre branche. Pour la sortie, [Editorial](../../tools/editorial_subtitles.py#L827), [Kinetic](../../tools/kinetic_subtitles.py#L550) et [Motion](../../tools/motion_subtitles.py#L1867) redemandent une sélection automatique. Sur une machine avec accélération disponible, `--encoder cpu` peut donc aboutir à un encodage matériel. Le manifeste inclut la demande, ce qui ne suffit pas à expliquer le fichier produit.

**Correction immédiate.** Résoudre une politique unique, la passer jusqu’au dernier processus et consigner l’encodeur effectif par passe, ses paramètres et la cause d’un repli. Tester sur une machine simulant QSV disponible avec CPU imposé, puis simuler un échec matériel. Distinguer une erreur d’encodeur d’une erreur de filtre avant de relancer le travail.

## Architecture que je construirais

### Diagnostic de couplage

Sur 59 fichiers Python étudiés (`shorty.py` et `tools/**/*.py`), 22 747 lignes physiques. Mesure par AST incluant les lignes de début et de fin. Ces tailles indiquent où lire. Le motif de refonte est le mélange des responsabilités.

| Point de passage | Observation | Décision |
|---|---|---|
| [Campagne](../../tools/commands/campaign_run.py#L65) | Reconstruit le parseur, fabrique des arguments pour analyze, prepare-captions et batch, ajoute des attributs, appelle args.func | Extraire des fonctions applicatives appelables directement, laisser argparse aux entrées |
| [Lot](../../tools/cli.py#L306) | 399 lignes dont une fonction interne de 221 lignes qui résout les options, teste le cache, prépare et rend | Isoler la résolution, la préparation et l’exécution d’un clip |
| [Coupe](../../tools/cutter.py#L82) | 641 lignes, 39 paramètres, analyse, composition, audio, processus et suppression des temporaires | Construire le plan avant de lancer les processus |
| Cadrage (retiré au chantier 23) | Analyse hybride de 359 lignes dans un module de 2 113 lignes | Séparer observations visuelles, choix des plans et génération des filtres |
| Shorty 3 | Validation, fenêtre de montage, aperçu, rendu et cache de scènes déjà disponibles | Réutiliser progressivement ces capacités après tests de parité |
| Entrées | Le routage story/project est aussi présent dans shorty.py | Garder un seul répartiteur et deux points d’entrée minces |

### Objets aux frontières, fonctions pour les calculs

Je choisirais un monolithe modulaire Python. Les classes sont utiles pour préserver des invariants et gérer une ressource qui a une durée de vie. Un arbre de classes par type de clip obligerait à combiner podcast, duo, style, langue et effets par héritage. Ces choix sont indépendants et doivent rester composables.

| Partie | Responsabilité et contrat |
|---|---|
| Entrées CLI, Studio, MCP | Convertir les données, appeler un cas d’usage, présenter une réponse. Aucun moteur ne réimporte la CLI |
| Campagnes | Gérer sources, contraintes, candidats, quota et décisions en attente |
| Projets | Gérer pistes, fenêtres, révisions et historique Shorty 3 |
| Domaine partagé | Valeurs immuables pour média, intervalle temporel, cadrage, calques, audio et spécification d’export |
| Services média | Lire les métadonnées, exécuter FFmpeg, charger les modèles, gérer les fichiers et les budgets de ressources |
| Livraison | Associer une révision au fichier vérifié, à son manifeste, à la QA et à la décision éditoriale |

**Contrat central proposé.** Une requête fige les options après application des valeurs par défaut, du profil, de la commande et du clip selon les précédences existantes. La préparation produit un plan résolu, sérialisable et versionné. Il contient le mappage temps source → temps de sortie, les ressources effectivement utilisées, les opérations ordonnées et les paramètres d’export. Le moteur renvoie un reçu décrivant l’exécution réelle. Conserver les bornes demandées et celles appliquées après ajustement. Distinguer les intervalles semi-ouverts et les bases de temps des pistes, arrondir aux images ou échantillons à la frontière du moteur.

Exemple de découpage proposé, à adapter aux types existants.

```python
@dataclass(frozen=True)
class RenderPlan:
    timeline: Timeline
    layers: tuple[Layer, ...]
    audio: AudioMix
    output: OutputSpec
    dependencies: tuple[AssetRef, ...]

class Renderer(Protocol):
    def render(self, plan: RenderPlan, destination: Path) -> RenderReceipt: ...
```

Le plan contient des valeurs immuables jusque dans ses collections. Une fonction pure peut calculer un cadrage à partir des observations. Un objet de session peut conserver Whisper ou un détecteur chargé et le libérer quand la mémoire manque. Un adaptateur FFmpeg gère annulation, sortie temporaire et diagnostics. Introduire une interface quand elle sert à isoler une entrée-sortie, un test ou un second moteur. Éviter un système de plugins dynamique tant que les extensions restent internes.

**Pour ajouter un effet**, déclarer son schéma et ses valeurs par défaut, ses ressources et son étape de composition, produire une opération typée et tester le résultat sur un court extrait. Le manifeste doit dériver du plan sérialisé. Aujourd’hui il faut notamment vérifier [les options du lot](../../tools/cli.py#L455), [la normalisation](../../tools/manifest.py#L135) et [le rendu](../../tools/cutter.py#L590). Une option acceptée mais absente du plan doit faire échouer un test de contrat.

## Optimisation du temps et des ressources

### Ce que j’ai mesuré localement

| Opération | Résultat | Limites |
|---|---:|---|
| Empreinte de bibliothèque, premier appel dans deux processus Python | 7,13 s puis 2,66 s | 263 fichiers, 85,95 Mio. Cache système non contrôlé |
| Appels suivants dans le même processus | 0,68 à 0,72 s | Le cache mémoire évite de relire le contenu, le parcours subsiste |
| Empreintes des trois MP4 de campagne du lot vertical | 0,157 s au total | 31,01 + 19,27 + 21,60 s de vidéo, 1080 × 1920 |
| Sonde audio, noir et gel des mêmes fichiers | 3,003 + 1,772 + 1,943 = 6,718 s | Une passe par fichier, hors métadonnées, règles et légendes |

Les trois sondes ont abouti. Ces mesures isolées par `time.perf_counter` ne prédisent pas le gain de bout en bout. Elles justifient de tester en premier la réutilisation des résultats de contrôle lorsque le fichier est identique. Après vérification des octets, une reprise de cet exemple pourrait éviter environ 6,7 secondes de sondes, moins le coût de lecture du résultat. Garder la QA complète pour tout export neuf ou modifié.

Le fichier historique local `output/shorty3_validation/performances.json` indique pour une revue 6,555 s sans cache puis 0,778 et 0,869 s avec cache. Il indique aussi 10,902 s pour un rendu demandé en QSV et 8,844 s en CPU. Les paramètres effectifs, répétitions et conditions ne suffisent pas à départager les encodeurs. Ces chiffres concernent Shorty 3 uniquement. [Le choix automatique actuel](../../tools/ffmpeg.py#L64) teste la disponibilité et l’ordre de préférence. Il ne mesure pas le débit du montage complet.

### Les optimisations que je financerais, dans cet ordre

**1. Reprendre au niveau du travail réellement modifié.** [render_library_digest](../../tools/manifest.py#L50) inclut tous les modules Python de tools, y compris la galerie et le serveur MCP, ainsi que les banques audio et modèles parcourus. Deux fichiers .bak entraient même dans la mesure. Une correction de la galerie peut invalider des vidéos dont l’image et le son sont identiques. À l’inverse, une liste globale n’établit pas que toutes les ressources externes ont été enregistrées.

Calculer d’abord une empreinte par exécution si le code et les ressources sont figés pendant le lot. Puis construire des clés par opération à partir des entrées réellement lues, de la version de l’opération et des paramètres résolus. Conserver une invalidation prudente pour les dépendances inconnues. Tester le nouveau calcul en parallèle de l’ancien avant de lui confier la reprise.

| Modification | Travail attendu |
|---|---|
| Légende du post ou mentions seules | Revalider le texte, régénérer le document de publication |
| Correction de texte incrusté | Recomposer la zone ou le clip touché, réencoder la sortie concernée, vérifier le nouveau MP4 |
| Musique seule, durée et image inchangées | Remixer, copier la piste vidéo si compatible, contrôler synchronisation et niveaux |
| Changement de coupe | Recalculer les décisions aux bornes, les mots concernés et les calques dépendants |
| Nouveau seuil de QA | Réappliquer les règles aux mesures conservées si elles suffisent |
| Fichier modifié sous le même nom | Refuser la reprise tant que la nouvelle identité n’est pas validée |

[La QA](../../tools/qa.py#L63) regroupe déjà plusieurs contrôles dans un décodage. Conserver ce regroupement. Mettre en cache les mesures brutes par empreinte exacte du MP4, version FFmpeg et réglages de sonde. Réévaluer la politique de campagne et le texte à chaque demande. Ne jamais mémoriser un délai dépassé comme une réussite.

**2. Limiter la mémoire avant de paralléliser.** [Editorial](../../tools/editorial_subtitles.py#L852) conserve jusqu’à 40 images RGBA distinctes. À 1080 × 1920, une image occupe 7,91 Mio. Le seul contenu brut peut atteindre 316 Mio, voire 633 Mio avec les deux couches empilées du mode différence. [Kinetic](../../tools/kinetic_subtitles.py#L576) va jusqu’à 48 entrées, soit 380 Mio à cette définition en RGBA simple. Ce sont des plafonds calculés pour les octets en cache, sans les processus FFmpeg ni les modèles. Le commentaire annonçant moins de 20 Mo ne constitue pas une garantie.

Mesurer les réutilisations, tester la dernière image seule puis un cache LRU borné en octets, par exemple 32 et 64 Mio. Mettre en cache les glyphes ou blocs statiques, calculer les transformations animées séparément. Le flux plein écran représente déjà environ 190 Mio/s à 24 images/s par couche même si le dessin est réutilisé. Pour les textes simples, conserver ASS. Pour les animations, tester des zones plus petites avec origine explicite et marges d’ombre. Vérifier les contours, transparences et mélanges avant adoption.

**3. Supprimer une génération vidéo sur le parcours composé.** [cutter.py](../../tools/cutter.py#L401) crée un MP4 temporaire puis [le réouvre](../../tools/cutter.py#L692) pour les sous-titres. Le journal de `mya_angelise_test_6` contient cinq incrustations. Pour Editorial simple, alimenter un seul graphe FFmpeg avec la vidéo source, les filtres de cadrage et le calque synchronisé. Encoder l’audio une fois lorsque le graphe le permet. Conserver temporairement les deux passes pour les styles nécessitant une observation de l’image recadrée. Pour Spatial, tester un pré-échantillonnage basse résolution du cadrage résolu. Risques à tester explicitement — ordre des effets, arrêt prématuré du flux, PTS, 24/30/60 images/s, cadence variable, reprise après erreur matérielle et synchronisation de fin.

**4. Piloter la concurrence par machine.** [La campagne](../../tools/commands/campaign_run.py#L158) impose un worker et [sa branche de lot](../../tools/cli.py#L627) itère en série même si le paramètre change. La branche batch ordinaire utilise un pool. Préserver l’isolation des erreurs par clip avant d’unifier les deux. Commencer par chevaucher une sonde QA et le rendu suivant. Comparer ensuite un et deux rendus en limitant les threads internes et en observant la mémoire cumulée Python + enfants. Une file bornée doit ralentir la préparation si les encodeurs saturent. Garder le mode série sur les machines où il gagne. Éviter de charger plusieurs fois le même modèle lourd.

**5. Réutiliser les observations de source.** Conserver par plage les changements de plan, visages, zones de texte incrusté et indices de parole avec version des modèles et géométrie. Partager les observations entre sélection, cadrage et révision. Un changement de titre doit pouvoir réutiliser les détections. Échantillonner plus finement autour des coupes et des incertitudes. Ne pas préanalyser à haute résolution deux heures de vidéo pour une seule coupe de vingt secondes. Le cache de revue et le cache de scènes offrent déjà deux exemples à étudier. Fixer un budget disque et mesurer le coût de reconstruction avant de généraliser les intermédiaires sans perte.

## Qualité finale et fiabilité

### Faire remonter les défauts avant le rendu coûteux

1. **Sélection.** Pour chaque finaliste, produire un court aperçu avec contexte avant et après la coupe. Demander une raison de rejet structurée parmi entrée incompréhensible, réaction coupée, promesse non tenue, doublon et contexte manquant. Comparer entre sources les candidats qui racontent la même chose. Le contrôle des bornes identiques dans [campaign_run.py](../../tools/commands/campaign_run.py#L121) ne mesure pas la diversité narrative.
2. **Cadrage.** Montrer côte à côte deux variantes uniquement en cas d’incertitude, par exemple duo empilé et plan large. Mesurer le temps où le locuteur, le produit ou le geste important sort du cadre, ainsi que les changements de cadrage sans changement de plan. Annoter les passages ambigus avant d’automatiser.
3. **Sous-titres.** Montrer les images aux changements de ligne et aux transitions de cadrage. Détecter collisions avec visages, zones réservées de plateforme et texte déjà présent, vitesse de lecture excessive et mots désynchronisés. Vérifier les noms propres et les coupes à l’oreille. Utiliser des seuils propres à la langue et au style, calibrés sur des exemples acceptés.
4. **Audio.** Les mesures de volume moyen et maximal de volumedetect ne donnent pas une sonie intégrée en LUFS. Ajouter une mesure de sonie et de crête vraie pour les profils qui le demandent, puis écouter les passages voix + effets. Vérifier la compréhension sur petit haut-parleur.
5. **Décision.** Distinguer validation technique, approbation éditoriale et livraison. Aujourd’hui [qa.py](../../tools/qa.py#L226) peut signaler une image figée ou une ouverture noire en avertissement et retourner passed. Conserver les exceptions intentionnelles. Présenter les alertes avec timecode et permettre de les accepter explicitement.

Pour savoir si les résultats progressent, créer un corpus fixe de 12 passages répartis entre podcast solo, duo, action sans parole, démonstration produit, vidéo déjà sous-titrée et montage avec inserts. Pour chaque famille, garder un cas facile et un cas difficile. Comparer à l’aveugle les versions sur le même brief, relever préférence, taux d’acceptation au premier passage et minutes de correction. Séparer le test de sélection sur source entière du test de rendu à coupe imposée. La rétention réelle nécessiterait des données de publication comparables. Aucune hausse de rétention ne se déduit des tests techniques.

### Fermer les trous de reprise

- [Écriture du manifeste](../../tools/cli.py#L606). Une exception devient un avertissement et le clip est retourné. La campagne compte ensuite les éléments passés en QA. Un MP4 peut donc être compté sans nouveau manifeste valide. Garder le MP4 récupérable, inscrire un état « manifeste à réparer » et ne promouvoir la révision qu’une fois le reçu cohérent avec les octets. Simuler un disque plein entre remplacement du MP4 et écriture des métadonnées.
- [Réessais](../../tools/commands/campaign_run.py#L57). La logique dépend de préfixes de messages français. Utiliser des codes stables et une catégorie de reprise. Une traduction ne doit jamais changer la décision de réencoder. [Les blocages de durée](../../tools/commands/campaign_run.py#L145) utilisent les deux bornes. Tester deux montages différents avec les mêmes bornes et une durée finale différente avant de réutiliser le rejet.
- [Profil d’acquisition](../../tools/commands/campaign_run.py#L30). La voie URL de campagne demande une hauteur maximale de 720. Sur une source 1280 × 720, un recadrage vertical plein cadre ne dispose que d’environ 405 × 720 pixels avant agrandissement. Prévoir une qualité de travail économique et, pour les extraits retenus, une source de meilleure définition si disponible et autorisée. Vérifier alignement temporel et identité de version avant substitution.
- **Installation.** Le dépôt local contient des modules Shorty 3 et des tests non suivis par Git. Les modifications suivies touchent aussi les points d’entrée. [pyproject.toml](../../pyproject.toml) découvre tools*, tandis que config.py est à la racine et que des chemins dépendent du répertoire courant. httpx figure dans requirements.txt et sert aux fournisseurs externes. Vérifier une roue installée en environnement propre depuis un autre dossier, déclarer les dépendances optionnelles et distinguer ressources livrées, modèles externes et espace de travail. Ce risque n’a pas été confirmé par une installation isolée.

## Ordre de migration et critères de sortie

| Priorité | Livraison | Effort relatif | Critère pour continuer |
|---|---|---|---|
| P0 | Figer la référence reproductible, tests de caractérisation, traces par étape | Faible à moyen | Même lot rejouable, temps et encodeur effectif connus, aucune perte des travaux locaux |
| P0 | Corriger le choix CPU, la promotion sans manifeste, les codes de QA | Faible à moyen | Échecs injectés récupérables, aucun export incohérent compté |
| P1 | Extraire le cas d’usage de rendu depuis cmd_batch, introduire le plan résolu sur un seul style | Moyen | Même plan via CLI et campagne, aucun import argparse dans le service, anciens lots lisibles |
| P1 | Ajouter les révisions et reproduire le duo vertical, distinguer quota et couverture | Moyen | Variante approuvée retrouvable après reprise, couverture obligatoire préservée |
| P1 | Réutiliser la QA et borner les caches image, instrumenter la mémoire | Moyen | Reprise identique sans sonde lourde, fichier altéré détecté, pic mémoire réduit à qualité stable |
| P2 | Une passe Editorial, puis expérimentation de concurrence | Élevé | Gain mesuré sur le lot complet, aucune régression de synchronisation ou de revue |
| P2 | Adapter les autres styles et les opérations compatibles de Shorty 3 | Élevé | Supprimer l’ancien chemin uniquement après parité sur le corpus |

Découper en changements réversibles. Garder les formats JSON publics, les commandes et la lecture des anciens manifestes. Ajouter un lecteur par version et un chemin de retour vers le rendu actuel. Comparer d’abord les plans produits en parallèle sans doubler les encodages. Un nouveau format incompatible doit échouer explicitement. Il n’y a pas encore de justification mesurée pour un service distribué, une base centrale ou une réécriture native.

### Banc d’essai à conserver

Sur le même ordinateur et la même alimentation, consigner versions, source, résolution, cadence, durée, modèle, encodeur demandé et effectif. Pour chaque scénario, une chauffe et cinq répétitions, médiane et étendue. Accumuler davantage de lots avant d’interpréter un percentile élevé. Distinguer démarrage de processus, cache applicatif et cache disque du système.

- Scénarios — première production, reprise identique, correction d’un titre, changement d’une coupe, modification de légende seule, export altéré, interruption au milieu du lot.
- Chronométrer acquisition, transcription, préparation, attente humaine, analyse visuelle, composition, encodage, QA et publication locale. Relever temps mural, temps CPU, mémoire maximale cumulée, octets temporaires, taux de réutilisation et raisons d’invalidation.
- Comparer les sorties sur durée, dérive audio/vidéo au début et à la fin, plans, mots, visages, alignement des effets et écoute. Un changement de codec peut modifier les octets sans modifier le montage.
- **Seuils de décision proposés**, à valider sur cette machine — zéro encodage sur reprise identique, zéro rendu vidéo sur modification de légende seule, un seul clip réencodé pour un titre local, au moins 20 % de gain médian sur le parcours composé avant de maintenir deux chemins techniques. Refuser une accélération qui augmente les défauts critiques ou les retouches.

## Périmètre et vérifications

État de travail local autour de `9559323`, modifications et fichiers non suivis inclus. Lecture du runbook, des contrats, des moteurs, de leurs tests, des états et journaux de huit lots récents et de fichiers de validation existants. Inventaire local via `shorty.py list --json`. Les dossiers output sont des observations locales qui peuvent ne pas exister dans un clone.

Suite exécutée depuis la racine active avec `SHORTY_LOCAL_STT=1`, `HF_HUB_OFFLINE=1` et `./.venv/Scripts/python.exe -B -m unittest discover -s tests -v`. **52 tests, 51 réussis, un ignoré, 130,516 s.** Le test de transcription réelle attend `input/Pizza_Kiss16x9.mp4`, absent. Le dossier de snapshots Whisper small existe. Les 17 tests ciblés exécutés auparavant font partie des 52. [Le test de reprise](../../tests/test_campaign_run.py#L21) simule notamment _advance. Ajouter un test de campagne traversant la vraie préparation, le rendu, la QA et une deuxième exécution sur un petit média synthétique.

Aucun nouveau lot client, aucune publication et aucune modification du moteur. Les sondes sur exports existants ne constituent pas une revue visuelle et auditive exhaustive. Les propositions de qualité demandent encore une comparaison éditoriale. Les économies de la refonte restent à mesurer.
