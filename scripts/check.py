"""Garde-fous de la réarchitecture. Voir « Travailler sur le moteur » dans AGENTS.md.

    python scripts/check.py quick   règles, feuille de route et tests rapides (avant chaque commit)
    python scripts/check.py full    les mêmes règles et tous les tests (fin de chantier)
    python scripts/check.py debt    enregistrer une dette réduite ou des tests ajoutés, jamais l'inverse
        --agreed FICHE              retirer des tests, quand cette fiche validée par l'utilisateur le prévoit
"""
import argparse
import ast
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
DEBT = "scripts/architecture_debt.json"
AGREED = "tests_removed_with_agreement"  # Tests removed, by the sheet that the user validated for it.
# Slowest first. A new test module runs in the quick set until it is listed here.
RENDER_TESTS = (
    "test_media_pipeline", "test_render_references", "test_recut_render", "test_clip_versions", "test_sfx_color_render",
    "test_source_caption_render",
)
# Independent tests, too long for one process.
SPLIT_TESTS = ("test_media_pipeline", "test_render_references", "test_render_commands")
WORKERS = 2  # The reference PC has 8 GB of RAM. Two renders at most.
VIDEO_CODEC_OPTION = re.compile(r"(?:^|\s)-(?:(?:c|codec):v(?::\d+)?|vcodec)(?:\s|$)")
VALIDATED = re.compile(r"^Validée par l'utilisateur le : \d{1,2}(?:er)? \w+ \d{4}", re.M)
FICHE_SECTIONS = ("But", "Périmètre", "On ne touche pas", "Preuve attendue", "Résultats")


def _python_files(root, folder):
    return sorted(p for p in (root / folder).rglob("*.py") if "__pycache__" not in p.parts)


def measure(root):
    """Collect the debts that the plan removes. None of them may grow."""
    encoders, parsers, functions, upward = [], [], {}, []
    tests = sum(isinstance(node, ast.FunctionDef) and node.name.startswith("test")
                for path in _python_files(root, "tests")
                for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))))
    for path in _python_files(root, "tools"):
        name = path.relative_to(root).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        package = path.relative_to(root).with_suffix("").parts[:-1]
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and VIDEO_CODEC_OPTION.search(node.value):
                encoders.append(name)
            elif isinstance(node, ast.Call) and getattr(node.func, "attr", "") in ("parse_args", "parse_known_args"):
                parsers.append(name)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                length = node.end_lineno - node.lineno + 1
                if length > 250:
                    key = f"{name}:{node.name}"
                    while key in functions:
                        key += "+"  # Same name in another class of the file.
                    functions[key] = length
            elif isinstance(node, (ast.Import, ast.ImportFrom)) and "engine" in package:
                if isinstance(node, ast.Import):
                    modules = [alias.name for alias in node.names]
                elif node.level:
                    base = ".".join(package[:len(package) - node.level + 1])
                    modules = [f"{base}.{node.module}" if node.module else f"{base}.{alias.name}"
                               for alias in node.names]
                else:
                    modules = [f"{node.module}.{alias.name}" for alias in node.names]
                upward += [f"{name} importe {module}" for module in modules
                           if module.split(".")[0] in ("tools", "config", "shorty", "scripts")
                           and not module.startswith("tools.engine")]
    return {"encoders": sorted(set(encoders)), "argument_parsers": sorted(set(parsers)),
            "long_functions": functions, "tests": tests}, upward


def growth(before, after):
    """List what got worse between two debt records."""
    worse = [f"Nouveau module qui encode une vidéo : {n}" for n in after["encoders"] if n not in before["encoders"]]
    worse += [f"Nouveau module qui lit des arguments : {n}" for n in after["argument_parsers"]
              if n not in before["argument_parsers"]]
    for name, length in after["long_functions"].items():
        limit = before["long_functions"].get(name)
        if limit is None:
            worse.append(f"Fonction de plus de 250 lignes : {name} ({length})")
        elif length > limit:
            worse.append(f"Fonction longue qui grossit : {name} ({limit} -> {length})")
    agreed = sum(after.get(AGREED, {}).values()) - sum(before.get(AGREED, {}).values())
    if after["tests"] < before.get("tests", 0) - max(0, agreed):
        worse.append(f"Tests retirés : {before['tests']} -> {after['tests']}")
    return worse


