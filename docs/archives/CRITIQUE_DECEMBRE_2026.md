# Critique complète de décembre 2026

Faite par un agent indépendant le 23 décembre 2026, après la réarchitecture. Points marqués « vérifié » : revérifiés ensuite par l'agent principal. Les autres viennent de l'agent critique seul.

**Verdict** : le moteur est sain, un effet simple s'ajoute en un seul fichier. Cette modularité s'arrête aux sous-titres avancés, où un nouveau style touche environ dix endroits.

## Défauts et chantier qui les traite

| Défaut | Chantier |
|---|---|
| Position des sous-titres imposée par le style et le format. Texte sur les cheveux ou le visage. Vérifié | 8 |
| Zones sûres écrites dans `formats_spec.json`, mais non garanties | 8 |
| 37 noms de styles simples pour 20 styles distincts. Vérifié | 8 |
| `shorty templates` annonce « Arial, 14 » pour les styles avancés. Vérifié | 8 |
| Style par défaut `simple` : police Rubik absente. Vérifié | 8 |
| Trait d'union trop espacé dans le titre avec Advercase | 8 |
| Vidéos HDR jamais converties : aucun `tonemap` ni `zscale` dans `tools/`. Vérifié dans le code | 9 |
| Ordre des couleurs différent entre un plan et une correction. Vérifié | 9 |
| Chaque effet de couleur repasse en 8 bits | 9 |
| Un son ajouté passe après le fondu final, donc coupé net en fin de clip. Ordre vérifié | 10 |
| Recherche de sons littérale : « woosh » 3 sons, « whoosh » 2, « swoosh » 0. Vérifié | 10 |
| Aucun effacement du son sous la voix, sons jamais écoutés | 10 |
| Son des clips en 96 kHz, alors que `formats_spec.json` demande 44,1 ou 48 | 10 |
| Un seul calque à la fois pour les images dessinées, en deux encodages | 11 |

## À ne pas toucher

Montage et ancres sur les mots, un effet par fichier, boucle `clip show`, `preview` et `edit`, codes d'erreur, clips de référence, volume global.

## Non vérifié

Écoute humaine des sons, vraie source HDR, encodeurs matériels, vitesse sur un PC libre, licences des polices, des sons et des musiques.
