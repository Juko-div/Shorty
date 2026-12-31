# Chantier 21 · Shorty cadre seul, et l'agent retouche une zone en une commande

Validée par l'utilisateur le : 31 décembre 2026.

## But

1. **Shorty propose.** Il cadre les personnes sans aide, sans IA payante et sans script par clip.
2. **L'agent retouche.** Sur une demande comme « de 6 à 9 s, décale le cadre vers elle », il change seulement ce passage, en une commande, sans script.

Les deux écrivent la même chose : une liste de zones, chacune avec un début, une fin et un cadre. Ce que Shorty décide seul se corrige donc zone par zone.

## Règles de l'utilisateur

Redites par l'utilisateur le 31 décembre 2026, après la première version. Elles remplacent celles du 30 décembre. L'écran partagé automatique est abandonné, et l'image entière avec des bandes noires n'avait jamais été demandée.

Le cadre est posé au centre de l'image.

| Ce que montre le plan | Ce que fait Shorty |
|---|---|
| Quelqu'un d'important est au centre | Le cadre reste au centre |
| Personne au centre, quelqu'un sur un côté | Le cadre va sur cette personne |
| Quelqu'un de plus proche de la caméra sur un côté | Le cadre va sur cette personne |
| Plusieurs personnes sur les côtés | Le sujet principal, ou celui qui parle |
| Personne nulle part | Le cadre reste au centre |
| La personne sort du cadre | Le cadre la suit en douceur |

- Jamais d'écran partagé automatique. Il reste possible sur demande : `--duo-mode split`, ou une retouche.
- Le carré et le 4:3 suivent les mêmes règles, avec un cadre plus large.
- Le stream avec webcam, le flou, l'image entière et les sources déjà verticales ne changent pas.
- Un agent léger, `shorty-monteur` (Sonnet, effort low), relit et améliore les clips quand on le demande. Le moteur fait le gros du travail : le but est du volume, de bons clips et peu de tokens.

**Celui qui parle passe avant tout le reste**, même devant quelqu'un de silencieux au centre. L'utilisateur a demandé de vraiment le savoir le 31 décembre 2026 : le premier indice, un simple mouvement de pixels sur la bouche, avait choisi le mauvais homme. Il est remplacé par LR-ASD (licence MIT), un modèle local qui compare la voix et le visage. Il n'est utilisé que si plusieurs grands visages sont visibles. Personne ne parle : la règle du centre.

## Constat, prototype du 30 décembre 2026

Prototype hors moteur, en objets, dans `experiments/previews/cadreur/` (dossier ignoré par Git). Réglages choisis sur neuf extraits, puis figés avant les six extraits réservés ci-dessous. Quatre images par seconde, un essai. « Bien cadré » : chaque zone contient un visage entier, et aucun visage important n'est tranché. Les images sans visage ne comptent pas.

| Extrait réservé | Nouveau | `render` | Campagnes |
|---|---|---|---|
| Blind Dating, 700 à 725 s | 100 % | 92 % | Bandes noires 98 % du temps |
| Blind Dating, 2250 à 2275 s | 90 % | 89 % | Bandes noires 72 % du temps |
| Lacy 02-13-19, 5 à 35 s | 82 % | 65 % | Bandes noires 100 % du temps |
| Lacy 03-04-08, 10 à 40 s | 91 % | 88 % | Bandes noires 100 % du temps |
| Interview `joie`, 0 à 20 s | 100 % | 100 % | Bandes noires 82 % du temps |
| Interview `double`, 0 à 20 s | 100 % | 100 % | Bandes noires 10 % du temps |

- Changer les réglages ne fait presque rien : toutes les variantes essayées donnent de 92 à 94 % sur les neuf premiers extraits.
- Redécider toutes les deux ou trois secondes dans un long plan n'aide pas. Choisir le meilleur sujet sur tout le plan aide.
- La mesure ne dit pas si la personne montrée est la bonne. Elle est complétée par un contrôle à l'œil.
- Défauts vus : caméra à la main dans une foule, visages de statues ou d'affiches pris pour des personnes, recadrage sur une manche ou un bras quand il n'y a pas de visage.

Essai du 31 décembre 2026 sur quatre extraits jamais vus, réglages figés, 18 images regardées par extrait, sans mesure :

