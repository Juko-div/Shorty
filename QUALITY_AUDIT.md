# Audit qualité — 6 novembre 2026

## Périmètre et référence

Audit des moteurs de cadrage, présélection et captions. Référence utilisateur :
`output/let_him_mansplain/`. Les exports originaux sont conservés.

## Constats vérifiés

- Les deux exports inspectés sont en full 9:16, captions jaunes et titre permanent.
  Ils ne correspondent pas au profil actuel card / editorial_hybrid.
- Le plan large de `lhm_01_poorer_fatter_sadder.mp4` place le visage au bord droit.
- `temp/lhm_01_editorial_plan.json` contient des amorces de 3–5 mots et des
  résolutions longues, incompatibles avec le Zig-Zag minimaliste demandé.
- Le moteur réinitialisait l'alternance à chaque phrase, ignorait `dubellay`,
  animait `none`, zoomait les résolutions et déplaçait leur ancrage à chaque mot.
- Le cadrage card désactivait l'analyse multi-plans avec `is_podcast=True`.
- La calibration F0 inventait des voix gauche/droite en l'absence d'observations.
- Les tests de suivi existants reproduisent parfois une ancienne machine à états
  plutôt que d'exécuter le tracker de production.

## Corrections de cette passe

1. Module de validation `tools/editorial_plan.py` : intervalles, héros significatif,
   limites 1–2 / 1 / 1–2 mots, non-chevauchement et interdiction du spring_pop.
2. Captions : alternance persistante, Du Bellay reconnu, zéro zoom de résolution,
   animations `none` et `side_slide` respectées, montée depuis le bas, géométrie
   basée sur les glyphes, ancrage de résolution stable et bordures card protégées.
3. Timing : plan clip-relative séparé du seek source, PTS normalisés, durée explicite,
   framerate source sur render-editorial. La précision reste limitée par les
   timestamps Whisper et la durée d'une frame, pas une garantie de milliseconde.
4. Efficiences : partage des PNG identiques via hard links (copie en secours),
   encodeur matériel central avec fallback CPU, recherche des fenêtres de mots
   par bissection et suppression des départs candidats dupliqués.
5. Cadrage : analyse multi-plans card même en podcast, priorité speaker plutôt
   qu'au point milieu, abstention acoustique pour voix non calibrées/proches et
   attribution initiale au speaker observé plutôt qu'au défaut gauche.
6. Sélection : conservation des sujets (« I », « You », « En France »), contraintes
   de durée strictes, scores détaillés et statut de candidat à revoir.
7. Fiabilité : `--no-api` effectif ; panne API = transcript de reprise et erreur
   explicite, pas un plan local silencieusement approuvé. Échec de rendu = erreur,
   pas un export sans captions annoncé comme réussi.
8. Inspection réutilisable : `python shorty.py inspect <video> --samples 12`.

## Validation et limites

- Rendu v2 terminé : `experiments/previews/lhm_optionality_quality_review_v2.mp4`.
  Métadonnées : 1080×1920, 23.98 FPS, audio présent, durée conteneur 20.517s
  pour 20.48s demandées (quantification à la frame). Planche v2 à 24 échantillons.
- Validation finale de cette passe : **141 tests réussis** (`python -m unittest
  discover -s tests`), dont deux nouveaux tests contre les titres hors contexte
  et les montants inventés. Tests historiques adaptés au genre explicite.
- Le visage visible est centré dans les échantillons, mais vers 8–9s la source
  montre l'homme pendant un passage qui semble poursuivre la même intervention.
  Sans écoute, cela ne valide pas le bon locuteur. Un recadrage seul ne peut
  montrer un visage absent du plan source ; conserver le montage plutôt que
  fabriquer une continuité vidéo ou réutiliser silencieusement une autre image.
- Titres : les patterns divertissement sont désormais réservés au genre explicite
  correspondant ; les signatures business ne peuvent plus ajouter un montant ou
  une histoire sur un simple mot-clé (acceptation uniquement si titre cité).
  Les titres extractifs restent parfois faibles et doivent être relus.

