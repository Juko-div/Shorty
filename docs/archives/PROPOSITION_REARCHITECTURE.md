# Shorty · Contre-audit et proposition de réarchitecture

> **Référence pour le diagnostic et l’architecture.** L’ordre des travaux est celui de la [feuille de route](../ROADMAP.md), qui remplace la section 5. Shorty 3 a été retiré au [chantier 7](../chantiers/07-moteur-unique.md) au lieu d’être fusionné.

22 décembre 2026, sur `refactor/shorty-engine` à `2ba65df`, modifications locales comprises. Proposition à valider, aucun code du moteur modifié.

## 1. Verdict

**Le plan d'Astra est bon et je garde sa destination** : un montage unique et éditable, un moteur indépendant des campagnes, des analyses séparées des décisions.

**Son ordre d'exécution pose problème.** Le nouveau moteur a été construit à côté de l'ancien, et la production utilise toujours l'ancien. Shorty a donc deux moteurs à maintenir, plus un convertisseur entre les deux.

**Ma proposition** : transformer le moteur de production lui-même, étape par étape, et supprimer l'ancien code à chaque étape.

| Depuis `shorty-pre-engine` | Constat |
|---|---|
| Code ajouté dans `tools/` | +3 227 lignes, −524 |
| `cutter.py`, qui rend les clips de campagne | +5, −19. La fonction principale fait toujours 626 lignes et 39 paramètres |
| `reframer.py` (2 113 lignes) | Inchangé |
| `campaign_run.py` | +1 ligne. Il fabrique toujours des arguments de ligne de commande pour appeler le reste |
| Ce que la campagne utilise du nouveau moteur | Un conteneur d'options, deux règles de titre et de fondu, un cache d'images, la normalisation des visages, la variante duo |

## 2. Ce que j'ai vérifié

### Le problème de fond

`cut_and_reframe` fait trois métiers à la fois : il **décide** (détection de visages, de sous-titres incrustés, de jurons), il **compose** (un graphe FFmpeg assemblé par morceaux de texte) et il **exécute**. Conséquences :

- **Modifier un titre relance l'analyse.** Sur un extrait de 4 s, elle prend environ 8 s sur 23.
- **Un clip de campagne livré n'est pas éditable.** Il faut le convertir, et `campaign_project.py` consacre l'essentiel de ses 281 lignes à lister les écarts ou à refuser.
- **Chaque effet doit être ajouté à plusieurs endroits** : CLI, profil, résolution, manifeste, cutter, puis moteur Shorty 3.
- **Le repli d'encodeur existe en six exemplaires** : cutter, Editorial, Kinetic, Motion, Shorty 3 et son cache.

### Défauts constatés

| Défaut | Preuve | Effet |
|---|---|---|
| Chaque modification de projet relit toute la source | Changer un mot : 555 Mio relus, 2 à 4,5 s. Le journal indique environ 20 s de validation pour 2 Go | Édition interactive impossible sur une longue vidéo |
| Force de netteté absente de l'identité du clip | `sharpen` 0,3 et 1,5 donnent la même empreinte | `--skip-existing` peut garder l'ancien rendu |
| Option inconnue ignorée par le manifeste | Testé avec une option fictive | Tout nouvel effet peut provoquer une fausse reprise |
| Editorial sort à 24 i/s | Source à 30 i/s, sortie à 24. Simple, Kinetic et Motion gardent 30 | Saccades possibles, sauf si c'est voulu |
| Kinetic n'a aucun test | Aucune occurrence dans `tests/`, alors qu'il sert dans 10 des 26 exports locaux | Le style composé le plus utilisé n'est pas protégé |
| Verrou de projet jamais récupéré | Un fichier `.lock` orphelin bloque toute modification | Projet bloqué après un plantage |
| Reprise liée au texte français des erreurs | `startswith("Durée")` dans `campaign_run.py` | Reformuler un message change le comportement |
| Toute modification de `tools/` invalide les clips | L'empreinte couvre tous les `.py`, galerie et MCP compris | Rendus refaits pour rien |
| Paquet installé incomplet | `config.py` n'est pas inclus, 15 modules l'importent | Commande `shorty` inutilisable hors du dépôt (déduit de la configuration, non testé par installation) |

