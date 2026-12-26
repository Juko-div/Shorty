# Plus tard

Toute idée hors du chantier en cours est notée ici, puis on reprend le chantier. Rien ici n'est prévu ni promis. Seul l'utilisateur fait passer une idée dans la [feuille de route](ROADMAP.md).

| Idée | Pourquoi elle attend |
|---|---|
| **Réglage des sons posés sur un mot** | Demandé par l'utilisateur, à faire après le 23 décembre 2026. Fondu d'entrée et de sortie, son qui s'efface sous la parole, volume selon la voix, moment utile vérifié à l'écoute pour les sons courants, alerte quand la fin du clip coupe un son. Il pense fournir des vidéos Instagram de référence, à déposer dans `input/references_sons/` |
| Motion design : B-rolls animés et typographie écrits en HTML, rendus en calque transparent | Reporté par l'utilisateur le 22 décembre 2026. Essai concluant sur ce PC avec Chrome : transparence correcte, 4 à 6 images par seconde. Le 24 décembre 2026, il a aussi écarté du chantier 8 Chrome, les SVG et les scènes libres. Un pilote sans dépendance ni internet a donné 5 à 6 images par seconde en 1080x1920. Le code est gardé sur ce PC dans `output/essai_chrome/` |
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
| Démarrage lent de chaque commande | Environ 7 s avant de commencer, car toutes chargent les outils d'analyse, `scipy` surtout. Mesuré au chantier 5 avec `shorty.py --version` |
| Dernier sous-titre tenu jusqu'à la fin | Règle existante : si le clip finit sur un silence, la dernière phrase reste affichée. Plus visible quand on rallonge un clip. Vu au chantier 5 |
| Accents sonores sur la partie ajoutée | Rallonger un clip n'ajoute pas de bruitage aux nouveaux sous-titres. À voir avec les SFX |
| Qualité du son avec l'encodeur Intel | L'option `-global_quality` règle aussi le son : l'export diffère légèrement de celui de l'encodeur logiciel. La limiter à l'image changerait le son des clips actuels, à décider avec un avant et après. Vu au chantier 5 |
| Garder la silhouette de l'ouverture « flash » | Corriger un clip qui commence par ce flash recherche à nouveau la silhouette sur 0,6 s. La garder demanderait un gros fichier par clip. Vu au chantier 5 |
| **Webcam placée ailleurs qu'en haut à gauche** | Vraie campagne du chantier 7 : jeu en haut et webcam en bas obtenus avec `frame.duo`, mais seulement par une correction après le rendu, avec un plan factice. Il faudrait pouvoir donner la zone de la webcam dans le profil ou le plan, et changer le type de cadrage d'un clip |
| Hauteur des sous-titres | Elle dépend du style et du format. Impossible de la choisir pour éviter un visage. Vu au chantier 7 |
| Mots coupés par Whisper | « ma'am » arrive en deux mots, « ma » et « 'am ». Et `clip edit` ne sait pas retirer un mot. Vu au chantier 7 |
| **Couleurs des sous-titres décalées** | Les fichiers ASS de Shorty n'indiquent pas leur matrice de couleurs (« YCbCr Matrix »). Sur une vidéo BT.709, FFmpeg 9.0.2 rend le rouge demandé `#B32016` en `#BE2C13`. Une ligne d'en-tête devrait suffire, mais elle change le rendu et les références. L'application applique le même décalage, pour montrer ce que Shorty sort vraiment. Vu au chantier 13 |
| **Accents du style Escalier** | La police `gropfy.otf` n'a aucune lettre accentuée ni l'apostrophe courbe. Elles sont prises dans une autre police, plus maigre. Mesuré au chantier 13 sur les polices des dix styles : c'est la seule |
| Gérer les conversations de l'application | Renommer, supprimer, et passer une conversation de Claude à ChatGPT en gardant le contexte. Vu au chantier 13 |
| Limites d'abonnement dans l'application | Claude et Codex indiquent la part déjà utilisée. L'afficher éviterait une campagne coupée au milieu. Vu au chantier 13 |
| Inventaire de `shorty.py list` | Il oublie les vidéos gardées dans `campaigns/*/input/`, 19 le 26 décembre 2026. L'application les montre. Vu au chantier 13 |
| Avancement d'un rendu | `campaign run` ne dit pas où il en est dans un format lisible par l'application. On ne voit que l'étape et son temps. Vu au chantier 13 |
| Studio natif | Voir la [vision Studio](STUDIO.md) |

## Questions ouvertes

- Editorial sort toujours à 24 i/s, même pour une source à 30. Est-ce voulu ? Le comportement reste inchangé en attendant la réponse.
