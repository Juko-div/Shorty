# L'application Shorty

La fiche est dans [docs/chantiers/13-application.md](../docs/chantiers/13-application.md).

- `ui/` : l'interface, en HTML, CSS et JavaScript, sans étape d'assemblage.
- `src-tauri/` : la fenêtre, en Rust. Elle garde ouvert `tools/app_service.py`, qui répond avec le code de Shorty.

Les sorties viennent du dossier `output/`. Les vidéos sources viennent de `input/`, de `experiments/inputs/` et du dossier `input/` de chaque campagne. La fenêtre surveille ces dossiers. Leurs petites images sont gardées dans `temp/app` : on peut supprimer ce dossier, il se refait.

La bibliothèque montre ce que Shorty possède : `tools/caption_styles/`, `assets/fonts/`, `assets/music/`, les sons, les cadres et les ambiances du moteur, et les tables `.cube` de `input/`, `assets/` et `campaigns/`. Ajouter une ressource à sa place suffit. Les vidéos, les sons et les musiques s'ajoutent aussi depuis leur page : `tools/library_files.py` les vérifie et les copie. `ui/donnees.js` ne contient que des noms, en anglais et en français, facultatifs.

La page Campagnes lit le registre des posts de chaque campagne, `campaigns/<id>/publications/registry.json`, avec `tools/app_campaigns.py`. L'intérieur d'une campagne est dans `ui/posts.js`, le réglage du départ dans `ui/quand.js`, et le menu de choix dans `ui/choix.js`. Ses posts viennent du registre, sans interroger Schedchie. Seules les vues lui sont demandées, une fois par compte toutes les 10 minutes et seulement quand la campagne est à l'écran : `tools/publication_views.py` garde les derniers chiffres dans `campaigns/.views/views.json`. Ses boutons déplacent un post avec `tools/publication_steer.py`, et l'écran ne change qu'une fois le déplacement confirmé.

Fermer la fenêtre la cache : Shorty reste près de l'horloge, et « Quitter » dans le menu de son icône l'arrête (`src/fond.rs`). `src/suivi.rs` lance `tools/publication_watch.py` à l'heure des posts, puis montre une notification de Windows. Ce programme remet aussi en file un post raté, une seule fois. Les deux sons sont dans `src-tauri/sons/`, tirés de `assets/audio/bell_ding.wav` et `Glitch.MP3`.

L'application est écrite en anglais. `ui/langue.js` donne le français : tout nouveau texte passe par `T('…')` et s'y ajoute, un test le vérifie. La langue et les animations se changent dans les réglages.

Compiler, depuis `app/src-tauri` : `cargo build --release --features custom-protocol`. Rust 1.95 suffit.

L'application utilise le dépôt où elle a été compilée. Depuis une copie de travail sans vidéos, `SHORTY_HOME` indique le dossier qui contient `output/` et `assets/`. Cette copie peut s'ouvrir à côté de l'application.
