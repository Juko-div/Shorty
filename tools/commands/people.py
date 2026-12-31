"""Les personnes d'une vidéo : une planche numérotée, puis qui montrer d'abord."""
import json
import sys


def cmd_people(args):
    from tools.decide import people

    names = dict(item.split("=", 1) for item in args.name) if all("=" in item for item in args.name) else None
    if names is None:
        sys.exit("--name attend un numéro et un nom, comme 12=Mads")
    first = None if args.first is None else [label for label in args.first.split(",") if label.strip()]
    if args.scan or people.load(args.video) is None:
        people.scan(args.video)
    known = people.tell(args.video, names, first)
    print(json.dumps({"board": known["board"], "first": known["first"], "people": [
        {"number": one["number"], "views": one["views"], **({"name": one["name"]} if one["name"] else {})} for one in known["people"]]}, ensure_ascii=False))


def add_parser(subparsers):
    text = "Repère les personnes d'une vidéo et choisit celles à montrer d'abord. Toutes les commandes de montage en tiennent compte."
    parser = subparsers.add_parser("people", help=text, description=text)
    parser.add_argument("video", help="Vidéo source")
    parser.add_argument("--name", action="append", default=[], metavar="NUMERO=NOM", help="Nomme une personne de la planche. Répétable : une personne peut avoir plusieurs numéros, de face et de profil")
    parser.add_argument("--first", metavar="NOMS", help="Noms ou numéros à montrer d'abord, séparés par des virgules. '' pour ne privilégier personne")
    parser.add_argument("--scan", action="store_true", help="Relit la vidéo. Les numéros et les noms repartent de zéro")
    parser.set_defaults(func=cmd_people)
