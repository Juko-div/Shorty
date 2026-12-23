# Chantier 2 · Protéger le rendu actuel

Validée par l'utilisateur le : 23 décembre 2026, dans la conversation (« Okay ça marche »).

## But

Pouvoir découper le moteur au chantier 3 en sachant tout de suite si l'image ou le son a changé.

## Périmètre

- Des clips de référence courts, rendus par le moteur de production actuel (`cut_and_reframe`) :
  - les quatre styles de sous-titres : simple, Editorial, Motion et Kinetic, qui n'a aucun test aujourd'hui ;
  - les cadrages plein écran, duo et carré ;
  - titre, filigrane, bip et effets sonores.
- Une source synthétique et des plans de sous-titres fixes, pour que le résultat ne dépende ni d'un média privé ni d'une transcription.
- Un test qui compare images clés, durée, cadence et son à ces références, avec une tolérance mesurée sur plusieurs rendus identiques.
- Une commande pour renouveler une référence, à n'utiliser qu'avec l'accord de l'utilisateur.
- Fichiers : `tests/`, `scripts/`. Références légères dans le dépôt, sous forme d'images et de mesures.

## On ne touche pas

- Le moteur : aucun changement dans `tools/`. Un défaut découvert est noté et signalé, pas corrigé ici.
- Le comportement actuel, même discutable, comme les 24 i/s d'Editorial.

## Preuve attendue

- [x] Deux rendus de suite du même code passent la comparaison.
- [x] Sur une copie, un petit changement volontaire par famille (sous-titres, cadrage, habillage, son) fait échouer le test.
- [x] L'utilisateur a regardé et écouté les clips de référence, et confirme que c'est le rendu à préserver.
- [x] `check.py full` réussi, avec sa durée avant et après.

## Résultats

L'utilisateur a reçu les huit clips et confirmé le 23 décembre 2026 : « Oui, c'est le bon rendu ». Trois défauts visibles ou audibles y sont conservés tels quels et notés dans [Plus tard](../PLUS_TARD.md).

- `scripts/render_references.py` rend huit clips de 4 s avec `cut_and_reframe`. `tests/test_render_references.py` les compare aux références de `tests/references/`.
- Variation entre deux rendus du même code sur ce PC, mesurée sur les cinq premiers clips : zéro sur les images et le son. La tolérance (2 et 3 niveaux sur 255, 1 dB) ne sert qu'à absorber une mise à jour de codec.
- Sabotages sur une copie, un par essai : 24 changements réels, tous refusés à la fin. Les plus petits : 4 px sur un sous-titre, une image sur un titre ou un raccord, 1,5 dB sur le volume. Un fondu de fin modifié passait au premier essai. La source a été corrigée pour le détecter.
- `scripts/check.py full` sur `85175d0`, dossier propre : 166 tests, 1 ignoré, 352 s. Avant le chantier : 155 tests, 112 s. Une partie de l'écart vient du PC, plus lent pendant cet essai.
- Relecture par un agent sans contexte sur `611dc65` : pas d'erreur, mais des chemins de campagne sans référence. Ajoutés dans `85175d0`, qui n'a pas été relu.
- Commits : `611dc65`, `85175d0`.

**Non couvert par les références**

- Suivi d'un vrai visage, duo hybride, `stream_split`, style `spatial`, intro flash (son modèle n'est pas dans le dépôt).
- Repli vers un autre encodeur et encodeurs matériels.
- Panneaux, typographie, B-roll et style « difference » : seulement les tests plus grossiers qui existaient déjà.
- Les références valent pour ce PC : autre version de FFmpeg ou police Rubik installée, et elles peuvent échouer sans changement de code.
