"""Check every offer and country report.

usage: python check.py
       python check.py --author NAME --changed FILE [FILE ...]

The second form is what CI runs on a pull request: it also makes sure that a
report was filed under the name of the person who opened the pull request.
"""
import argparse
import datetime as dt
import difflib
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
CATEGORIES = (
    "ai", "ai-api", "cloud", "hosting", "database", "backend", "apis", "email", "security",
    "monitoring", "testing", "devops", "tools", "teamwork", "design", "learning", "domains",
)
KINDS = ("free-plan", "credit", "trial", "program")
STATUSES = ("open", "closed", "not-real")
AUDIENCES = ("everyone", "students", "teachers", "researchers", "maintainers", "startups", "nonprofits")
CARD = ("yes", "no", "unknown")
MIN_NOTE = 20

REQUIRED = (
    "name", "provider", "category", "kind", "status", "what", "duration", "who",
    "conditions", "card", "official_countries", "source", "last_checked",
)
OPTIONAL = ("excluded_countries", "ends", "limits", "how", "after", "trains_on_data")
TEXT_LIMITS = {
    "name": 60, "provider": 40, "what": 140, "duration": 60, "conditions": 240,
    "limits": 320, "how": 240, "after": 240,
}

SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
USERNAME = r"[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}"
REPORT_NAME = re.compile(rf"([A-Z]{{2}})-({USERNAME})")


class Loader(yaml.BaseLoader):
    """Reads every value as text, so NO stays Norway and yes stays "yes"."""


def _mapping(loader, node, deep=False):
    seen = set()
    for key, _ in node.value:
        if key.value in seen:
            raise yaml.YAMLError(f"'{key.value}' is there twice")
        seen.add(key.value)
    return yaml.BaseLoader.construct_mapping(loader, node, deep=deep)


Loader.add_constructor("tag:yaml.org,2002:map", _mapping)


def load_countries(root=ROOT):
    return json.loads((root / "data" / "countries.json").read_text("utf-8"))


def read(path):
    """Return (data, problem)."""
    try:
        data = yaml.load(path.read_text("utf-8"), Loader)
    except UnicodeDecodeError:
        return None, "save the file as UTF-8"
    except yaml.YAMLError as error:
        return None, "not valid YAML: " + " ".join(str(error).split())
    if not isinstance(data, dict):
        return None, "expected lines like 'name: ...'"
    return data, None


def check_date(value, label, today, future_ok=False):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return [f"{label}: write the date as YYYY-MM-DD"]
    try:
        day = dt.date.fromisoformat(value)
    except ValueError:
        return [f"{label}: {value} is not a real date"]
    # One day of slack, because it is already tomorrow somewhere.
    if not future_ok and day > today + dt.timedelta(days=1):
        return [f"{label}: {value} is in the future"]
    return []


def check_country_list(value, label, countries):
    if not isinstance(value, list) or not value:
        return [f"{label}: use a list of two-letter codes, such as [NP, IN]"]
    bad = [str(c) for c in value if not isinstance(c, str) or c not in countries]
    return [f"{label}: unknown country code {c}" for c in bad]


def check_source(data):
    source = data.get("source", "https://a.b")
    if isinstance(source, str) and re.fullmatch(r"https://[^\s/]+\.[^\s/]+(/\S*)?", source):
        return []
    return ["source: use the full https:// address of the official page"]


def check_shared_list(data, countries, today):
    """A country list that several offers point to by its file name."""
    fields = ("name", "source", "last_checked", "countries")
    problems = [f"{k}: missing" for k in fields if k not in data]
    problems += [f"{k}: not a known field" for k in data if k not in fields]
    problems += check_source(data)
    if "last_checked" in data:
        problems += check_date(data["last_checked"], "last_checked", today)
    if "countries" in data:
        problems += check_country_list(data["countries"], "countries", countries)
    return problems


def spelling_hint(value, allowed):
    if not isinstance(value, str):
        return ""
    matches = difflib.get_close_matches(value, allowed, n=1, cutoff=0.75)
    return f" Did you mean {matches[0]}?" if matches else ""