def agreement(root, name):
    """How many tests a sheet allows to remove: the number it announces, once the user validated it."""
    if not re.fullmatch(r"docs/chantiers/[\w-]+\.md", name) or not (root / name).is_file():
        return 0
    text = (root / name).read_text(encoding="utf-8")
    limit = re.search(r"^Retrait maximum convenu : (\d+) tests", text, re.M)
    return int(limit[1]) if limit and VALIDATED.search(text) else 0


def check_architecture(root, committed=None):
    """Compare the code to its record, and the record to the last commit."""
    current, upward = measure(root)
    record = json.loads((root / DEBT).read_text(encoding="utf-8"))
    errors = [f"Le moteur ne doit dépendre que de lui-même : {item}" for item in upward]
    if committed is not None:
        errors += [f"Limite relevée sans accord. {item}" for item in growth(committed, record)]
    for name, count in record.pop(AGREED, {}).items():
        if count > agreement(root, name):
            errors.append(f"Tests retirés sans fiche validée qui le prévoit : {name}")
    worse = growth(record, current)
    if not worse and current != record:
        errors.append("Dette réduite ou tests ajoutés : lancer « check.py debt » puis indexer " + DEBT)
    return errors + worse


def _broken_links(path, root):
    text = re.sub(r"(```|~~~).*?\1", "", path.read_text(encoding="utf-8"), flags=re.S)
    for target in re.findall(r"\]\(([^)\s]+)\)", text):
        if re.match(r"[a-z]+:|#", target):
            continue
        if not (path.parent / unquote(target.split("#")[0])).exists():
            yield f"Lien cassé dans {path.relative_to(root).as_posix()} : {target}"


def check_roadmap(root):
    """One page, one active chantier, and a complete sheet for it."""
    roadmap = root / "docs" / "ROADMAP.md"
    lines = roadmap.read_text(encoding="utf-8").splitlines()
    errors = []
    if len(lines) > 60:
        errors.append(f"La feuille de route doit tenir sur une page : {len(lines)} lignes pour 60")
    rows = [[cell.strip() for cell in line.strip().strip("|").split("|")]
            for line in lines if re.match(r"\|\s*\d+\s*\|", line)]
    open_rows = [row for row in rows if row[-1] in ("À valider", "En cours")]
    if len(open_rows) != 1 and not (rows and all(row[-1] == "Terminé" for row in rows)):
        errors.append(f"Un seul chantier doit être « À valider » ou « En cours » : {len(open_rows)} trouvé(s)")
    for row in rows:
        if row[-1] not in ("À faire", "À valider", "En cours", "Terminé"):
            errors.append(f"Statut inconnu pour le chantier {row[0]} : {row[-1]}")
        if row[-1] == "À faire":
            continue
        link = re.search(r"\]\((chantiers/[^)]+)\)", row[1])
        sheet = roadmap.parent / link.group(1) if link else None
        if sheet is None or not sheet.is_file():
            errors.append(f"Fiche absente pour le chantier {row[0]}")
            continue
        text = sheet.read_text(encoding="utf-8")
        sections = {title.strip(): body for title, body in re.findall(r"^## (.+?)\n(.*?)(?=^## |\Z)", text, re.M | re.S)}
        errors += [f"{sheet.name} : section « {title} » absente" for title in FICHE_SECTIONS if title not in sections]
        if row[-1] != "À valider" and not VALIDATED.search(text):
            errors.append(f"{sheet.name} : date de validation par l'utilisateur absente")
        if row[-1] == "Terminé":
            proofs = sections.get("Preuve attendue", "")
            if "- [ ]" in text or not re.search(r"^\s*- \[x\]", proofs, re.M):
                errors.append(f"{sheet.name} : chantier terminé avec des preuves non cochées")
            if len(sections.get("Résultats", "").strip()) < 40:
                errors.append(f"{sheet.name} : résultats absents")
    documents = [root / "AGENTS.md", root / "README.md", *(root / "docs").glob("*.md"),
                 *(root / "docs" / "chantiers").glob("*.md")]
    for document in documents:
        errors += _broken_links(document, root)
    return errors


def shards(name):
    """Return the unittest targets of a module, in two halves when it is slow."""
    if name not in SPLIT_TESTS:
        return [(name, [f"tests.{name}"])]
    tree = ast.parse((ROOT / "tests" / f"{name}.py").read_text(encoding="utf-8-sig"))
    tests = [f"tests.{name}.{group.name}.{test.name}" for group in tree.body if isinstance(group, ast.ClassDef)
             for test in group.body if isinstance(test, ast.FunctionDef) and test.name.startswith("test")]
    return [(f"{name} ({half + 1}/2)", tests[half::2]) for half in range(2)]


