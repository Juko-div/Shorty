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

- [ ] Deux rendus de suite du même code passent la comparaison.
- [ ] Sur une copie, un petit changement volontaire par famille (sous-titres, cadrage, habillage, son) fait échouer le test.
- [ ] L'utilisateur a regardé et écouté les clips de référence, et confirme que c'est le rendu à préserver.
- [ ] `check.py full` réussi, avec sa durée avant et après.

## Résultats

En cours.