def check_offer(data, countries, lists, today):
    problems = [f"{k}: missing" for k in REQUIRED if k not in data]
    problems += [f"{k}: not a known field" for k in data if k not in REQUIRED + OPTIONAL]

    for key, limit in TEXT_LIMITS.items():
        if key not in data:
            continue
        value = data[key]
        if not isinstance(value, str) or not value.strip():
            problems.append(f"{key}: write some text")
        elif len(value) > limit:
            problems.append(f"{key}: {len(value)} characters, the limit is {limit}")

    for key, allowed in (
        ("category", CATEGORIES), ("kind", KINDS), ("status", STATUSES),
        ("card", CARD), ("trains_on_data", CARD),
    ):
        if key in data and data[key] not in allowed:
            problems.append(f"{key}: use one of {', '.join(allowed)}" + spelling_hint(data[key], allowed))

    if "who" in data:
        who = data["who"]
        if not isinstance(who, list) or not who or any(w not in AUDIENCES for w in who):
            wrong = next((w for w in who if w not in AUDIENCES), None) if isinstance(who, list) else None
            problems.append(f"who: use a list from {', '.join(AUDIENCES)}, such as [students]"
                            + spelling_hint(wrong, AUDIENCES))

    official = data.get("official_countries", "unknown")
    if isinstance(official, list):
        problems += check_country_list(official, "official_countries", countries)
    elif official not in ("all", "unknown") and official not in lists:
        problems.append("official_countries: use all, unknown, a list such as [NP, IN], or a name from country-lists/")
    if "excluded_countries" in data:
        problems += check_country_list(data["excluded_countries"], "excluded_countries", countries)

    problems += check_source(data)
    if "last_checked" in data:
        problems += check_date(data["last_checked"], "last_checked", today)
    if "ends" in data:
        problems += check_date(data["ends"], "ends", today, future_ok=True)
    return problems


def check_report(data, today):
    problems = [f"{k}: missing" for k in ("works", "date", "note") if k not in data]
    problems += [f"{k}: not a known field" for k in data if k not in ("works", "date", "note")]
    if "works" in data and data["works"] not in ("yes", "no"):
        problems.append("works: use yes or no")
    if "date" in data:
        problems += check_date(data["date"], "date", today)
    if "note" in data:
        note = data["note"]
        if not isinstance(note, str) or len(note.strip()) < MIN_NOTE:
            problems.append(f"note: say what happened when you signed up, in at least {MIN_NOTE} characters")
        elif len(note) > 240:
            problems.append(f"note: {len(note)} characters, the limit is 240")
    return problems


def load_all(root=ROOT, today=None):
    """Return (offers, reports, lists, problems). Reports are grouped by offer id."""
    today = today or dt.datetime.now(dt.timezone.utc).date()
    countries = load_countries(root)
    offers, reports, lists, problems = {}, {}, {}, []

    def add(path, found):
        name = path.relative_to(root).as_posix()
        problems.extend(f"{name}: {p}" for p in found)

    for path in sorted((root / "country-lists").glob("*")):
        if path.suffix != ".yml" or not SLUG.fullmatch(path.stem):
            add(path, ["name the file like gemini-api.yml: small letters, digits and hyphens"])
            continue
        data, problem = read(path)
        found = [problem] if problem else check_shared_list(data, countries, today)
        add(path, found)
        # Kept even when faulty, so that offers using it are not blamed too.
        lists[path.stem] = data

    for path in sorted((root / "offers").iterdir()):
        if path.suffix != ".yml" or not SLUG.fullmatch(path.stem) or not path.is_file():
            add(path, ["name the file like heroku-students.yml: small letters, digits and hyphens"])
            continue
        data, problem = read(path)
        found = [problem] if problem else check_offer(data, countries, lists, today)
        add(path, found)
        if not found:
            offers[path.stem] = data

    for path in sorted((root / "reports").rglob("*")):
        if path.is_dir() or path.name == ".gitkeep":
            continue
        parts = path.relative_to(root / "reports").parts
        name = REPORT_NAME.fullmatch(path.stem)
        if len(parts) != 2 or path.suffix != ".yml" or not name:
            add(path, ["name the file like reports/heroku-students/NP-username.yml"])
            continue
        code, user = name.groups()
        found = []
        if not (root / "offers" / f"{parts[0]}.yml").is_file():
            found.append(f"there is no offer called {parts[0]}")
        if code not in countries:
            found.append(f"unknown country code {code}")
        data, problem = read(path)
        found += [problem] if problem else check_report(data, today)
        earlier = reports.setdefault(parts[0], [])
        if any(r["user"].lower() == user.lower() and r["country"] == code for r in earlier):
            found.append(f"{user} already has a report for {code}")
        add(path, found)
        if not found:
            earlier.append({"country": code, "user": user, **data})
    return offers, reports, lists, problems


def check_author(author, changed):
    """Reports must carry the name of the person who opened the pull request."""
    problems = []
    for name in changed:
        parts = Path(name).parts
        if len(parts) != 3 or parts[0] != "reports":
            continue
        match = REPORT_NAME.fullmatch(Path(name).stem)
        if match and match.group(2).lower() != author.lower():
            problems.append(f"{name}: this report is under {match.group(2)}, but {author} opened the pull request")
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--author")
    parser.add_argument("--changed", nargs="*", default=[])
    args = parser.parse_args()

    offers, reports, _, problems = load_all()
    if args.author:
        problems += check_author(args.author, args.changed)
    for problem in problems:
        print(problem)
    if problems:
        print(f"\n{len(problems)} to fix")
        return 1
    print(f"{len(offers)} offers and {sum(map(len, reports.values()))} reports are fine")
    return 0


if __name__ == "__main__":
    sys.exit(main())
