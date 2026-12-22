# Shorty · Architecture de référence du moteur audiovisuel programmable

> Première étude, conservée comme référence. Le plan suivi est celui de la [feuille de route](ROADMAP.md).

**Décision proposée · version 0.1 · étude avant implémentation**  
Périmètre du dépôt actif autour de `9559323`, y compris le travail local non suivi. Complément de [l’audit initial](AUDIT_INGENIERIE_SHORTY.md). Les noms d’API et de fichiers futurs sont des propositions. Les liens vers le code documentent l’existant.

**Lecture rapide** — [fondations](#fondations) · [modules](#modules) · [montage](#montage) · [agents](#agents) · [calcul](#calcul) · [migration](#migration)

## Décision de conception

Construire une bibliothèque Python locale dans un monolithe modulaire. Le premier produit qui l’utilise est la campagne de clipping. Le premier format qu’elle sait lire est le projet Shorty 3. La première preuve de valeur est la correction d’un seul titre par un agent, avec aperçu de cinq secondes, sans réanalyse du média ni perte de l’ancienne version.

**Une seule vérité éditable.** L’objet Python et le fichier projet sont deux vues du même montage. Une commande modifie une révision. Le plan résolu est une projection calculée pour une sortie donnée. Le graphe de calcul se reconstruit à la demande. Le reçu décrit ce qui a effectivement été produit. Seuls le projet et son historique font autorité sur les choix du monteur.

| Proposition | Arbitrage | Limite à respecter |
|---|---|---|
| Objet et composition | Oui pour les valeurs métier, les sessions, les éditeurs et les adaptateurs | Garder les calculs temporels et transformations déterministes en fonctions pures |
| Hexagone | Oui aux frontières qui font de l’I/O, chargent un modèle ou exécutent un outil | Pas d’interface par classe ni de conteneur d’injection |
| Modèle de montage | Oui aux clips, pistes, calques et effets ordonnés | Un calque est une propriété de composition d’un élément visuel. Éviter deux arbres parallèles |
| IR déclarative | Faire évoluer le contrat Shorty 3 avec un lecteur v1 | Éviter un langage universel de filtres, du code utilisateur ou un second fichier à synchroniser |
| Évaluation différée | Oui pour les transformations. Coût explicite pour toute observation | Itérer sur des clips ne doit jamais lancer Whisper |
| DAG | Oui pour les dépendances coûteuses et vérifiables | Commencer avec un exécuteur séquentiel. Aucun nœud par image ou mot |
| Intelligence mutualisée | Oui aux observations horodatées et réutilisables | Calculer selon la demande. Aucun besoin initial de base vectorielle |
| Trois ensembles | Oui aux frontières de code | Un paquet installable, des processus enfants pour les outils lourds, aucun service permanent requis |

**Alternatives.** Rester sur des scripts FFmpeg convient à un micro-outil isolé, mais oblige à reconstruire l’historique et la reprise. Tout réécrire autour d’un framework de montage ferait dépendre les contrats agents d’une nouvelle technologie. [OpenTimelineIO](https://opentimelineio.readthedocs.io/en/latest/tutorials/otio-timeline-structure.html) fournit un vocabulaire utile de pistes, piles, intervalles et transitions. Il ne spécifie pas le résultat visuel des effets propres à Shorty. Je le réserverais à un adaptateur d’échange si le besoin apparaît, avec rapport des pertes. Envisager un moteur de lecture temps réel seulement si le Studio exige scrubbing et lecture interactive que les aperçus bornés ne satisfont plus.

<a id="fondations"></a>
## 1 · Ce que Shorty 3 apporte réellement

| Brique observée | À reprendre | Ce qui doit changer |
|---|---|---|
| [Projet et validation](../tools/shorty3.py#L45) | JSON v1, médias relatifs, sondes PyAV mutualisées pendant la validation, contraintes du brief, types vidéo, audio, texte, image et forme | Séparer validation structurelle hors ligne, vérification des médias et compatibilité du moteur. L’empreinte média est facultative en v1 |
| [Temps](../tools/shorty3.py#L186) | Intersection des mots avec les bornes, translation source vers sortie, conservation de la phase et de la durée d’origine dans window | Éviter la copie JSON intégrale pour chaque fenêtre. Remplacer les champs privés de phase par un mappage explicite. Préserver les offsets des flux |
| [Composition](../tools/shorty3.py#L243) | Graphe FFmpeg, fond, superposition dans l’ordre, déplacements linéaires, fondus, mixage à 48 kHz, aperçu réduit, sortie temporaire et repli | La boucle ouvre des entrées par élément, crée des PNG plein cadre pour le texte, combine préparation et lancement. Mesurer le coût des longues timelines avant d’unifier les décodages |
| [Révisions](../tools/shorty3.py#L473) | Contrôle de révision attendue, instantanés, restauration comme nouvelle révision | apply attend un document complet. Ajouter des opérations ciblées et une récupération des verrous abandonnés |
| [Revue](../tools/shorty3_review.py#L74) | Sélection limitée à 30 s, mots, image, audio ou aperçu. Empreinte indépendante du simple numéro de révision | Pour audio et image, le code produit d’abord un MP4 de prévisualisation. Élaguer les branches inutiles. Un hit fichier non vide suffit aujourd’hui, les métadonnées de fichier servent de clé rapide |
| [Cache de scènes](../tools/shorty3_cache.py#L16) | Découpage prudent, verrou par clé, intermédiaires sans perte contrôlés, concaténation et encodage final | Option explicite scene_cache. Deux à cent scènes contiguës, bornes compatibles images et ms, cadence divisant 48 000, aucun élément traversant une frontière. Solution trop restrictive pour une musique continue |
| [Tâches](../tools/shorty3_jobs.py#L29) | Spécification capturée au lancement, identité de requête, annulation et suivi local | La spécification conserve des références aux médias. Un chemin ne fige pas les octets. Distinguer tâche, contenu et destination. Une reprise relance le travail hors artefacts réutilisables |
| [MCP](../tools/shorty3_mcp.py#L91) | Découverte, réponses structurées, commandes communes avec la CLI | Le serveur reconstruit argv et capture stdout. Faire appeler le même service typé aux deux adaptateurs |
| [Story](../tools/shorty3_story.py#L31) et [voix](../tools/shorty3_voice.py#L21) | Génération de projet à partir d’un récit, scènes avec intention, voix locales, validation avant sauvegarde | Story appartient aux applications. La synthèse crée un média réutilisable. Isoler modèle et compatibilité d’environnement hors du domaine |

La [documentation expérimentale](SHORTY3_ENGINE.md) signale encore l’absence de cache final. Le code et [ses tests](../tests/test_shorty3_cache.py#L83) montrent une capacité conditionnelle. Faire dériver le catalogue des capacités des opérations réellement disponibles, en expliquant les refus sur le projet concerné.

### Vérifications locales supplémentaires

J’ai chargé trois JSON de validation et appelé la règle pure `_boundaries` sur la durée déduite de leurs éléments. Cette expérience teste l’éligibilité même lorsque l’option est désactivée. Elle n’a pas lancé de rendu.

| Projet local | Structure vérifiée | Décision du cache actuel |
|---|---|---|
| pilote/projet.json | 52 s, 1080 × 1920, 24 i/s, 6 vidéos, 12 audios dont 2 de 52 s | Refus ligne 64. En retirant les éléments audio sur une copie mémoire, les 6 plages deviennent admissibles |
| story.json | 5,375 s, 2 scènes, 4 formes, 2 textes, 2 audios | Refus ligne 55. À 24 i/s, 70 images valent 2,91666… s et exactement 140 000 échantillons à 48 kHz |
| long/long.json | 600 s, 960 × 540, 2 vidéos, 3 textes, 1 audio | Refus ligne 64. Le refus subsiste sans les éléments audio. Il faut traiter les calques traversants |

Sur le pilote, la fenêtre [31, 36[ conserve 6 éléments et 6 médias sur 18. Changer seulement la révision conserve la même clé de revue. Aucun des 18 médias du pilote ne déclare de SHA-256. Le premier résultat valide l’intérêt des vues locales, le second motive une identification forte à l’export.

Les fichiers historiques sous `output/shorty3_validation` indiquent 128,44 s pour les 600 s synthétiques, avec cinq marqueurs mesurés à moins de 0,064 ms d’écart absolu. Le pilote compte 1 248 images décodées sur 52 s. Ce sont des références de non-régression spécifiques. On ne peut en déduire ni le débit en portrait animé ni la synchronisation de sources à cadence variable.

**Conclusion.** Garder le format d’entrée, les comportements testés et le rendu v1 comme témoin. Extraire progressivement le modèle temporel et la préparation. Le moteur actuel est un bon premier adaptateur. Ses limitations de cache et son découpage interne ne doivent pas devenir des règles du domaine.

<a id="modules"></a>
## 2 · Frontières et dépendances

Les flèches du premier diagramme indiquent les dépendances de code. Les adaptateurs implémentent des interfaces définies par leurs consommateurs. Le point d’assemblage choisit les implémentations.

```mermaid
flowchart TB
  UI["CLI · Studio · MCP · SDK"] --> App["Applications · cas d’usage"]
  App --> I["Intelligence · observation et décisions"]
  App --> E["Engine · préparation, rendu, revue"]
  I --> M["Contrats média et temps"]
  E --> M
  E --> D["Domaine de montage"]
  D --> M
  I --> IP["Ports d’analyse"]
  E --> EP["Ports de rendu et stockage"]
  IA["Whisper · OpenCV · fournisseurs"] --> IP
  EA["FFmpeg · PyAV · fichiers"] --> EP
  B["Assemblage local"] --> App
  B --> IA
  B --> EA
```

```text
src/shorty/
  media/           time.py, assets.py, geometry.py
  engine/
    model/         project.py, timeline.py, effects.py, output.py
    document/      schema.py, read_v1.py, migrations.py, patches.py
    planning/      resolve.py, dependencies.py, fusion.py
    runtime/       execute.py, artifacts.py, jobs.py
    ports.py
  intelligence/
    observations.py, queries.py, ports.py
    policies/      curation.py, framing.py, captions.py
  applications/    campaigns.py, clipping.py, story.py, review.py, studio.py
  adapters/
    ffmpeg/        compile.py, run.py, codecs.py
    analysis/      whisper.py, opencv.py, cloud.py
    storage/       local.py, history.py
    legacy/        campaign.py, project_v1.py
  entrypoints/     cli.py, mcp.py, studio.py
  sdk.py, bootstrap.py
tests/             contracts/, parity/, fixtures/, performance/
```

Arborescence de destination. Créer un module au premier usage. Le nom `shorty.py` à la racine peut masquer un paquet homonyme. Au début, utiliser un paquet interne distinct, par exemple `shorty_core`, et garder le lanceur historique. Avant de publier `import shorty`, tester l’import depuis la racine, un dossier externe et une roue installée. Un seul répartiteur doit desservir les deux lanceurs.

**Règles vérifiables en CI**

1. media et model ne lisent ni chemin, ni variable d’environnement, ni horloge. Aucun import de CLI, FFmpeg, OpenCV, PyAV ou modèle. La désérialisation ne doit pas charger le réseau.
2. Engine ignore campagnes, prompts et fournisseurs. Intelligence produit des observations et propositions sur des identifiants média. Applications convertit les propositions retenues en opérations métier. Un MP4 doit rester reproductible avec une décision figée même si le modèle est absent.
3. Aucune importation d’adaptateur concret depuis le cœur. Seuls bootstrap et la couche transitoire legacy connaissent les modules historiques. Interdire les cycles par test AST. Tester chaque port avec un faux déterministe et un adaptateur réel.
4. Les entrées valident la forme, les cas d’usage contrôlent autorisation et coût, le domaine contrôle les invariants. Les erreurs portent code, cible, plage et action possible. La traduction reste à la périphérie.

| Interface minimale | Contrat | Détail important |
|---|---|---|
| MediaProbe.inspect(ref) | MediaInfo | Flux, PTS d’origine, orientation, cadence et espace colorimétrique |
| Observer.observe(asset, span, options) | ObservationBatch | Inclut couverture, modèle et qualité |
| RenderBackend.plan(resolved, limits) | ExecutionPlan | Opérations supportées, passages nécessaires et refus expliqués |
| RenderBackend.run(unit, cancel) | ArtifactReceipt | Paramètres effectifs, fichier vérifié, métriques |
| ArtifactStore.lookup / commit | Référence contrôlée | Écriture atomique par clé, quota et protection des travaux actifs |
| ProjectStore.apply(id, base, edits) | Révision et diff | Comparaison de révision sous verrou, transaction complète |

Les ports sont des Protocol Python aux frontières utiles. Les opérations locales de découpe, projection et validation restent de simples fonctions. Un adaptateur n’a pas à simuler un backend complet pour fournir une sonde.

<a id="montage"></a>
## 3 · Modèle de montage et représentation intermédiaire

### Le sens des objets

| Type | Identité et responsabilité |
|---|---|
| Project | Identifiant, révision, bibliothèque, une Timeline initiale, brief et décisions référencées. Seul point de validation d’une modification groupée |
| MediaAsset | Référence stable à un contenu, flux, empreinte et variantes de travail. La localisation est résolue séparément. Aucun tableau de pixels conservé dans l’objet |
| Timeline | Horloge de sortie, pistes ordonnées, placement et projection des plages. La durée vient de la dernière fin ou d’une borne de sortie explicite |
| Track | Piste vidéo, graphique ou audio. Ordre visuel du bas vers le haut. Chevauchements audio mixés. Sur une piste de montage linéaire, un chevauchement exige une transition explicite |
| Clip | Occurrence d’un flux source. Identité distincte du média, intervalle source, position, durée, gain ou calque et effets locaux. Deux usages d’un média peuvent être indépendants |
| Layer | Valeur composée sur un élément visuel, avec rectangle, ancre, opacité et mode de mélange. Texte, forme et image peuvent exister sans Clip vidéo |
| Effect | Descripteur immuable avec type versionné, espace, paramètres et ordre. Les médias supplémentaires sont des références déclarées |
| Transition | Relie deux occurrences et consomme une plage commune. Déclare les marges source nécessaires. Refuser une marge insuffisante. Un fondu au noir local reste un effet |
| Animation | Suite strictement ordonnée de couples temps local et valeur, interpolation spécifiée. Commencer par constant et linéaire. Conserver la phase au découpage |
| ExportSettings | Dimensions, cadence rationnelle, fréquence audio, format couleur et profil de qualité. Les préférences d’accélération et budgets appartiennent à la requête d’exécution |

La façade `Video` peut simplifier le cas d’un unique clip. Elle s’appuie sur une session Project, sans hériter de MediaAsset. Le montage reste modifiable dans une transaction. Les instantanés validés sont immuables. Les méthodes chaînées modifient uniquement le brouillon courant. Une variante explicite partage les médias et possède ses propres décisions. Itérer sur les éléments lit des métadonnées. Obtenir des pixels ou des observations exige un appel explicite.

### Les invariants qui coûtent cher à corriger tardivement

- Temps exact sous forme de rationnels normalisés ou de ticks entiers avec base déclarée. Intervalles semi-ouverts [début, fin[. Source, élément local et sortie sont trois repères nommés. À vitesse 1, source = entrée source + sortie − début sur la piste. La même fonction projette mots, boîtes et événements.
- Pour affecter une borne à l’audio, arrondir la position absolue à l’échantillon le plus proche, demi vers le haut pour les temps positifs. Soustraire les indices des deux bornes. Pour l’image, inclure les instants de présentation contenus dans l’intervalle. Ne jamais additionner des durées arrondies indépendamment. À 30 000/1 001 i/s, toutes les images ne représentent pas le même nombre entier d’échantillons.
- Conserver le décalage entre flux et les trous de PTS. Pour une entrée VFR, utiliser les horodatages réels. À l’import v1, garder le comportement historique dans un profil de compatibilité. Comparer explicitement toute correction de synchronisation.
- Orienter le média avant de normaliser les coordonnées. Stocker les observations dans le repère source affiché, puis appliquer la transformation du cadrage vers le canevas. Déclarer la référence de taille des textes et des flous. Un aperçu 360 px doit préserver la composition.
- Débuter avec un profil SDR explicite, ordre des calques stable et conventions d’alpha documentées. Signaler un HDR sans conversion validée. Ne jamais permuter conversion de couleur, mélange et correction visuelle sur une hypothèse d’équivalence.

### Du document au résultat

| Représentation | Durée de vie | Contenu |
|---|---|---|
| Document de projet, IR éditable | Historique durable | Éléments identifiés, opérations déclaratives, paramètres et décisions approuvées |
| Plan résolu | Dérivé pour une cible et une fenêtre | Valeurs par défaut fixées, ressources exactes, temps projetés, calques visibles. Aucune syntaxe FFmpeg |
| Plan d’exécution | Régénérable | Sous-graphe demandé, opérations fusionnées, backend, coûts et fichiers temporaires |
| Reçu | Durable avec la livraison | Révision, empreintes, repli, commande normalisée sans secrets, métriques et QA |

Exemple **proposé** de document minimal. Les paires temporelles représentent des secondes rationnelles, la cadence des images par seconde. Le chemin est indicatif et l’empreinte du média sera exigée avant l’export reproductible.

```json
{
  "schema": "shorty.project/v2",
  "id": "demo",
  "revision": 7,
  "media": [{"id": "a1", "uri": "media/interview.mp4"}],
  "output": {"width": 1080, "height": 1920, "fps": [24, 1], "sample_rate": 48000},
  "timeline": {"tracks": [
    {"id": "main", "kind": "video", "items": [
      {"id": "c1", "type": "clip", "asset": "a1", "source_in": [120, 1],
       "at": [0, 1], "duration": [30, 1], "audio": true,
       "layer": {"fit": "contain"}, "effects": []}
    ]},
    {"id": "titles", "kind": "graphics", "items": [
      {"id": "t1", "type": "text", "text": "Le déclic", "at": [0, 1],
       "duration": [3, 1], "layer": {"anchor": "center"}}
    ]}
  ]}
}
```

Lire v1 sans réécrire l’original. Attribuer des identifiants stables à la première migration, persister la correspondance, conserver l’ordre y compris les superpositions historiques. Ne pas recalculer les identifiants depuis l’index au déplacement d’un élément. Une piste v1 mixte garde son ordre via un mode de composition compatible ou des sous-pistes ordonnées. Séparer les métadonnées inconnues conservables des opérations inconnues qui bloquent l’export. Préserver le document source et fournir une liste des pertes. Chaque migration dispose de petits exemples avant/après et d’un test de seconde lecture sans changement.

### SDK Python envisagé

Les exemples décrivent un contrat futur. L’export demande une destination neuve. Les analyses sont visibles dans le code appelant.

```python
from shorty import Project, ExportSettings, Span, Text, Audio

p = Project.create("entretien", output=ExportSettings.vertical(fps=24))
source = p.import_media("interview.mp4")
music = p.import_media("theme.wav")
words = session.observe(source, "words", span=Span.seconds(119, 151))
with p.edit(expected_revision=0) as edit:
    clip = edit.video(source).extract(120, 150).place(at=0)
    clip.reframe(fit="contain").add_subtitles(words, style="simple")
    edit.add(Text("Le déclic"), at=0, duration=3)
    edit.add(Audio(music).gain_db(-18).fade_out(1), at=0, duration=30)
p.save("entretien.shorty.json")
session.preview(p, span=Span.seconds(0, 5))
session.export(p, destination="entretien-r1.mp4", encoder="cpu")
```

Ici session est le point d’assemblage fourni par le SDK. L’import enregistre les médias dans le projet neuf avant sa première validation. Le bloc edit publie toutes les opérations ou aucune. L’observation fournit des mots source, le clip les intersecte et les translate.

```python
# Créer des variantes indépendantes à partir du même média.
for n, (a, b) in enumerate([(120, 150), (180, 203)], start=1):
    cut = p.new_sequence(name=f"extrait-{n}")  # projet dérivé vide
    with cut.edit(expected_revision=0) as edit:
        item = edit.video(source).extract(a, b).place(at=0)
        item.reframe(fit="contain")
    session.enqueue(cut, destination=f"extrait-{n}.mp4")
```

<a id="agents"></a>
## 4 · Intelligence et pilotage avec très peu de contexte

### Une observation ne vaut pas une décision

[Les tours de parole et indices visuels](../tools/source_timeline.py), [le plan de podcast](../tools/podcast.py#L163), [les intervalles de cadrage](../tools/edit_plan.py#L22) et les transcriptions actuelles fournissent les premières données. Conserver leur sémantique via des lecteurs. Éviter une nouvelle analyse lorsque les données correspondent déjà à la bonne source et au bon repère.

| Niveau | Exemple | Réutilisation |
|---|---|---|
| Observation | À 122,4 s, deux rectangles de visage, un segment de parole et du texte dans le tiers bas | Par contenu source, couverture, modèle, options, version du prétraitement |
| Interprétation | L’intervenant de gauche parle probablement. La confiance est faible | Par observations et politique d’association |
| Proposition | Garder le duo pendant 2 s puis suivre le locuteur | Par brief et choix de cadrage |
| Décision | Le monteur approuve le duo jusqu’à la réaction | Figer les intervalles dans la révision avec provenance. Ne jamais remplacer silencieusement lors d’une réanalyse |

Un lot d’observations porte asset, flux, type, intervalle couvert, repère, résolution temporelle, producteur, version, provenance et qualité quand disponible. Le contenu de chaque type possède son propre schéma. Un segment non analysé diffère d’un segment analysé sans détection. Une correction humaine est une couche prioritaire conservée séparément.

Pour une demande [120, 150[, réutiliser les blocs présents et calculer les trous avec contexte latéral propre au détecteur. Dédupliquer par convention de propriété des bornes. Pour Whisper et la diarisation, ne pas découper arbitrairement la parole. Conserver les paramètres de contexte et l’identité locale des locuteurs, réconcilier les frontières ou réanalyser une unité plus longue. Une détection sur un proxy n’est réutilisable en pleine définition que si la transformation et la précision sont compatibles. Les événements sonores et actions restent facultatifs. Le mode local est le défaut, un appel payant exige une politique explicite.

### Protocole agent

Conserver les commandes actuelles et introduire trois opérations en priorité, inspecter une région, proposer un patch, expliquer le coût. Le client ne transporte que l’identifiant du projet, la révision et la zone utile. Réponses paginées, chemins locaux des aperçus et extraits de mots bornés. Découverte par domaine à la demande.

```json
{
  "project": "demo", "base_revision": 7, "request_id": "title-042",
  "ops": [{"op": "set_text", "target": "t1", "text": "Le vrai déclic"}]
}
```

1. inspect renvoie les identifiants visibles et les propriétés demandées. L’agent n’a besoin ni des 18 médias ni du transcript complet.
2. plan simule le patch. Réponse attendue pour cet exemple, image affectée [0, 3[, audio et analyses conservés, nouvelle QA vidéo requise. Indiquer si le backend devra quand même réencoder l’intégralité du fichier.
3. apply vérifie la révision et l’ensemble des opérations sous verrou. Même request_id et même contenu rendent la réponse initiale. Même identifiant avec contenu différent déclenche un conflit. En cas de révision divergente, retourner les seuls éléments modifiés utiles et demander une nouvelle base.
4. review couvre [0, 5[ pour voir la disparition du titre. Après validation, start retourne un identifiant de tâche. status expose progression, erreurs typées, réutilisation et prochaine action. restore crée une nouvelle révision.

Restreindre les commandes à des opérations déclarées et aux médias autorisés du projet. Ne pas accepter de commande shell, filtre brut ou import Python dans le document. Aucun secret dans une trace. Un export local n’accorde aucune autorisation de publication. Pour les modifications en masse, plafonner le nombre d’éléments et afficher le diff avant exécution coûteuse.

<a id="calcul"></a>
## 5 · Cycle de production, calcul et optimisation

```mermaid
flowchart LR
  A["Média identifié"] --> P["Sonde et index temporel"]
  P --> W["Parole"]
  P --> V["Plans et sujets"]
  W --> C["Sélection et validation"]
  V --> C
  C --> J["Révision figée"]
  J --> T["Calques et titres"]
  J --> F["Coupes et cadrage"]
  J --> M["Mixage continu"]
  V --> F
  W --> T
  F --> X["Composition image"]
  T --> X
  X --> E["Encodage et multiplexage"]
  M --> E
  E --> Q["Contrôles et revue"]
  Q --> L["Livraison de la révision"]
```

Le diagramme montre les dépendances logiques d’une campagne. Les flèches issues des observations représentent les données retenues et figées avec le projet. Une correction éditoriale crée une révision et un nouveau DAG acyclique. Une commande de sonde ou d’extraction audio n’emprunte que sa branche.

1. **Acquérir** le média autorisé et identifier les flux. Conserver origine, empreinte et correspondance proxy/original. Ne pas agrandir systématiquement une source 720p si une meilleure version alignée est disponible.
2. **Explorer** selon le brief. Politique exhaustive pour les campagnes historiques, recherche par vagues facultative. Distinguer couverture, quota, diversité et sources obligatoires. Laisser les décisions en attente sans monopoliser de modèle.
3. **Monter** les extraits approuvés et leurs corrections dans un document. Valider plages, références, marges, audio et capacité des effets. Prévisualiser les moments à risque.
4. **Résoudre** la région demandée à partir de la sortie. Propager la demande en arrière en ajoutant les marges temporelles nécessaires. Construire seulement les dépendances utiles, vérifier les caches puis choisir les passes.
5. **Exécuter** sous budget, publier chaque artefact vérifié, capturer temps et causes de repli. L’échec d’un clip n’invalide pas les autres.
6. **Vérifier et livrer** les octets exacts, le profil de campagne et la révision approuvée. Un MP4 valide sans manifeste récupérable reste à réparer. Émettre la liste de livraison seulement après contrôles et sélection.

### Fusion, matérialisation et coût réel

Un nœud logique n’implique aucun fichier. Le compilateur commence par une liste de règles testées, sans optimiseur de requêtes généraliste. Un groupe fusionné peut contenir coupe, cadrage, calques statiques, sous-titres ASS et encodage final. [Les graphes de filtres FFmpeg](https://ffmpeg.org/ffmpeg-filters.html#Filtergraph-description) constituent la première cible. Le plan reste indépendant de leur syntaxe.

| Situation | Décision |
|---|---|
| Deux demandes identiques de mots pour le même extrait | Mutualiser le producteur et partager le résultat immuable |
| Deux coupes imbriquées à vitesse 1 | Composer les intervalles si la phase, les marges et les annotations sont préservées |
| Deux redimensionnements ou deux grades | Ne pas les fusionner algébriquement par défaut. Échantillonnage, écrêtage et ordre peuvent changer les pixels |
| Sous-titres animés avec base intermédiaire actuelle | Essayer un flux de calque synchronisé dans le graphe source. Conserver un chemin témoin pour Spatial et les mélanges sensibles |
| Musique sur six scènes | Mettre en cache les images admissibles seules, mixer la musique sur toute la durée et synchroniser à l’assemblage |
| Texte traversant plusieurs scènes | Cacher le fond avant le texte puis composer le texte continu avec sa phase originale. Si le fond dépend du texte, réunir les scènes concernées |
| Transition de 12 images | Ajouter les poignées requises aux deux voisins, invalider la jonction, produire chaque image de sortie une seule fois |
| Analyse globale de sonie ou effet à état non borné | Conserver une passe globale ou un état initial validé. Un découpage arbitraire créerait des raccords audibles |
| Révision du son seul | Réutiliser le flux vidéo encodé si durée, conteneur, horodatages et paramètres restent compatibles. Vérifier le nouveau fichier |

Ne pas confondre recalcul de composition et encodage. Une modification de trois secondes peut imposer un encodage final complet. Repousser le raccord de segments H.264 jusqu’à preuve de compatibilité des images clés, du GOP et des timestamps. Un cache sans perte n’est rentable que si le calcul évité dépasse le coût de l’écriture, de la relecture et de l’assemblage.

**Première expérience temporelle.** À 48 kHz, le retard de 70 images à 24 i/s vaut 140 000 échantillons. Le chemin actuel arrondit adelay à 2 917 ms, soit 140 016 échantillons. Tester le décalage exprimé en [échantillons dans adelay](https://ffmpeg.org/ffmpeg-filters.html#adelay) après conversion à 48 kHz. Vérifier également trim, concaténation et le nombre d’images. Enlever le garde-fou des millisecondes seulement après parité. Les 16 échantillons sont un écart de calcul, pas une dérive mesurée du fichier livré.

### Clés, stockage et reprise

```text
clé logique = empreinte(type et version sémantique, paramètres canoniques,
                       intervalles et repères, entrées ordonnées par rôle)
clé physique = empreinte(clé logique, profil de précision, ressources résolues,
                         implémentation et versions pertinentes, format de sortie)
```

Exclure le numéro global de révision, le répertoire de destination et les champs éditoriaux sans effet sur le calcul. Conserver l’ordre des calques, les paramètres implicites résolus, les polices réellement choisies et les versions des modèles. Ne pas utiliser la même clé pour un proxy et un export final. Pour une source longue, une empreinte de fichier entier est acceptable en première version. Remplacer un octet invalide alors prudemment tous ses extraits. N’introduire des empreintes par segment qu’avec des dépendances de décodage correctes.

| Stockage | Politique |
|---|---|
| Mémoire | Index, polices, blocs actifs, LRU en octets. Libérer un modèle lourd avant l’encodage si nécessaire |
| Disque reconstructible | Observations, aperçus, résultats de sondes et intermédiaires choisis. Éviction par coût et récence. Épingler les travaux actifs |
| Durable | Projet, corrections, décisions, sources nécessaires, reçus et livraisons. Jamais évincés par le nettoyage de cache |

Démarrer par fichiers et métadonnées atomiques, comme Shorty 3. Ajouter un index SQLite local reconstructible seulement si la recherche par intervalle, les quotas ou la concurrence deviennent coûteux. Éviter un catalogue distribué. Pour une reprise d’une revue rapide, les statistiques de fichier peuvent servir d’indice. Pour une validation finale, vérifier le contenu et la version des contrôles.

```mermaid
stateDiagram-v2
  [*] --> Attente
  Attente --> Actif
  Actif --> Verification
  Verification --> Disponible
  Actif --> Interrompu
  Verification --> Echec
  Interrompu --> Attente
  Echec --> Attente
  Disponible --> [*]
```

Le journal de tâche fige révision, plan, références et état de chaque unité durable. Verrou par clé pour éviter deux producteurs. Écrire le résultat dans un temporaire unique sur le même volume, contrôler durée, structure et empreinte, renommer, puis publier le reçu comme dernier marqueur. Après crash entre les deux écritures, mettre en quarantaine ou réparer après contrôle. Un fichier partiel n’est jamais un hit. Vérifier le propriétaire et l’activité du processus avant de récupérer un verrou. Un repli CPU consigne une nouvelle identité physique. Une erreur de filtre ne déclenche pas de repli matériel aveugle. Annuler empêche la promotion et préserve les unités déjà validées.

### Politique initiale pour ce PC

Inventaire Windows pendant l’étude, Intel Core i5-8250U, 4 cœurs physiques et 8 processeurs logiques, Intel UHD Graphics 620, environ 7,86 Gio de RAM visibles, SSD SATA, environ 93 Gio libres sur C. Une lecture isolée indiquait seulement 693 Mio de mémoire physique libre. Cette valeur varie avec les autres applications. Mesurer la mémoire disponible avant chaque travail lourd.

| Ressource | Point de départ à tester | Règle d’adaptation |
|---|---|---|
| Calcul | 1 tâche lourde à la fois, 2 puis 4 threads pour comparaison | Éviter Whisper et un rendu lourd simultanés. Tester le chevauchement QA/rendu après mesure |
| RAM | Cache graphique de 32 Mio, essai à 64 Mio, file de 2 images | Une image RGBA portrait vaut 7,91 Mio. Comptabiliser aussi les processus enfants et la mémoire partagée avec le GPU |
| Admission | Estimer le pic de l’étape avec une marge initiale de 512 Mio | Si la marge manque, vider caches et modèles inactifs, réduire les tampons, différer la tâche ou proposer un aperçu. Aucun changement silencieux de qualité finale |
| Disque | Plafond initial de 4 Gio pour les caches reconstructibles, réserve libre de 10 Gio | Estimer avant écriture. Revenir au rendu direct si l’intermédiaire dépasse le budget |
| Aperçu | Petit côté 360 px, fenêtre de 5 s, maximum actuel 30 s | Pleine définition sur image critique pour juger netteté et texte |
| Encodeur | CPU forcé respecté. Comparer QSV et CPU sur le graphe complet | En auto, mémoriser le meilleur compromis par profil après comparaison de qualité, puis invalider si le pilote ou FFmpeg change |

Les valeurs proposées sont des paramètres d’expérience. Les mesures historiques de revue à 6,555 s puis 0,778 et 0,869 s avec cache suggèrent un gain interactif. L’essai CPU demandé à 8,844 s contre 10,902 s en QSV ne justifie pas de préférence générale. La mesure antérieure de 6,718 s de sonde pour trois MP4 contre 0,157 s de vérification d’empreintes justifie de stocker les mesures brutes et de rejouer les règles du brief.

## 6 · Ajouter un effet sans modifier les applications

**Exemple de conception · désaturation progressive d’un clip.** Le sujet perd sa couleur entre les secondes locales 2 et 3. Le titre ajouté après l’effet reste en couleur. On veut pouvoir demander un aperçu dès 2,5 s sans redémarrer la transition.

```python
with project.edit(expected_revision=7) as edit:
    edit.clip("c1").add_effect(
        Saturation(amount=Animation.linear([(2, 1.0), (3, 0.0)]))
    )
```

```json
{
  "type": "color.saturation",
  "version": 1,
  "space": "clip_local",
  "amount": {"interpolation": "linear", "keys": [[[2,1],1.0], [[3,1],0.0]]}
}
```

1. Déclarer le type, la version et les paramètres dans un registre statique. Pour v1, multiplicateur de chrominance entre 0 et 1 sur un signal SDR déclaré, luminance conservée, alpha inchangé. Première et dernière valeurs prolongées hors des clés. Refuser une valeur non finie ou des temps désordonnés.
2. Le domaine associe cet effet à la chaîne visuelle du clip, avant le titre. Aucun voisin temporel nécessaire. Le planificateur peut élider le multiplicateur constant 1. La modification touche [2, 30[ pour le clip de l’exemple, car l’état désaturé persiste après la rampe.
3. L’adaptateur FFmpeg reçoit la courbe normalisée et calcule la phase locale. Pour la fenêtre débutant à 2,5 s, le premier multiplicateur attendu est 0,5. Tester un filtre de saturation animé compatible avec le format, puis fusionner dans le graphe existant si la parité est établie. Sinon répondre UNSUPPORTED_EFFECT avec la capacité manquante. Aucun effet ignoré en silence.
4. Exclure audio, mots, visages et autres clips de l’invalidation. Recalculer seulement les blocs visuels dépendants et la sortie nécessaire. Publier la description et un exemple aux agents via capabilities.
5. Tester une mire colorée, un titre rouge au-dessus, les images avant, pendant et après la rampe, une fenêtre décalée, une source déjà grise et un aller-retour JSON. Comparer au témoin sans effet et vérifier l’audio. Les seules modifications requises sont le type, sa traduction, son enregistrement et ses tests.

Un effet dépendant d’une segmentation ajoute un port d’observation consommé avant la résolution et une référence au masque figé. Un outil de campagne qui choisit simplement une autre courbe n’ajoute aucun type. Un fournisseur supplémentaire implémente un port existant et ses tests de contrat. Attendre au moins deux extensions externes réelles avant d’investir dans la distribution de plugins.

<a id="migration"></a>
## 7 · Trajectoire de migration

**Premier périmètre à livrer après décision.** Une coupe vidéo, son d’origine, une piste de titre et une révision ciblée. Même plan depuis SDK, CLI et MCP. L’ancien exécuteur reste disponible. Ne pas commencer par le déplacement de tous les fichiers.

| Étape | Travail et points d’entrée | Condition de sortie et retour possible |
|---|---|---|
| 0 · Référence | Inventorier les fichiers non suivis nécessaires, dont Shorty 3. Figer des fixtures portables et le protocole de mesure. Relever les versions effectives | Un nouveau poste peut reproduire les tests indispensables. Aucun média client requis pour la CI |
| 1 · Lecture | Extraire la projection temporelle de [shorty3.py](../tools/shorty3.py#L213), le lecteur v1 et la validation pure. Écrire des tests différentiels de fenêtres | Mêmes éléments, mots, phases et durées sur les trois projets locaux. v1 demeure intact |
| 2 · Premier parcours vertical | Centraliser la transaction de titre, le diff, la revue et le lancement. Adapter CLI et MCP. Utiliser le rendu v1 via adaptation tant que la représentation est compatible | Modifier t1, obtenir cinq secondes de revue, restaurer et rejouer. Revenir aux commandes v1 si non pris en charge |
| 3 · Premier clip de campagne | Extraire de [cmd_batch](../tools/cli.py#L306) la résolution effective et la préparation. Convertir une coupe simple puis un duo. Préserver plan de curation, contraintes et manifeste historiques | Comparer les plans en parallèle sans double rendu systématique. Piloter par capacité et conserver le chemin [cutter](../tools/cutter.py#L82) pour les styles absents |
| 4 · Réutilisation | Brancher transcript, observations, QA et reçus. Réparer les échecs de manifeste et fiabiliser le choix CPU avant toute comparaison | Une reprise valide sans encodage, un changement de légende sans calcul vidéo, un fichier altéré détecté |
| 5 · Coût du rendu | Expérimenter séparément cache visuel du pilote, retards à l’échantillon, fusion Editorial, puis concurrence | Comparaison A/B par option. Désactiver chaque optimisation sans changer le document |
| 6 · Extension | Porter les autres styles, les variantes de campagne et Story selon leur fréquence réelle | Retirer une branche historique seulement après parité, restauration testée et absence de dépendants actifs |

Le montage `hey_girls_kevin_vertical` de [l’audit](AUDIT_INGENIERIE_SHORTY.md) constitue le premier test métier complexe. Représenter deux cadrages d’une même source sur deux couches, texte corrigé et audio décalé. Comparer la variante à la sortie du script local. La révision retenue doit être celle que désigne la livraison. Si une opération manque, refuser l’import fidèle et conserver le parcours existant.

### Ce que je reporterais

- Une réécriture de Whisper, des détecteurs ou des styles existants. Commencer par encadrer leurs entrées et sorties.
- Un rendu temps réel complet, un moteur de nœuds interactif et un langage de scripts dans le projet. Les premiers besoins sont le contrôle local et le montage reproductible.
- Une infrastructure distribuée, un ordonnanceur prédictif, un index sémantique global et le cache de chaque frame. Ils ne résolvent aucun des trois refus observés.
- Une promesse de rendu partiel universel. Pour une sortie unique peu révisée, le graphe direct peut coûter moins cher que la tenue d’un cache.

## 8 · Mesurer et décider

**Mesure produit principale.** Temps mural entre brief exploitable et premier clip accepté, puis minutes de calcul et de correction humaine par clip accepté. Rapporter séparément l’attente de décision. Une baisse du temps d’encodage ne compense pas une hausse des retouches.

### Protocole reproductible

- Corpus local de référence, pilote 52 s, story 5,375 s, long 600 s et duo vertical. Ajouter des fixtures synthétiques avec décalage initial, trous PTS, cadence variable, 30 000/1 001, audio 44,1 et 48 kHz, texte traversant et média absent. Réutiliser [le banc de synchronisation](../scripts/shorty3_bench.py) et [le profilage](../scripts/shorty3_profile.py) dans des destinations isolées.
- Même source, alimentation, résolution, versions, profil visuel et état de charge. Distinguer premier lancement, cache vide applicatif et cache chaud. Une chauffe puis cinq paires A/B en alternant l’ordre. Médiane, étendue et cas dégradés. Allonger la série pour un percentile élevé. Éviter de comparer des codecs à qualité visuelle différente.
- Relever durée de chaque étape, temps CPU, pic d’ensemble de travail du processus et de ses enfants, mémoire système disponible, pagination, octets temporaires, taux de réutilisation par coût, encodeur réellement utilisé, commandes lancées et raison de chaque invalidation. Une somme des RSS peut compter des pages partagées plusieurs fois, garder la pression système comme contrôle.
- Évaluer les agents sur les mêmes tâches et avec le même modèle. Compter appels, volume JSON UTF-8, tokens du client si mesurables, conflits, modifications hors cible et réussite sans chargement complet. Évaluer séparément les appels d’analyse et le rendu.
- Pour la qualité éditoriale, reprendre les douze passages de l’audit, en aveugle et à ordre aléatoire. Noter lisibilité, visages et gestes conservés, exactitude du texte, intelligibilité, accroche et fin. Évaluer séparément sélection à source entière et qualité à coupe fixe.

| Expérience | Seuil proposé avant généralisation |
|---|---|
| Reprise identique | Zéro transcription, zéro encodage et zéro sonde lourde si les contrôles et octets sont identiques |
| Titre sur le pilote | Aucun recalcul des observations ou du mix inchangé. Une modification interne à une scène ne reconstruit pas les cinq fonds indépendants |
| Revue locale | Fenêtre de 5 s en cache sous 1,5 s médiane sur le pilote. Pour audio seul, aucune branche vidéo si aucune dépendance visuelle |
| Agent corrigeant un titre | Aucun projet complet transmis, réponse d’inspection ciblée au plus 4 Kio pour le cas de test, aucune autre propriété modifiée, conflit détecté |
| Fusion Editorial | Au moins 20 % de temps médian gagné sur le parcours composé, qualité et texte validés, sans hausse du pic mémoire |
| Mémoire et concurrence | Viser 25 % de baisse du pic sur le style gourmand. N’autoriser deux travaux lourds que si le lot gagne au moins 10 % sans pagination durable ni augmentation des erreurs |
| Temps et son | Même nombre d’images sur les témoins CFR. Écart de placement maximal d’un échantillon dans les références PCM exactes. Sur sortie compressée, vérifier l’alignement après compensation du délai codec et l’absence de dérive croissante |
| Reprise interrompue | Interrompre après une scène, pendant le mix et entre MP4 et reçu. Aucun partiel livré, aucun artefact validé inutilement perdu |
| Maintenance | Ajouter l’effet de la section 6 sans modifier campagne, CLI, MCP, ordonnanceur ou sérialisation manuelle du manifeste |

Ces seuils sont des **critères d’acceptation proposés**, sans gain promis. La référence antérieure comptait 51 tests réussis et un test de transcription ignoré faute de média. Cette étude a ajouté des vérifications en mémoire, un inventaire matériel et une lecture des preuves existantes. Elle n’a ni rejoué la suite complète ni produit de nouveau benchmark de rendu. Les performances futures, la perception visuelle et les gains de contexte des agents restent à valider.

**Décision recommandée pour la prochaine étape.** Approuver seulement le contrat de temps, la lecture compatible et la modification ciblée de titre. Ce premier parcours teste les trois frontières les plus coûteuses à corriger ensuite, la fidélité du montage, l’indépendance du moteur et la capacité d’un agent à intervenir localement.
