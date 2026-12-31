# Chantier 21 · Shorty cadre seul, et l'agent retouche une zone en une commande

Validée par l'utilisateur le : 31 décembre 2026.

## But

1. **Shorty propose.** Il cadre les personnes sans aide, sans IA payante et sans script par clip.
2. **L'agent retouche.** Sur une demande comme « de 6 à 9 s, décale le cadre vers elle », il change seulement ce passage, en une commande, sans script.

Les deux écrivent la même chose : une liste de zones, chacune avec un début, une fin et un cadre. Ce que Shorty décide seul se corrige donc zone par zone.

## Règles choisies avec l'utilisateur, 30 décembre 2026

Pour le vertical plein écran (9:16), un cadre est posé au centre de l'image. Ensuite :

| Ce que montre le plan | Ce que fait Shorty |
|---|---|
| Une personne déjà au centre | Le cadre ne bouge pas |
| Une personne sur un côté | Le cadre se centre sur elle, et la suit en douceur si elle bouge |
| Deux personnes, ou une personne et un groupe | Écran partagé |
| L'une des deux est de dos ou coupée par le bord | Pas de partage : seulement l'autre |
| La source montre déjà deux images côte à côte | Elles passent l'une au-dessus de l'autre |
| Aucun visage fiable, ou visage trop grand pour le cadre | Image entière, pas de recadrage au hasard |

« Il faut juste que ce soit décent » : on ne cherche pas la perfection. La dernière ligne vient des essais, elle n'est pas encore essayée.

**Les règles dépendent du format** (utilisateur, 31 décembre 2026) :

| Format | Règle |
|---|---|
| Vertical plein écran | Les règles ci-dessus |
| Carré, 4:3 | Même choix de la personne et même suivi, jamais d'écran partagé. Deux personnes : les deux dans le cadre si elles y tiennent, sinon la principale |
| Stream avec webcam | Rien ne change. Le cadreur n'y touche pas |
| Image entière, flou, source déjà verticale | Rien ne change |

Le cadreur ne remplace donc pas les formats. Il choisit où regarder, à l'intérieur du format demandé.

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

- [x] La commande de mesure, sur les quinze extraits : jamais plus de 2 points sous `render`, et au moins 90 % en moyenne sur les extraits réservés.
- [ ] Un extrait sans visage, et un très gros plan, gardent l'image entière.
- [x] Carré et 4:3 : aucun écran partagé sur les mêmes extraits.
- [x] Un stream rendu avant et après : image identique.
- [ ] Cinq consignes données en français par l'utilisateur sur un vrai clip (déplacer, serrer, écran partagé, autre format, retour à l'automatique), chacune faite en une commande, sans script. Hors du passage, l'image ne change pas.
- [ ] Une campagne d'essai sur Blind Dating : moins de 15 % du temps avec des bandes noires, contre 72 à 98 % aujourd'hui.
- [ ] Mads, Heidi et Nixxi rendus par Shorty sans coordonnées, regardés par l'utilisateur à côté des versions faites à la main.
- [ ] Références de rendu : anciennes et nouvelles images montrées à l'utilisateur avant tout remplacement.
- [ ] `scripts/check.py full` réussit, et une relecture par un agent sans contexte.

## Résultats

Provisoires, 31 décembre 2026. Le nouveau cadrage sert à `render`. Les campagnes gardent l'ancien (`former_framing`, dans `tools/campaign_render.py`) jusqu'à l'accord de l'utilisateur.

**Mesure**, `scripts/measure_framing.py`, quinze extraits, quatre images par seconde, un essai. L'ancien est `render --mode full` avec son réglage par défaut (`--current`).

| | Ancien | Nouveau |
|---|---|---|
| Neuf extraits de réglage, moyenne | 79,0 % | 93,8 % |
| Six extraits réservés, moyenne | 87,9 % | 92,1 % |
| Plus faible extrait réservé, `lacy5` | 63 % | 72 % |

- Aucun extrait n'est moins bon qu'avant. `lacy3` montre l'image entière 55 % du temps, ce qui ne compte pas dans la note.
- Avec `--ratio 1`, six extraits réservés : aucun écran partagé, 90,5 % bien cadrés. Le 4:3 est couvert par un test, pas par cette mesure.
- Stream : 420 images de GTA rendues avec l'ancien et le nouveau code, sur le processeur. Empreinte des images identique.
- Retouches essayées sur un vrai clip : décaler et serrer, forme carrée, image entière, retour à l'automatique, un passage sur un stream, puis une coupe allongée. Hors des passages, aucune différence dans les images envoyées à l'encodeur, comparées en gris et en taille réduite. Les cinq consignes de l'utilisateur restent à faire.
- Trois références d'image changent : `full_simple`, `card_editorial` et `full_motion_scenes`. Elles filment une mire sans visage, donc l'image entière est montrée. Elles attendent l'accord de l'utilisateur, et `check.py full` échoue d'ici là.
