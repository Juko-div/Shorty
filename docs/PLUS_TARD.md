# Plus tard

Toute idée hors du chantier en cours est notée ici, puis on reprend le chantier. Rien ici n'est prévu ni promis. Seul l'utilisateur fait passer une idée dans la [feuille de route](ROADMAP.md).

| Idée | Pourquoi elle attend |
|---|---|
| Motion design : B-rolls animés et typographie écrits en HTML, rendus en calque transparent | Reporté par l'utilisateur le 22 décembre 2026. Essai concluant sur ce PC avec Chrome : transparence correcte, 4 à 6 images par seconde |
| Sous-titres qui combinent texte, B-roll et motion design | Dépend du motion design |
| Musique, B-roll, transitions | Après les SFX et la couleur, qui prouvent la modularité |
| Kinetic et Editorial encodés en une seule passe | Gain mesuré d'environ 30 % sur un extrait de 4 s. À confirmer sur trois sources, une fois le rendu découpé |
| Empreinte de rendu limitée aux effets utilisés | Possible depuis le catalogue du chantier 4 |
| Édition de la durée d'un titre et annulation ciblée | Spécification détaillée dans l'ancienne feuille de route, `git show 2a52b0b:docs/ROADMAP.md` |
| Téléchargement par extraits et cache de sources partagé | Idem |
| Rendre une vidéo depuis un paquet installé hors du dépôt | Il faudrait embarquer polices, styles, sons, modèles et `formats_spec.json`, sans lequel `shorty formats` échoue aussi |
| Hacher le contenu d'un fichier cité dans `video_filter` | Aujourd'hui, modifier une LUT sans changer son nom ne change pas l'identité du clip. À traiter avec la couleur |
| Accents du titre | Dans Advercase-Bold, police par défaut, « é » et « À » sont nettement plus maigres que les autres lettres. Vu au chantier 2 |
| Son des exports de campagne en 96 kHz | La normalisation du volume change la fréquence, le reste sort en 48 kHz. Vu au chantier 2, sur 29 exports locaux |
| Police des sous-titres « simple » | Le style demande Rubik, absente du dépôt et de ce PC. Une police de remplacement est utilisée. Installer Rubik changerait donc le rendu. Vu au chantier 2 |
| Webcam de `stream_split` | Le format la suppose toujours en haut à gauche. Sur un stream où elle est en haut à droite, la moitié basse montre du jeu. Vu au chantier 3 |
| Placement « spatial » décidé avant le rendu | Il analyse l'image déjà cadrée, entre les deux encodages. Il pourra devenir une décision avec le passage à une seule passe |
| Analyser un peu autour de la coupe | Un clip au cadrage automatique ou aux sous-titres source détectés ne peut pas être élargi au-delà de sa première coupe : rien n'y a été analysé. À décider avec le chantier 5, car analyser plus large peut changer le cadrage choisi |
| Studio natif | Voir la [vision Studio](STUDIO.md) |

## Questions ouvertes

- Editorial sort toujours à 24 i/s, même pour une source à 30. Est-ce voulu ? Le comportement reste inchangé en attendant la réponse.
