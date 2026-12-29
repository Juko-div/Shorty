"""Content Rewards : essayer l'accès au compte de l'utilisateur, ou soumettre un seul post choisi par lui."""
import sys


def _text(value):
    """A text written by others, on one line and without what could drive the terminal."""
    return " ".join("".join(letter if letter.isprintable() else " " for letter in str(value)).split())


def _say(text):
    print("\n".join(_text(line) for line in text.split("\n")), flush=True)


def cmd_rewards(args):
    from tools.content_rewards import RewardsError
    try:
        _submit(args) if args.action == "submit" else _try()
    except KeyboardInterrupt:
        print("\nArrêté à ta demande.")
        sys.exit(1)
    except (RewardsError, OSError, ValueError) as error:
        print(f"\nArrêté ({_text(getattr(error, 'code', 'unusable'))}). {_text(error)}")
        sys.exit(1)


def _submit(args):
    from tools.submission import submit_post
    entry, campaign, done = submit_post(args.campaign, args.post, args.to, _say)
    state = {"pending": "en attente de validation", "approved": "approuvé", "rejected": "rejeté"}.get(done["status"], done["status"])
    print(f"\nSoumis à {_text(campaign.get('name'))} : {entry['url']}\nÉtat : {_text(state)}. Numéro : {_text(done['id'])}\nVérifie-le sur Content Rewards, page Submissions.")


def _try():
    from tools.content_rewards import trial
    campaigns, out = trial(_say)
    print(f"\nCampagnes visibles par Shorty : {len(campaigns)}")
    for item in campaigns:
        platforms = ", ".join(_text(platform.get("platform")) for platform in item.get("platforms") or []) or "plateformes non précisées"
        state = {"active": "ouverte", "paused": "en pause"}.get(item.get("status"), item.get("status"))
        print(f"- {_text(item.get('name'))} ({_text(state)} ; {platforms}) {_text(item.get('id'))}")
    print("\nRien n'a été soumis." + (" Shorty est déconnecté et n'a rien gardé." if out else ""))


def add_parser(subparsers):
    parser = subparsers.add_parser("rewards", help="Content Rewards : essaie l'accès au compte, ou soumet un post choisi.")
    actions = parser.add_subparsers(dest="action", required=True)
    text = "Ouvre la page de connexion, liste les campagnes rejointes, puis se déconnecte. Lecture seule, rien n'est gardé."
    actions.add_parser("try", help=text, description=text)
    text = "Soumet un seul post de Shorty à une campagne Content Rewards. À lancer par l'utilisateur, avant ou juste après la mise en ligne."
    submit = actions.add_parser("submit", help=text, description=text)
    submit.add_argument("campaign", help="Nom de la campagne dans Shorty")
    submit.add_argument("post", help="Numéro du post dans son plan, par exemple 10-instagram")
    submit.add_argument("--to", required=True, metavar="CMP", help="Numéro de la campagne Content Rewards, donné par rewards try")
    parser.set_defaults(func=cmd_rewards)
