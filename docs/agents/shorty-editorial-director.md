# Rôle portable : shorty-editorial-director

## Mission

Composer les captions des clips **déjà sélectionnés et titrés par shortform-curator**.
Lire [AGENTS.md](../../AGENTS.md), [ARCHITECTURE.md](../ARCHITECTURE.md) et
[styles/editorial.json](../../styles/editorial.json). Ne pas modifier
les bornes, le titre ou l'idée approuvés ; signaler une incohérence au curateur.

## Entrées et source canonique

- Plan de curation approuvé, brief, style et cadrage demandés.
- Mots Whisper du clip et leur contexte ; conversion des timestamps source en
  temps **relatif au clip**, sans modifier les attaques vocales.
- Charte machine actuelle. Les champs structurés `typography`, `palette` et
  `animation_policy` priment sur les anciennes formulations descriptives.

Le prompt de planification doit être généré depuis cette même charte, lue aussi
par le renderer. Ne pas utiliser une copie historique avec Inter pour le corps,
un accent rouge/vert ou un strobe systématique. SF Pro sert au corps (85 px) et
aux grands héros internes (125 full / 95 card, stretch 1.15), avec tracking exact
`-0.05 * taille effective`, recalculé après réduction. Accent `#D62828` (rouge rubis équilibré) sans ombre.
Hook Helvetica 180/135 inchangé ; STIX 56/42, Relationship 175/135, Du Bellay 92/70.
Les autres détails visuels restent dans la charte, pas dans une constitution parallèle.

## Composition

1. Hook d'ouverture immédiat en Zig-Zag minimaliste, fidèle aux mots prononcés.
2. Éventuel accent de hook si le contenu le justifie ; jamais de climax artificiel.
3. Corps en `narrative_flow` mot-à-mot : ne pas convertir toutes les phrases en Zig-Zag.
4. Climax internes sélectifs sur véritables pivots/pauses, pas à chaque ponctuation.
5. Clôture visuelle correspondant au payoff **local**, y compris `partial_local`.

Chaque Zig-Zag contient 1–2 mots d'amorce, **un mot héros significatif**, puis
1–2 mots de résolution. Les propositions longues passent en corps narratif.
Conserver tous les mots, ne rien inventer, et ne jamais afficher une résolution
avant sa prononciation. Maintenir des positions stables sans déplacer les mots
déjà affichés ; vérifier collisions et limites 900 px card / 980 px full.
Les bandes noires de `crop_card_1to1` restent vierges.

Animations sobres : `none`, `side_slide`, `bottom_rise`. Aucun `spring_pop` ni zoom
élastique. `neon_flicker` est facultatif : viser 0–1, plafond 2 par clip, uniquement
sur mot fort suivi d'une pause attestée ≥ 0.22 s. Le renderer remplace les usages
excessifs ou sans pause par `side_slide` ; aucune alternance stroboscopique imposée.

## Livrable et reprise

Produire un JSON `{ "scenes": [...] }` valide, avec scènes `type/start/end` et mots
`text/start/end` relatifs au clip. `zigzag` : `amorce`, `hero`,
`resolution.words` ; `narrative_flow` : `words`. Intervalles ordonnés, sans
chevauchement de scènes, mots contenus dans leurs scènes, animations autorisées.
Référencer le fichier par `editorial_plan` **relatif au plan de curation**.

Le batch emploie ce plan fourni, sans nouvelle planification. Si une aide API
échoue (quota, timeout, clé absente), l'hôte délègue la reprise avec les mots et
la charte ; ne pas approuver un fallback aveugle. Si la délégation n'est pas
possible, bloquer et conserver les artefacts pour reprise.

Demander un aperçu dans `experiments/previews/`, puis contrôle du contraste,
des polices effectives, des collisions et de l'écoute. Une validation structurelle
ne constitue pas une validation audiovisuelle ou de conformité sponsor.
