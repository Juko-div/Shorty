"""Publier une campagne à partir du plan de shorty-publisher : contrôler, programmer après accord, relever les liens."""
import json
import sys

from tools.publication import PlanError, check_plan


def cmd_publish(args):
    """Une seule réponse JSON. Le code de sortie vaut 1 quand il reste un refus ou une erreur."""
    if args.action == "check":
        report = check_plan(args.plan)
        good = report["ready"]
    else:
        from tools.publication_send import collect_links, send_plan
        try:
            report = send_plan(args.plan, args.approved) if args.action == "send" else collect_links(args.campaign)
            good = report["done"] if args.action == "send" else not report["errors"]
        except (PlanError, OSError, ValueError) as error:
            report, good = {"errors": [{"code": "unusable", "message": str(error)}]}, False
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not good:
        sys.exit(1)


def add_parser(subparsers):
    parser = subparsers.add_parser("publish", help="Publie une campagne : contrôle le plan, programme les posts après accord, relève les liens.")
    actions = parser.add_subparsers(dest="action", required=True)

    def action(name, text):
        return actions.add_parser(name, help=text, description=text)

    check = action("check", "Refuse un plan incomplet, contraire aux règles de la campagne ou déjà publié. N'appelle pas Schedchie.")
    check.add_argument("plan", help="Fichier plan.json écrit par shorty-publisher")
    send = action("send", "Programme dans Schedchie les posts d'un plan accepté par l'utilisateur. À relancer telle quelle après une coupure.")
    send.add_argument("plan", help="Fichier plan.json contrôlé")
    send.add_argument("--approved", required=True, metavar="EMPREINTE", help="« fingerprint » donné par publish check pour le calendrier que l'utilisateur a accepté")
    links = action("links", "Relève l'état et le lien de chaque post envoyé, et écrit publications/LINKS.md.")
    links.add_argument("campaign", help="Nom de la campagne")
    parser.set_defaults(func=cmd_publish)