def run_shard(shard):
    name, targets = shard
    environment = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    environment.update(SHORTY_LOCAL_STT="1", HF_HUB_OFFLINE="1", PYTHONUTF8="1")
    started = time.perf_counter()
    try:
        done = subprocess.run([sys.executable, "-B", "-m", "unittest", *targets], cwd=ROOT,
                              env=environment, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=900)
        code, output = done.returncode, done.stderr
    except subprocess.TimeoutExpired:
        code, output = 1, "Délai de 900 s dépassé"
    ran = re.search(r"^Ran (\d+) test", output, re.M)
    skipped = re.search(r"skipped=(\d+)", output)
    return dict(name=name, seconds=time.perf_counter() - started, output=output,
                ran=int(ran.group(1)) if ran else 0, skipped=int(skipped.group(1)) if skipped else 0,
                ok=code == 0 and bool(ran) and int(ran.group(1)) > (int(skipped.group(1)) if skipped else 0))


def run_tests(mode):
    modules = [path.stem for path in sorted((ROOT / "tests").glob("test_*.py"))]
    unknown = [name for name in RENDER_TESTS if name not in modules]
    if unknown:
        return [f"Tests de rendu introuvables : {', '.join(unknown)}"]
    quick = [name for name in modules if name not in RENDER_TESTS]
    started = time.perf_counter()
    with ThreadPoolExecutor(WORKERS) as pool:
        selected = quick if mode == "quick" else [*RENDER_TESTS, *quick]
        results = list(pool.map(run_shard, [shard for name in selected for shard in shards(name)]))
    for result in sorted(results, key=lambda r: -r["seconds"])[:None if mode == "full" else 3]:
        print(f"  {result['seconds']:6.1f} s  {result['ran']:3d} tests  {result['name']}")
    print(f"Tests : {sum(r['ran'] for r in results)} exécutés, {sum(r['skipped'] for r in results)} ignoré(s), "
          f"{time.perf_counter() - started:.0f} s")
    if mode == "quick" and RENDER_TESTS:
        print(f"Non lancés ici : {len(RENDER_TESTS)} modules de rendu (mode full)")
    return [f"Échec de {r['name']}\n{r['output'][-3000:]}" for r in results if not r["ok"]]


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=("quick", "full", "debt"))
    parser.add_argument("--commit", action="store_true", help="Refuser les fichiers oubliés à l'indexation")
    parser.add_argument("--agreed", metavar="FICHE", help="Avec debt : fiche validée qui prévoit de retirer des tests")
    options = parser.parse_args()
    mode = options.mode
    committed = _git("show", f"HEAD:{DEBT}")
    committed = json.loads(committed) if committed else None
    if mode == "debt":
        current, record = measure(ROOT)[0], json.loads((ROOT / DEBT).read_text(encoding="utf-8"))
        agreed = dict(record.get(AGREED, {}))
        if options.agreed and current["tests"] < record["tests"]:
            agreed[options.agreed] = agreed.get(options.agreed, 0) + record["tests"] - current["tests"]
            if agreed[options.agreed] > agreement(ROOT, options.agreed):
                print(f"Rien d'enregistré : {options.agreed} ne prévoit pas de retirer {agreed[options.agreed]} tests", file=sys.stderr)
                return True
        if agreed:
            current[AGREED] = agreed
        worse = growth(record, current)
        if worse:
            print("\n".join(["Rien d'enregistré, la dette augmente.", *worse]), file=sys.stderr)
            return True
        (ROOT / DEBT).write_text(json.dumps(current, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"Enregistré dans {DEBT}")
        return False
    # The checks read the working folder, which can differ from what is being committed.
    pending = [line[3:] for line in _git("status", "--porcelain").splitlines() if line[1] != " "]
    print(f"Contrôle {mode} sur {_git('rev-parse', '--short', 'HEAD').strip()}")
    if pending and (options.commit or mode == "full"):
        print("REFUS  Le contrôle lit le dossier de travail. Indexer ou mettre de côté : " + ", ".join(pending),
              file=sys.stderr)
        return True
    if pending:
        print(f"Attention, {len(pending)} fichier(s) non indexé(s) pris en compte : {', '.join(pending[:5])}")
    errors = check_architecture(ROOT, committed) + check_roadmap(ROOT)
    errors = errors or run_tests(mode)
    for error in errors:
        print(f"REFUS  {error}", file=sys.stderr)
    print("Contrôle refusé" if errors else "Contrôle réussi")
    return bool(errors)


if __name__ == "__main__":
    sys.exit(main())