### Relecture des cinq candidats automatiques

Relecture textuelle uniquement, pas approbation de publication ni adhésion aux
affirmations du podcast :

| Passage source | Diagnostic éditorial |
|---|---|
| 423.9–448.4s | Argument marché du travail → capacité à financer une famille → mariage différé. Idée identifiable, mais titre « free market » trop général ; affirmation politique à contextualiser. |
| 1511.7–1537.5s | Récit historique sur Hobbes avec chute « ugly, brutish, and short ». Début « Cannibalism took place » sans contexte ; préférer un départ contextualisé. Ancien titre taste test faux. |
| 2272.6–2296.3s | Métaphore de la ligne d'union dépendant du contexte précédent ; fin démarre un nouvel argument sur les femmes. À rejeter en l'état plutôt que forcer 15–30s. |
| 4011.9–4036.2s | Question Marcus Aurelius puis début de réponse tronquée. Pas de résolution, anecdote présentée comme légende ; prolonger jusqu'à la vraie chute ou rejeter si durée incompatible. Ancien titre red-handed faux. |
| 4061.9–4088.3s | Début « that guy / that gal » dépendant du contexte ; contraste passé/futur plus clair ensuite. À recouper avec un début autonome et une conclusion complète. |

Les scores lexicaux élevés ne signifient donc pas cinq bons clips. Le passage
optionality retenu manuellement reste l'essai le plus explicite de cette passe :
une opposition et une conclusion audibles à vérifier, pas une garantie de hook
optimal (le début « This whole perspective » reste moins direct que sa chute).

- Baseline : 125 tests passaient avant les changements.
- Nouveaux tests : `tests/test_quality_regressions.py`, appel du tracker réel avec
  faux décodeur, calibration ambiguë, géométrie/animations et validation des plans.
- Aperçu : `assets/plans/lhm_optionality_quality_review.json`, plan éditorial relu
  en session sur les mots Whisper, rendu dans `experiments/previews/` seulement.
- Cet aperçu est technique : aucune conformité sponsor ni métrique de rétention
  n'est revendiquée. Les mentions, bleep et badges de campagne ne sont pas ajoutés
  par render-editorial.

### Variante typographique validée visuellement (6 novembre 2026)

- Word by word (`narrative_flow`) : Inter-Bold → **SF Pro Display Bold**
  (`assets/fonts/SF-Pro-Display-Bold.otf`), tracking **-5 % de la taille**
  (recalculé après réduction anti-débordement).
- Héros internes uniquement : `#CC0000` → **`#009969`** (vert émeraude) ;
  hooks et Relationship inchangés. Test : `experiments/previews/lhm_optionality_sfpro_emerald_test.mp4`
  (plan `assets/plans/lhm_optionality_quality_review.json` mis à jour).
  141 tests toujours réussis.

## Travaux restant nécessaires

- Le pitch F0 n'est pas une identification fiable de personnes. Deux voix proches,
  voix off, changements de position, musique et chevauchements restent difficiles.
  Il faut une association audiovisuelle avec confiance explicite et une stratégie
  conservatrice dans les plans incertains ; pas promettre un suivi « infaillible ».
- Le suivi reste surtout centré horizontalement par plan. Il faut mesurer puis
  tester headroom, centrage vertical et mouvements intra-plan sur plusieurs vidéos.
- La présélection par mots-clés ne prouve ni cohérence thématique ni résolution.
  Les titres prédéfinis peuvent surinterpréter une phrase. Ne pas publier sans
  validation sémantique du transcript et écoute de la chute.
- Le rendu éditorial batch garde deux passes d'encodage. Une composition en une
  passe et des overlays compacts/streamés mérite un chantier séparé avec benchmark.
- La charte, le prompt et les constantes restent partiellement dupliqués. Unifier
  après validation visuelle, sans refonte massive du travail existant.
