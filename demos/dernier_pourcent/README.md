# Le dernier 1 %

Fiction française originale, 52 secondes, 24 images/s, sortie 1080 × 1920. Une mère n’a plus que 1 % de batterie pour prévenir sa fille qu’elle est venue assister à son premier concert. Six séquences graphiques, dix prises de voix, une musique et une piste de bruitages composent le montage.

## Lire ou réviser

Le film et les médias modifiables se trouvent localement dans `output/shorty3_validation/pilote/`. Les médias intermédiaires ne sont pas versionnés. Garder le dossier entier avec le projet JSON. Les prises et les graphismes sont déjà produits sur ce PC. La lecture et la révision du projet ne nécessitent pas de nouveau téléchargement.

~~~powershell
$py = '.\.venv\Scripts\python.exe'
$film = 'output/shorty3_validation/pilote/projet.json'
& $py shorty.py project validate $film
& $py shorty.py project review $film --mode preview --start 31 --duration 5
& $py shorty.py project render $film --output output/shorty3_validation/pilote/autre-export.mp4
~~~

## Recréer le film dans un dossier distinct

Lancer les commandes depuis la racine du dépôt actif. Utiliser un dossier neuf pour préserver les prises et les révisions existantes. Le film d’origine utilise le moteur vocal local Kokoro. La voix Windows française peut servir de solution de repli avec `--voice sapi`. Elle peut nécessiter un recalage des pauses.

~~~powershell
$py = '.\.venv\Scripts\python.exe'
$dest = 'output/shorty3_nouvelle_prise'
& $py demos/dernier_pourcent/voice.py --out $dest
& $py -c "import sys; from pathlib import Path; sys.path.insert(0,'demos/dernier_pourcent'); import score; score.generate(Path(sys.argv[1]))" $dest
& $py demos/dernier_pourcent/art.py --out $dest
& $py demos/dernier_pourcent/art.py --out $dest --plan
& $py shorty.py project render "$dest/projet.json" --output "$dest/film.mp4"
~~~

`voice.py --script fichier.json --out DOSSIER` accepte aussi une liste de paires `[début_en_secondes, texte]` pour un autre récit. Le fichier `voix.json` indique la durée de chaque prise. Contrôler les chevauchements avant d’utiliser ces prises comme éléments audio. Pour changer une scène graphique, éditer son dessin, puis utiliser `art.py --out DOSSIER --scenes 3` sur une copie de travail. Les indices commencent à zéro. Conserver les anciennes versions des médias et leur attribuer de nouveaux noms si les révisions antérieures doivent rester restaurables.

## Dépendances et provenance

- Scénario, graphismes et mise en scène créés pour ce pilote. Les animations sont calculées dans `art.py` à 720 × 1280 puis composées en pleine HD par le moteur. Les textes intégrés aux plaques se modifient dans le script. Le montage, la narration et les deux pistes sonores se modifient dans le JSON.
- Musique et sons de touches, vibrations et notifications synthétisés dans `score.py`. Aucune banque sonore externe utilisée.
- Police du pilote en provenance de `assets/fonts` du dépôt. Familles Inter, Montserrat et Instrument Serif. Vérifier les notices des fichiers locaux avant toute redistribution des polices.
- Voix française `ff_siwis`, indice 30, [modèle Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) et [distribution multilingue sherpa-onnx](https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/kokoro.html). Conserver la licence du modèle. Le paquet vocal se trouve dans le cache local et ne fait pas partie du projet vidéo livré.

Pour une nouvelle machine, installer le moteur de synthèse dans un répertoire séparé. Le moteur 2.0 du dépôt n’utilise plus le même système de phonétisation. Les commandes ci-dessous téléchargent des dépendances publiques, sans transfert de média.

~~~powershell
$cache = 'temp/shorty3-tts'
New-Item -ItemType Directory -Force -Path $cache | Out-Null
& ./.venv/Scripts/python.exe -m pip install --only-binary=:all: --target "$cache/compat" sherpa-onnx==1.12.40
curl.exe -fL https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-int8-multi-lang-v1_0.tar.bz2 -o "$cache/kokoro.tar.bz2"
if ((Get-FileHash "$cache/kokoro.tar.bz2").Hash -ne '72C347230107EF8A31098EC4D468A605244BEEF5F1ED00DB97EFA13518800653') { throw 'Archive différente de celle validée' }
& ./.venv/Scripts/python.exe -c "import tarfile; tarfile.open('temp/shorty3-tts/kokoro.tar.bz2').extractall('temp/shorty3-tts',filter='data')"
~~~