- Deux personnes face caméra (Mya Angelise, 230 à 255 s et 555 à 580 s) : bon. L'objet posé entre elles est souvent tranché.
- Stream (Caylus, 370 à 395 s) : raté pendant le jeu, le cadre suit la webcam et perd le jeu. Le format stream reste donc à part.
- Film (Road House 2, 8 à 35 s, bande centrale d'une source carrée) : raté. Très gros plans tranchés, dos et bras.

## Constat, retouche d'un clip

Vérifié dans le code le 31 décembre 2026.

| Demande | Aujourd'hui | Ce qui manque |
|---|---|---|
| Voir les zones d'un clip | `clip show` les liste si le clip a été monté avec `frame.shots` | Un cadrage automatique d'un autre type n'a pas de zones à montrer |
| Déplacer le cadre sur un passage | Réécrire toute la liste `shots` avec `clip edit --set` | Une correction qui vise un seul passage |
| Passer en écran partagé sur un passage | Pareil, avec `split` ou `areas` | Pareil |
| Changer de format sur un passage | `frame.window` avec `during` : carré, 4:3, 16:9 et autres | Le demander comme les autres retouches |
| Serrer ou élargir le cadre | Absent : `focus` prend toute la hauteur | Un zoom |
| Montrer la source avec le cadre dessus | Absent : `clip preview` montre le résultat seulement | Une image de la source, le cadre dessiné et des repères |

Les trois clips Blind Dating ont été rendus depuis une vidéo déjà montée à côté : leur montage ne contient aucune zone. C'est le bricolage à supprimer.

## Périmètre

1. **Le cadreur**, nouveau module en objets : lecture de la source, personnes, décision, mouvement. Il rend le même plan de cadrage que celui déjà compris par le rendu.
2. **Mesure rejouable** : la note de cadrage du prototype devient une commande, avec les vrais extraits quand ils sont présents.
3. **Retouche par zone**, dans `clip edit` et les outils MCP. Une correction donne un passage et un cadre. Shorty coupe la zone aux bons endroits et ne touche pas au reste :
   - déplacer le cadre, en position sur la source ou en décalage ;
   - serrer ou élargir ;
   - centrer une personne, écran partagé, deux zones au choix, image entière ;
   - changer de forme : carré, 4:3, 16:9 ;
   - revenir au choix automatique de Shorty.

   Le passage se donne en secondes du clip ou par des mots. `clip preview` montre la source avec le cadre dessiné et des repères, à côté du résultat, avant tout rendu.
4. **Branchement** : d'abord `render --mode full`, puis le carré et le 4:3, puis les campagnes. Un choix imposé à la main (`edit_plan`, `framing_focus`) garde toujours la priorité.
5. **Ménage** : l'ancien code de cadrage n'est retiré qu'une fois les deux branchements validés à l'image.

## On ne touche pas

- Les sous-titres, les titres, le son.
- Le format stream avec webcam, l'image entière, le flou, les sources déjà verticales. Leur rendu automatique reste identique.
- Un clip en plusieurs morceaux de la source : [chantier 22](22-montage-sans-bricolage.md).
- Les clips déjà rendus et les posts.

## Plus tard

- Savoir qui parle, pour choisir entre deux personnes dans un long plan.
- Garder entiers les textes incrustés et les gestes à deux, comme une poignée de main.
- Reconnaître une personne d'un plan à l'autre et écarter celles que le brief interdit : [chantier 22](22-montage-sans-bricolage.md).

## Preuve attendue

- [ ] La commande de mesure, sur les quinze extraits : jamais plus de 2 points sous `render`, et au moins 90 % en moyenne sur les extraits réservés. Presque : 89,5 %, et `lacy6` perd 4 points.
- [x] Un plan sans personne garde le cadre au centre.
- [x] Carré et 4:3 : aucun écran partagé sur les mêmes extraits.
- [x] Un stream rendu avant et après : image identique.
- [ ] Cinq consignes données en français par l'utilisateur sur un vrai clip (déplacer, serrer, écran partagé, autre format, retour à l'automatique), chacune faite en une commande, sans script. Hors du passage, l'image ne change pas.
- [ ] Une campagne d'essai sur Blind Dating : moins de 15 % du temps avec des bandes noires, contre 72 à 98 % aujourd'hui.
- [ ] Mads, Heidi et Nixxi rendus par Shorty sans coordonnées (fait), regardés par l'utilisateur à côté des versions faites à la main.
- [ ] Références de rendu : anciennes et nouvelles images montrées à l'utilisateur avant tout remplacement.
- [ ] `scripts/check.py full` réussit, et une relecture par un agent sans contexte.

## Résultats

**Première version, 31 décembre 2026 au matin : refusée par l'utilisateur.** Elle partait du visage au lieu du centre, partageait l'écran d'elle-même et montrait l'image entière sans visage.

**Deuxième version**, règles ci-dessus, 31 décembre 2026.

`scripts/measure_framing.py`, quatre images par seconde, un essai. « Ancien » est `render --mode full` d'avant le chantier (`--current`).

| | Ancien | Première version | Deuxième version |
|---|---|---|---|
| Neuf extraits de réglage | 79,0 % | 93,8 % | 90,6 % |
| Six extraits réservés | 87,9 % | 92,1 % | 89,5 % |
| Écran partagé | 0 % | jusqu'à 45 % du temps | 0 % |

- La règle du centre coûte un peu dans la note : elle laisse parfois un voisin tranché au bord du cadre. Extrait en recul sur l'ancien : `lacy6`, 76 % contre 80 %. La règle des plans larges a été resserrée après cette mesure et recontrôlée sur cinq extraits seulement.
- En 4:3, six extraits réservés : 90,9 %, aucun écran partagé.
- Mads, Nixxi et Heidi rendus sans coordonnées. Essai du monteur (Sonnet, effort low) sur ces trois clips et un Lacy : 16 appels d'outils, environ 112 000 tokens, 8 minutes, rendus compris. Il a corrigé deux plans sur Mads et deux sur Nixxi, et signalé les plans qui montrent des femmes interdites par le brief.
- Trois références d'image changent encore : l'ancien code voyait un faux visage dans la mire et décalait le cadre, le nouveau reste au centre. Elles attendent l'accord de l'utilisateur, et `check.py full` échoue d'ici là.
- Troisième version, avec LR-ASD (`tools/decide/speaking.py`, `models/speaking_lr_asd.onnx`, converti du dépôt officiel, écart d'un millionième avec l'original). Sur le plan de Lacy qui avait raté, « Hey Gemini » lui donne jusqu'à +4,7, contre moins de 0 pour l'homme en noir. Regardé sur huit extraits, sans vérité terrain à l'oreille. Mads, plans 1 et 3, sont justes sans agent. Les mesures du tableau datent de la deuxième version.
- Les campagnes gardent l'ancien cadrage, sauf avec `"framing_focus": "people"`.
