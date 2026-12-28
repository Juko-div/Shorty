"""Content Rewards : essayer l'accès au compte de l'utilisateur, sans rien soumettre."""
import sys


def _text(value):
    """A text written by others, on one line and without what could drive the terminal."""
    return " ".join("".join(letter if letter.isprintable() else " " for letter in str(value)).split())


def cmd_rewards(args):
    from tools.content_rewards import RewardsError, trial
    try:
        campaigns, out = trial(lambda text: print(text, flush=True))
    except RewardsError as error:
        print(f"\nEssai arrêté ({_text(error.code)}). {_text(error)}")
        sys.exit(1)
    print(f"\nCampagnes visibles par Shorty : {len(campaigns)}")
    for item in campaigns:
        platforms = ", ".join(_text(platform.get("platform")) for platform in item.get("platforms") or []) or "plateformes non précisées"
        state = {"active": "ouverte", "paused": "en pause"}.get(item.get("status"), item.get("status"))
        print(f"- {_text(item.get('name'))} ({_text(state)} ; {platforms}) {_text(item.get('id'))}")
    print("\nRien n'a été soumis." + (" Shorty est déconnecté et n'a rien gardé." if out else ""))


def add_parser(subparsers):
    parser = subparsers.add_parser("rewards", help="Content Rewards : essaie l'accès au compte, sans rien soumettre.")
    actions = parser.add_subparsers(dest="action", required=True)
    text = "Ouvre la page de connexion, liste les campagnes rejointes, puis se déconnecte. Lecture seule, rien n'est gardé."
    actions.add_parser("try", help=text, description=text)
    parser.set_defaults(func=cmd_rewards)