Astra avait déjà signalé dans son audit les messages français, l'empreinte trop large et les arguments fabriqués. Ces trois points restent à faire.

### Mesures

- **Tests** : 130 exécutés, 129 réussis, 1 ignoré, 221 s. Ils couvrent surtout le nouveau moteur.
- **Sous-titres Kinetic en une passe** (prototype jetable, 4 s d'une source réelle, CPU, deux essais) : 22,8 à 23,3 s aujourd'hui, 15,7 à 16,7 s en une passe, soit environ 30 % de moins. Même nombre d'images, écart moyen de luminance de 0,7 sur 255. À confirmer sur d'autres sources et des durées plus longues.

## 3. Architecture proposée

```text
 CLI · MCP · Studio            traduisent une demande, rien d'autre
          │
 Applications                  campagne · projet · story
          │
          ├── Décider          bornes, cadrage, textes     → produit un Montage
          ├── Éditer           opérations, révisions       → produit un Montage
          └── Rendre           Montage → graphe → FFmpeg   → produit un MP4 et un reçu
```

**La règle centrale : le `Montage` est le seul passage entre décider et rendre.** Le rendu ne lance aucun détecteur et ne lit aucun profil de campagne. Mêmes sources et même montage, même vidéo.

### Le Montage

Une valeur immuable, enregistrée en JSON à côté de chaque clip livré :

```python
@dataclass(frozen=True)
class Montage:
    output: Output              # taille, cadence, encodeur
    media: tuple[Media, ...]    # fichiers identifiés par empreinte
    nodes: tuple[Node, ...]     # plans, calques et sons, dans l'ordre
    provenance: dict            # profil, plan approuvé, bornes d'origine

@dataclass(frozen=True)
class Node:
    id: str
    type: str                   # "frame.split", "captions.kinetic", "audio.bleep"
    at: Fraction
    duration: Fraction
    params: Mapping
```

Le format v1 de Shorty 3 reste lisible. Je ne crée une v2 sur disque que lorsqu'un effet de campagne ne peut pas s'y exprimer.

### Une capacité, un fichier

Un effet déclare tout ce qui le concerne au même endroit :

```python
class Sharpen(Capability):
    type, stage = "image.sharpen", Stage.IMAGE

    @dataclass(frozen=True)
    class Params:
        amount: float = 0.8

    def compile(self, node, graph):
        graph.video(f"unsharp=5:5:{node.params.amount}:5:5:0")
```

La validation, l'identité du clip, l'aide CLI et le schéma MCP en découlent. Oublier un paramètre dans l'identité devient impossible, puisque le montage entier y entre.

### Organisation du code

```text
tools/engine/                 le paquet d'Astra, conservé et étendu
  model/                      temps, Montage, opérations, validation, lecture v1
  capabilities/               un fichier par effet
  graph.py                    entrées et étiquettes FFmpeg, sans remplacement de texte
  run.py                      l'unique lancement d'encodage : repli, annulation, écriture sûre
  store.py                    révisions, verrous, empreintes, reçus
tools/decide/                 bornes, cadrage, sous-titres
tools/apps/                   campagne, projet, story
```

Quatre règles, vérifiées par un test d'imports :

1. `engine` n'importe ni `decide`, ni `apps`, ni la CLI.
2. Seul `run.py` encode une vidéo livrable. Les proxys d'analyse restent dans `decide`.
3. `apps` appelle des fonctions, jamais un analyseur d'arguments.
4. Les erreurs portent un code stable. Le français reste à l'affichage.

### Les sous-titres animés

Les styles gardent leur dessin et perdent leur code d'encodage.

- **Editorial, Kinetic** : ils fournissent des images transparentes, envoyées dans le graphe principal. Une seule passe.
- **Spatial** : le placement devient une décision, calculée avant le rendu.
- **Motion** : il transforme l'image source elle-même. Il garde deux passes pour l'instant.

## 4. Ce que je change par rapport au plan d'Astra

| Sujet | Astra | Ma proposition |
|---|---|---|
| Stratégie | Nouveau moteur à côté, bascule après parité | Transformer le moteur de production en place |
| Campagne vers projet | Convertisseur avec liste d'écarts | Aucun convertisseur : la campagne produit directement un Montage |
| Preuve de non-régression | Comparer des vidéos rendues | Comparer d'abord le graphe FFmpeg, sans rendu, puis quelques vidéos témoins |
| Fin d'étape | Démonstration et journal | Ancien code supprimé |
| Arborescence | Nouveau paquet `src/shorty`, six familles | Le paquet actuel, trois familles |
| Documentation | Journal détaillé par livraison | Un tableau d'état et les décisions |

Je conserve son modèle temporel, ses révisions, ses corrections groupées, sa séparation entre observation et décision, son cache de contrôle qualité et ses reports : pas de rendu distribué, pas de base centrale, pas de Studio natif maintenant.

## 5. Plan de migration

Chaque étape est livrable seule et laisse la production fonctionnelle.

| Étape | Travail | Terminé quand | Taille |
|---|---|---|---|
| **0 · Réparer** | Défauts de la section 2 : empreintes gardées sur disque, netteté, options inconnues refusées, verrou, codes d'erreur, paquet | Changer un mot ne relit plus la source. Un test par défaut | S |
| **1 · Protéger** | Figer le graphe FFmpeg des combinaisons utilisées : `full`, `blur`, `split` avec `simple`, `kinetic`, sans texte, puis Editorial. Séparer tests rapides et tests de rendu | Une modification involontaire du rendu est détectée sans encoder | M |
| **2 · Découper** | Séparer `cut_and_reframe` en décider, composer, exécuter | Graphes identiques. La fonction de 626 lignes a disparu | L |
| **3 · Unifier l'encodage** | Un seul `run.py` | Les six replis d'encodeur sont remplacés par un seul | M |
| **4 · Rendre éditable** | Enregistrer le Montage de chaque clip. Brancher dessus les corrections de titre, sous-titres et cadrage | Corriger le titre d'un clip de campagne sans analyse. `campaign_project.py` et `duo_revision.py` supprimés | L |
| **5 · Accélérer** | Kinetic et Editorial en une passe. Identité limitée aux capacités utilisées | Gain confirmé sur trois sources. Modifier la galerie n'invalide aucun clip | M |
| **6 · Fusionner** | Shorty 3 passe par le même rendu. `reframer.py` découpé. La campagne appelle des fonctions | Un seul moteur dans le dépôt | L |
| **7 · Créer** | Musique, B-roll, transitions, couleur | Un effet = un fichier et ses tests | — |

**L'étape 4 est celle qui change le produit** : tout clip livré devient un projet que toi ou un agent pouvez retoucher.

### Règles de conduite

- Pas de nouvelle fonctionnalité avant la fin de l'étape 4, sauf urgence de production.
- Une étape qui n'a rien supprimé n'est pas terminée, sauf les étapes 0 et 1.
- Une livraison sans exécution réelle n'est pas marquée comme faite. Le journal contient quatre livraisons d'abord relues sans être exécutées, dont une à la demande explicite. Elles ont été testées ensuite.
- Les anciens lots gardent leurs manifestes et ne sont pas rendus à nouveau.

### Risques

| Risque | Réponse |
|---|---|
| Graphe identique mais décision différente | Tester les décisions à part, avec des visages et des mots fixés |
| Régression visuelle sur un style rare | Les styles absents des 26 exports restent sur l'ancien chemin jusqu'à leur propre test |
| Une passe plus gourmande en mémoire | Mesurer le pic avant d'activer : la machine n'avait que 1,1 Gio libre pendant les tests |
| Étape 2 trop longue | La découper par bloc : son, habillage, sous-titres, cadrage |

## 6. Limites de cet audit

- Aucune campagne complète relancée, aucune écoute ni revue visuelle des exports.
- `reframer.py`, la curation et la transcription ont été lus partiellement. Je n'y propose qu'un découpage, pas de changement d'algorithme.
- Les fréquences d'usage viennent de 26 manifestes présents sur cette machine, dont 4 issus de bancs d'essai.
- Les temps viennent d'un seul PC, avec peu de répétitions.
