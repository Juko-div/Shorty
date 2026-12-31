# Plus tard

Toute idée hors du chantier en cours est notée ici, puis on reprend le chantier. Rien ici n'est prévu ni promis. Seul l'utilisateur fait passer une idée dans la [feuille de route](ROADMAP.md).

| Idée | Pourquoi elle attend |
|---|---|
| **Réglage des sons posés sur un mot** | Demandé par l'utilisateur, à faire après le 23 décembre 2026. Fondu d'entrée et de sortie, son qui s'efface sous la parole, volume selon la voix, moment utile vérifié à l'écoute pour les sons courants, alerte quand la fin du clip coupe un son. Il pense fournir des vidéos Instagram de référence, à déposer dans `input/references_sons/` |
| Motion design : B-rolls animés et typographie écrits en HTML, rendus en calque transparent | Reporté par l'utilisateur le 22 décembre 2026. Essai concluant sur ce PC avec Chrome : transparence correcte, 4 à 6 images par seconde. Le 24 décembre 2026, il a aussi écarté du chantier 8 Chrome, les SVG et les scènes libres. Un pilote sans dépendance ni internet a donné 5 à 6 images par seconde en 1080x1920. Le code est gardé sur ce PC dans `output/essai_chrome/` |
| Sous-titres qui combinent texte, B-roll et motion design | Dépend du motion design |
| B-roll, transitions | Après les SFX et la couleur, qui prouvent la modularité |
| Kinetic et Editorial encodés en une seule passe | Gain mesuré d'environ 30 % sur un extrait de 4 s. À confirmer sur trois sources, une fois le rendu découpé |
| Texte des styles animés qui touche le bord d'une webcam incrustée | Vu le 26 décembre 2026 sur un clip GTA en Kinetic : le visage est évité, mais pas le cadre de la webcam |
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
| Démarrage lent de chaque commande | Environ 7 s avant de commencer, car toutes chargent les outils d'analyse, `scipy` surtout. Mesuré au chantier 5 avec `shorty.py --version`. Repris dans la fiche du [chantier 16](chantiers/16-nettoyage.md) |
| Fichiers qui s'importent en rond | Trois groupes : `curation` et `curation_guard`, `cli` et `commands`, les anciens sous-titres animés et `editorial_plan`. Sans effet visible, mais on ne peut pas modifier l'un sans lire l'autre. Vu le 28 décembre 2026 à l'audit |
| Dernier sous-titre tenu jusqu'à la fin | Règle existante : si le clip finit sur un silence, la dernière phrase reste affichée. Plus visible quand on rallonge un clip. Vu au chantier 5 |
| Accents sonores sur la partie ajoutée | Rallonger un clip n'ajoute pas de bruitage aux nouveaux sous-titres. À voir avec les SFX |
| Qualité du son avec l'encodeur Intel | L'option `-global_quality` règle aussi le son : l'export diffère légèrement de celui de l'encodeur logiciel. La limiter à l'image changerait le son des clips actuels, à décider avec un avant et après. Vu au chantier 5 |
| Garder la silhouette de l'ouverture « flash » | Corriger un clip qui commence par ce flash recherche à nouveau la silhouette sur 0,6 s. La garder demanderait un gros fichier par clip. Vu au chantier 5 |
| Zones de crop dans le profil | Le chantier 14 les accepte dans le plan de montage, clip par clip. Les donner une seule fois pour toute une source reste à faire |
| Hauteur des sous-titres | Elle dépend du style et du format. Impossible de la choisir pour éviter un visage. Vu au chantier 7 |
| Mots coupés par Whisper | « ma'am » arrive en deux mots, « ma » et « 'am ». Et `clip edit` ne sait pas retirer un mot. Vu au chantier 7 |
| Couleurs des sous-titres simples | Les fichiers de `captions.written` ne disent pas la norme de couleur de la vidéo : en HD, le rouge et l'orange sortent un peu faux. Corrigé pour les styles animés. Le corriger ici change des vidéos de référence |
| **Accents du style Escalier** | La police `gropfy.otf` n'a aucune lettre accentuée ni l'apostrophe courbe. Elles sont prises dans une autre police, plus maigre. Mesuré au chantier 13 sur les polices des dix styles : c'est la seule |
| Gérer les conversations de l'application | Renommer une conversation, et la passer de Claude à ChatGPT en gardant le contexte. Vu au chantier 13 |
| Limites d'abonnement dans l'application | Claude et Codex indiquent la part déjà utilisée. L'afficher éviterait une campagne coupée au milieu. Vu au chantier 13 |
| Inventaire de `shorty.py list` | Il oublie les vidéos gardées dans `campaigns/*/input/`, 19 le 26 décembre 2026. L'application les montre. Vu au chantier 13 |
| Avancement d'un rendu | `campaign run` ne dit pas où il en est dans un format lisible par l'application. On ne voit que l'étape et son temps. Vu au chantier 13 |
| Lettres inversées et passages en gris dans l'aperçu de l'application | Editorial et Motion inversent parfois l'image sous les lettres. Le clip le fait, l'application montre ces mots en couleur unie. Vu le 26 décembre 2026, en réunissant les branches |
| Son des clips enregistré en 96 kHz | Les 20 clips Caylus sont en 96 kHz, sans que Shorty le demande. Le premier post Instagram garde bien son son. À ramener à 48 kHz, avec les références de rendu. Vu le 28 décembre 2026 |
| Formats complets dans la page « Cadres » | Écran partagé, carte, fond flou : seules les 15 fenêtres sont montrées. Vu au chantier 13 |
| **Deux campagnes sur le même compte** | La remise en file d'un post raté et les heures proposées ne regardent que la campagne du post. À traiter avant de programmer deux campagnes à la fois sur un compte. Vu au chantier 20 |
| Discussion d'un clip ouvert depuis une campagne | La demande part dans la dernière discussion, parfois celle d'une autre campagne. Vu au chantier 20 |
| Fraîcheur du contrôle « déjà sortie ? » | Schedchie répète sa réponse pendant 5 minutes : une vidéo apparue entre-temps pourrait être manquée avant une remise en file. Supposé, pas reproduit. Vu au chantier 20 |
| Studio natif | Voir la [vision Studio](archives/STUDIO.md) |
| Schedchie sans son fichier Node | Si `cli.js` est introuvable, `tools/schedchie.py` lance le fichier `.cmd`, qui interprète `&` et `%` dans un texte de post. Sans effet sur ce PC, où `cli.js` est présent. Correction : refuser au lieu de lancer le `.cmd`. Relecture de sécurité du 30 décembre 2026 |
| Téléchargement incomplet annoncé réussi | Quand la connexion coupe, yt-dlp saute les morceaux manquants et `tools/downloader` annonce « success ». Vu le 30 décembre 2026 : 9 minutes reçues sur 45. Correction : arrêt si un morceau manque, et durée reçue comparée à la durée annoncée |
| Retouche « auto » d'un passage, ou clip rallongé : décalage possible d'une image | Le passage est relu depuis un autre instant que le clip. Calculé, pas encore vu à l'image. Juste sur le clip mesuré le 31 décembre 2026 |
| `render` ne pose pas les bornes comme une campagne | `snap_short_boundaries` dans `cutter.py`, `passage.prepare` ailleurs. Relevé par la critique du 31 décembre 2026, qui a vu une fin à 198,06 s au lieu de 196,30 |
| Échec d'ElevenLabs peu visible | Le repli vers un autre service n'est dit que dans le journal, et le délai est de 120 s. Critique du 31 décembre 2026, à reproduire |
| Le contrôle qualité ne cherche ni visage coupé, ni éclair, ni texte coupé | Critique du 31 décembre 2026. L'éclair d'une image est passé à travers |
| Reprendre un ancien lot peut refaire des clips validés | Le code de transcription compte dans l'empreinte du rendu. Critique du 31 décembre 2026, à reproduire |
| `clip board` absent du serveur MCP | Un agent doit donner un numéro de plan qu'il ne peut pas voir. Vérifié dans `mcp_server.py` |
| Droits de l'assistant de l'application : filtre de `publish` sur le texte exact | Supposé par la critique du 31 décembre 2026, à tester avant de conclure |
| Hauteur du titre gardée par une retouche | Changer le texte ou le style du titre garde la hauteur calculée avant, même si le nouveau est plus grand. En attendant : `--set overlay.title.top=null`. Vu le 31 décembre 2026 |

## Questions ouvertes

- Editorial sort toujours à 24 i/s, même pour une source à 30. Est-ce voulu ? Le comportement reste inchangé en attendant la réponse.
