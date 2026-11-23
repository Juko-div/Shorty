# Architecture hybride de Shorty AI

## Sources de vérité

| Sujet | Référence |
|---|---|
| Fonctionnement des agents | [AGENTS.md](../AGENTS.md) |
| Contrat des artefacts et commandes | Ce document |
| Sélection et titres | [shortform-curator](agents/shortform-curator.md) |
| Composition des captions | [shorty-editorial-director](agents/shorty-editorial-director.md) |
| Valeurs typographiques et animations (`editorial` / `kinetic` / `motion`) | [styles/editorial.json](../styles/editorial.json), [styles/kinetic.json](../styles/kinetic.json), [styles/motion.json](../styles/motion.json) |
| Invariants de cadrage | [formats_spec.json](../formats_spec.json) |
| Priorités et limites historiques | [ROADMAP.md](../ROADMAP.md), [QUALITY_AUDIT.md](../QUALITY_AUDIT.md) |

Les fichiers d'entrée propres à un hôte renvoient au contrat portable. Ne pas
maintenir plusieurs constitutions ou prompts avec des valeurs divergentes.
Pour les valeurs visuelles, les champs structurés `typography`, `palette` et
`animation_policy` de la charte font foi, pas ses anciennes descriptions libres.

## Répartition des décisions

```text
Source + brief
  → Python : transcript complet horodaté + dossier de demande
  → Hôte : délégation réelle à shortform-curator
  → Curateur : bornes, titres et justifications → plan approuvé
  → Directeur éditorial : plans de captions des clips approuvés, si requis
  → Python : validation → rendu déterministe depuis les plans
  → Relecture audiovisuelle et conformité campagne → publication
```

Le moteur effectue les opérations mécaniques (Whisper, Pillow/FreeType, FFmpeg,
recadrage, validation). La **sélection finale et les titres** appartiennent
exclusivement au sous-agent sémantique ayant lu le transcript complet. Des
heuristiques peuvent aider au diagnostic, jamais approuver ou titrer en dernier ressort.

Une fin satisfaisante résout l'idée **locale** : réponse, contraste, anecdote ou
réaction intelligible. `partial_local` est accepté sans conclusion globale du
podcast. Ne pas couper une réponse ou réaction nécessaire à cette idée. Les
durées campagne sont strictes, même si cela implique moins de clips ou aucun.

## Dossier de curation

`python shorty.py analyze VIDEO` et `python shorty.py auto VIDEO` préparent :

```text
campaigns/curation/<stem>/
  request.json       # source, brief et contraintes pour le curateur
  transcript.json    # transcript COMPLET, horodaté
  instructions.md    # instructions de reprise/délégation
  plan.json          # livrable du curateur, pas une sortie approuvée automatique
  editorial/         # plans de captions référencés par les clips, si requis
```

`auto` peut préparer une source distante, mais **ne lance aucun rendu automatique**.
Lire les trois fichiers d'entrée et passer le contenu complet au sous-agent.
`--count` est une borne de demande, pas une obligation de produire ce nombre.
Ne pas remplacer le transcript complet par une fenêtre heuristique ou un résumé.

## Contrat `shorty.curation/v1`

`batch --clips PLAN.json` exige un **objet**, pas une ancienne liste. Exemple
illustratif : remplacer les chemins, hash, bornes et justifications par ceux de
la source réellement relue ; ce modèle ne constitue pas une approbation.

```json
{
  "schema_version": "shorty.curation/v1",
  "status": "approved",
  "source_path": "/absolute/path/input/interview.mp4",
  "transcript_path": "transcript.json",
  "transcript_sha256": "<SHA-256 du fichier transcript.json exact>",
  "reviewer": {
    "role": "shortform-curator",
    "name": "<identité du sous-agent ayant réellement relu>"
  },
  "clips": [
    {
      "start": 120.1,
      "end": 143.8,
      "hook_title": "Le vrai coût du choix",
      "selection_method": "semantic_subagent",
      "title_reason": "Le titre nomme le contraste réellement développé ici.",
      "local_idea": "Un choix apparemment gratuit a un coût concret.",
      "payoff": "Le locuteur explique ce coût et termine son exemple.",
      "closure_kind": "partial_local",
      "ending_reason": "L'exemple est résolu avant le changement de sujet.",
      "requires_external_context": false,
      "cuts_required_response": false,
      "editorial_plan": "editorial/clip_01.json"
    }
  ]
}
```

- `source_path` est absolu et doit correspondre à `--video` ; sous Windows,
  utiliser un chemin absolu valide pour la machine courante.
- `transcript_path` identifie le fichier complet relu ; utiliser `transcript.json`
  à côté du plan pour une résolution relative au dossier du plan.
- `transcript_sha256` lie l'approbation aux octets exacts de ce transcript.
  Toute modification du fichier impose une nouvelle vérification et un hash à jour.
- `reviewer.role` vaut `shortform-curator`, avec un `name` renseigné.
- Chaque clip fournit tous les champs de justification ci-dessus ;
  `selection_method` vaut `semantic_subagent`, `closure_kind` vaut
  `partial_local` ou `complete`, les deux drapeaux de dépendance/troncature sont `false`.
