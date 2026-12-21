# Shorty AI

## Shorty 3 en préversion

Pour créer un film à partir d’un brief ou reprendre un montage multipiste, utiliser le [guide des agents](docs/shorty3/AGENTS.md), les [règles éditoriales](docs/shorty3/DIRECTION.md) et le [contrat du moteur](docs/SHORTY3_ENGINE.md). Le [pilote de 52 secondes](demos/dernier_pourcent/README.md) fournit un exemple de production et sa méthode de reproduction locale.

Depuis la racine du dépôt, essayer `& ./.venv/Scripts/python.exe shorty.py project capabilities`. La production repose par défaut sur les modèles de transcription déjà installés. La présence d’une clé d’API seule ne déclenche plus de transcription cloud.

## Campagnes de clips

**[Tableau de bord du projet](docs/README.md)** · [Prochain chantier](docs/ROADMAP.md) · [Vision du Studio](docs/STUDIO.md)

Shorty transforme une vidéo en clips courts pour une campagne. Un sous-agent sélectionne les passages et écrit les titres. Shorty transcrit, cadre et encode localement.

## Démarrer sous Windows

Depuis PowerShell, à la racine du dépôt. Shorty utilise Python 3.11.

~~~powershell
.\.venv\Scripts\python.exe shorty.py info
.\.venv\Scripts\python.exe shorty.py campaign list
.\.venv\Scripts\python.exe shorty.py --help
~~~

Pour reconstruire l'environnement avec pyenv-win et Python 3.11.9 :

~~~powershell
pyenv local 3.11.9
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt "sherpa-onnx>=2.0,<3" fastapi uvicorn
~~~

Les commandes du runbook fonctionnent sur Windows et Ubuntu avec Python du projet. Dans PowerShell, utiliser explicitement .venv/Scripts/python.exe ou activer la venv avec .venv/Scripts/Activate.ps1.

Le [runbook](RUNBOOK.md#identifier-la-source-et-le-brief) couvre l’identification des sources locales, des liens vidéo et des briefs Drive, puis la production et l’audit des clips. Le [guide de dépannage](TROUBLESHOOTING.md) couvre les problèmes d’environnement, de cadrage et de sous-titres.

## Fichiers du projet

| Emplacement | Contenu |
|---|---|
| input/ et experiments/inputs/ | Vidéos sources et références de test |
| campaigns/ | Profils et plans de curation |
| assets/ et models/ | Polices, sons, FX, visuels et modèles locaux |
| styles/ et formats_spec.json | Chartes et contraintes de rendu |
| tools/ et tests/ | Moteur, CLI et tests |
| output/ et experiments/previews/ | Exports et aperçus locaux |

Lancer la suite avec **python -m unittest discover -s tests -v**. Le test de transcription réelle utilise input/Pizza_Kiss16x9.mp4 et le modèle Whisper small déjà en cache. Le [contrat technique](docs/ARCHITECTURE.md) documente les plans JSON.