- `start` / `end` sont des secondes sur la **source**. Choisir les bornes après
  examen des mots et de la fin ; aucun snap ultérieur ne corrige le plan approuvé.
- `editorial_plan` est un chemin **relatif au PLAN**, facultatif selon le style,
  requis lorsque le rendu demande les captions `editorial_hybrid`. Ses scènes et
  mots sont horodatés **relativement au clip**, pas à la source.

`approved`, `reviewer` et les justifications sont des **attestations déclaratives**.
Le hash détecte un changement de transcript, mais ne prouve ni lecture complète,
ni identité du sous-agent, ni fidélité de ses conclusions : ce n'est pas une
signature cryptographique d'approbation. L'hôte conserve la responsabilité de
la délégation réelle et de la relecture.

## Validation, rendu et migration

```bash
python shorty.py curate-check campaigns/curation/interview/plan.json --video input/interview.mp4
python shorty.py batch input/interview.mp4 --clips campaigns/curation/interview/plan.json
```

Le batch utilise les bornes, titres et plans fournis **sans replanning ni snap**.
Ne pas contourner cette validation par `render` pour une campagne de clips non
approuvés. Les commandes de rendu individuel restent utiles pour les essais
techniques explicitement demandés, sans revendiquer une curation de production.

`--skip-existing` est sécurisé par un manifeste de rendu (`shorty.manifest/v1`)
généré à côté de chaque export (`.mp4.manifest.json`). Il vérifie l'identité cryptographique
complète (source, bornes, titre, style, options de rendu et intégrité du fichier exporté)
avant d'autoriser le saut d'un clip. Les commandes manuelles de rendu, y compris
`render` et `render-editorial`, sont limitées à `experiments/previews/`.

Pour migrer une **ancienne liste** seulement :

```bash
python shorty.py batch input/interview.mp4 --clips campaigns/old_plan.json --preview-legacy --out-dir experiments/previews/interview_migration
```

Cette exception ne permet aucune production dans `output/`. L'aperçu historique
n'est pas un plan approuvé ; refaire la curation complète pour la publication.

## Captions : charte commune

Le prompt de planification est généré depuis la charte machine, également lue
par le renderer. Ne pas recréer un prompt indépendant aux anciennes valeurs.
Repères actuels (la charte reste canonique) :

| Rôle | Police | Full / card | Réglage |
|---|---|---|---|
| Hook | Helvetica-Bold.ttf | 180 / 135 px | Blanc, tracking -6 px, ombre douce ; inchangé |
| Corps | SF-Pro-Display-Bold.otf | 85 px | Blanc, tracking exact `-0.05 * taille` |
| Grands héros internes | SF-Pro-Display-Bold.otf | 125 / 95 px | Étirement vertical 1.15, tracking exact `-0.05 * taille`, accent `#FFE45E` sans ombre |
| Amorce / résolution sobre | STIXTwoText-Regular.ttf | 56 / 42 px | Tracking 0 |
| Fin de phrase / question | RelationshipOfMelodrame.ttf | 175 / 135 px | Mode Différence |
| Annotation | dubellay.ttf | 92 / 70 px | Jaune `#ffc300`, sans ombre |

Recalculer le tracking SF Pro à la taille **effective après réduction** ; aucun
arrondi entier ne doit remplacer la proportion exacte. Respecter les limites
900 px en card et 980 px en full. Card : 1000×1000, coins 56 px, tout texte dans
la carte, aucune écriture dans les bandes noires.

Zig-Zag : 1–2 mots d'amorce / **un héros significatif** / 1–2 mots de résolution.
Les phrases longues vont en `narrative_flow`. Afficher chaque mot à son attaque
vocale, jamais anticiper la résolution. Aucun `spring_pop`, aucun zoom élastique.

`neon_flicker` est facultatif : viser **0–1**, maximum **2 par clip**, uniquement
sur un mot fort avec pause attestée ≥ 0.22 s. Le renderer normalise les usages
excessifs ou sans pause en `side_slide`. Aucune alternance cyclique ni strobe
obligatoire ; préférer glissade, montée douce ou entrée nette.

## Portabilité et limites

- Aucun fournisseur ou hôte particulier n'est requis par les fiches Markdown.
  L'hôte doit néanmoins réellement instancier et alimenter les sous-agents.
  Python ne peut pas invoquer arbitrairement les agents d'une interface externe.
- Sans délégation disponible, conserver la demande et bloquer la production,
  plutôt qu'approuver un fallback heuristique. Un modèle API peut aider à la
  composition des captions, pas remplacer la curation exigée.
- Whisper et la cadence vidéo limitent la précision acoustique ; pas de garantie
  universelle à la milliseconde, de suivi parfait ou de hook optimal.
- Le rendu dépend des versions, modèles, encodeurs et assets. Plusieurs polices
  et fichiers audio locaux sont non suivis : un clone ne garantit pas leur présence
  ni les droits de redistribution. Vérifier chemins et licences avant un transfert.
- Tests, validateurs et inspection d'images ne remplacent pas l'écoute de la
  chute ni l'audit des contraintes de publication.
