"""Build the site into dist/ from the files in offers/, reports/ and country-lists/.

usage: python build.py
"""
import csv
import datetime as dt
import io
import json
import shutil
import sys
from collections import Counter
from html import escape
from pathlib import Path
from string import Template

from check import ROOT, load_all, load_countries

REPO = "https://github.com/brishabkc24/devperks-map"
SITE = "https://brishabkc24.github.io/devperks-map/"
STALE_DAYS = 90
STATES = ("open", "closed", "not-real")
CATEGORY_LABELS = {
    "ai": "AI apps and coding", "ai-api": "AI models and APIs", "cloud": "Cloud", "hosting": "Hosting",
    "database": "Databases", "backend": "Backend services", "apis": "Maps and data APIs",
    "email": "Email and messaging", "security": "Security and sign-in",
    "monitoring": "Monitoring and analytics", "testing": "Testing and code quality",
    "devops": "Code hosting and CI", "tools": "Developer tools", "teamwork": "Teamwork",
    "design": "Design", "learning": "Learning", "domains": "Domains",
}
KIND_LABELS = {"free-plan": "Free plan", "credit": "Credit", "trial": "Long trial", "program": "Program"}
STATUS_LABELS = {"open": "Open", "closed": "Closed", "not-real": "Not real"}
CARD_LABELS = {"yes": "Needed", "no": "Not needed", "unknown": "Not stated"}
WHO_LABELS = {
    "everyone": "Everyone", "students": "Students", "teachers": "Teachers", "researchers": "Researchers",
    "maintainers": "Maintainers", "startups": "Startups", "nonprofits": "Nonprofits",
}
TRAINS_LABELS = {"yes": "Yes, on this plan", "no": "No", "unknown": "Not stated"}


def state_of(offer, today):
    """An open offer closes by itself once its last day has passed."""
    if offer["status"] == "open" and offer.get("ends", "9999-12-31") < today.isoformat():
        return "closed"
    return offer["status"]


def offers_csv(offers, today):
    """One row per offer, with the same effective state as the JSON export."""
    columns = ("slug", "name", "provider", "category", "kind", "state", "what",
               "duration", "who", "card", "source", "last_checked")
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for slug, offer in offers.items():
        writer.writerow({**offer, "slug": slug, "state": state_of(offer, today),
                         "who": " ".join(offer["who"])})
    return output.getvalue()


def tally(reports):
    """{"NP": [yes, no]} for one offer."""
    counts = {}
    for report in reports:
        counts.setdefault(report["country"], [0, 0])[report["works"] == "no"] += 1
    return counts


def scope_of(offer, lists):
    """Return (codes, shared list). codes is "all", None when unknown, or a list."""
    official = offer["official_countries"]
    if isinstance(official, list):
        return official, None
    if official in lists:
        return lists[official]["countries"], lists[official]
    return ("all" if official == "all" else None), None


def scope_text(offer, lists, countries):
    codes, _ = scope_of(offer, lists)
    if codes == "all":
        return "Worldwide"
    if codes:
        return f"{countries[codes[0]]} only" if len(codes) == 1 else f"{len(codes)} countries"
    excluded = offer.get("excluded_countries", [])
    return f"Not in {len(excluded)} countries" if len(excluded) > 1 else (
        f"Not in {countries[excluded[0]]}" if excluded else "Not stated")


def options(labels):
    return "".join(f'<option value="{k}">{escape(v)}</option>' for k, v in labels.items())


def tag(state):
    return "" if state == "open" else f'<span class="tag tag-{state}">{STATUS_LABELS[state]}</span>'


def report_buttons(state):
    if state != "open":
        return ""
    return ('<button type="button" class="btn" data-report="yes">Works for me</button>'
            '<button type="button" class="btn" data-report="no">Didn’t work</button>')


def who_text(offer):
    return ", ".join(WHO_LABELS[w] for w in offer["who"])


def row(slug, offer, reports, lists, countries, today):
    e = {k: escape(v) for k, v in offer.items() if isinstance(v, str)}
    state = state_of(offer, today)
    codes, _ = scope_of(offer, lists)
    # app.js also searches the text in the first cell, so only the rest goes here.
    search = " ".join([offer["provider"], who_text(offer), CATEGORY_LABELS[offer["category"]], KIND_LABELS[offer["kind"]]])
    ends = f'<span class="ends">Claim by <time>{e["ends"]}</time></span>' if "ends" in offer and state == "open" else ""
    only = "*" if codes == "all" else " ".join(codes or [])
    return f"""
<tr id="{slug}" data-state="{state}" data-category="{offer["category"]}" data-kind="{offer["kind"]}"
    data-who="{" ".join(offer["who"])}" data-card="{offer["card"]}" data-checked="{offer["last_checked"]}"
    data-ends="{offer.get("ends", "")}" data-only="{only}" data-not="{" ".join(offer.get("excluded_countries", []))}"
    data-tally="{escape(json.dumps(tally(reports), separators=(",", ":")))}" data-search="{escape(search)}">
  <th scope="row">
    <a class="name" href="offer/{slug}.html">{e["name"]}</a> {tag(state)}
    <span class="what">{e["what"]}</span>
    <span class="catch">{e["conditions"]}</span>
  </th>
  <td data-label="How long">{e["duration"]}{ends}</td>
  <td data-label="For">{who_text(offer)}</td>
  <td data-label="Card">{CARD_LABELS[offer["card"]]}</td>
  <td data-label="Where" class="country">{escape(scope_text(offer, lists, countries))}</td>
  <td data-label="Last checked"><time>{e["last_checked"]}</time></td>
  <td class="actions"><a class="btn" href="{e["source"]}" rel="nofollow noopener" target="_blank">Official page</a>{report_buttons(state)}</td>
</tr>"""


def country_details(offer, lists, countries):
    codes, shared = scope_of(offer, lists)
    excluded = offer.get("excluded_countries", [])
    parts = []
    if codes == "all":
        parts.append("Worldwide, according to the official page.")
    elif codes:
        names = ", ".join(sorted(escape(countries[c]) for c in codes))
        if len(codes) <= 8:
            parts.append(f"Only {names}.")
        else:
            parts.append(f"<details><summary>{len(codes)} countries and territories</summary><p>{names}</p></details>")
        if shared:
            parts.append(f'<span class="quiet">From <a href="{escape(shared["source"])}" rel="nofollow noopener">'
                         f'{escape(shared["name"])}</a>, read <time>{shared["last_checked"]}</time>.</span>')
    if excluded:
        parts.append("Not in " + ", ".join(escape(countries[c]) for c in excluded) + ".")
    return " ".join(parts) or "No official country list found."


def report_items(reports, countries):
    if not reports:
        return "<p>Nobody has reported this one yet. If you tried it, your country’s first report helps the next person.</p>"
    rows = []
    for r in sorted(reports, key=lambda r: r["date"], reverse=True):
        answer = "Works" if r["works"] == "yes" else "Did not work"
        user = escape(r["user"])
        rows.append(
            f'<li><span class="answer-{r["works"]}">{answer}</span> in {escape(countries[r["country"]])}: '
            f'{escape(r["note"])} <span class="quiet"><a href="https://github.com/{user}">{user}</a>, '
            f'<time>{r["date"]}</time></span></li>'
        )
    return f'<ul class="reports">{"".join(rows)}</ul>'


def offer_page(slug, offers, reports, lists, countries, today):
    offer = offers[slug]
    e = {k: escape(v) for k, v in offer.items() if isinstance(v, str)}
    state = state_of(offer, today)
    facts = [("How long", e["duration"]), ("Who can get it", who_text(offer)), ("Conditions", e["conditions"])]
    facts += [(label, e[key]) for key, label in (
        ("limits", "Limits"), ("how", "How to claim it"), ("after", "When it ends or runs out")) if key in e]
    facts.append(("Card", CARD_LABELS[offer["card"]]))
    if "trains_on_data" in offer:
        facts.append(("Your data used for training", TRAINS_LABELS[offer["trains_on_data"]]))
    if "ends" in offer:
        facts.append(("Last day to claim", f'<time>{e["ends"]}</time>'))
    facts.append(("Official countries", country_details(offer, lists, countries)))
    facts.append(("Last checked", f'<time>{e["last_checked"]}</time>'))
    rows = "".join(f"<div><dt>{label}</dt><dd>{value}</dd></div>" for label, value in facts)
    told = "" if state != "open" and not reports else (
        f"<section><h2>Country reports</h2>{report_items(reports, countries)}</section>")
    siblings = [s for s in sorted(offers) if s != slug and offers[s]["provider"] == offer["provider"]]
    more = "" if not siblings else (
        f'<section><h2>More from {e["provider"]}</h2><ul class="plain">' + "".join(
            f'<li><a href="{s}.html">{escape(offers[s]["name"])}</a> {tag(state_of(offers[s], today))}</li>'
            for s in siblings) + "</ul></section>")
    return f"""
<article class="offer" data-slug="{slug}">
  <p class="back"><a href="../?type={offer["category"]}">{CATEGORY_LABELS[offer["category"]]}</a></p>
  <h1><span class="name">{e["name"]}</span> {tag(state)}</h1>
  <p class="lead">{e["what"]}</p>
  <p class="actions"><a class="btn btn-primary" href="{e["source"]}" rel="nofollow noopener">Official page</a>{report_buttons(state)}</p>
  <dl>{rows}</dl>
  {told}
  {more}
  <p class="quiet">Something out of date? <a href="{REPO}/edit/main/offers/{slug}.yml">Correct or recheck this offer</a>.</p>
</article>"""


def read_site(name):
    return Template((ROOT / "site" / name).read_text("utf-8"))


def page(main, title, description, path, countries, today):
    return read_site("page.html").substitute(
        main=main, title=escape(title), description=escape(description), url=SITE + path, site=SITE,
        root="../" if "/" in path else "", repo=REPO, stale_days=STALE_DAYS, built=today.isoformat(),
        countries=options(countries),
    )


def render_index(offers, reports, lists, countries, today):
    states = Counter(state_of(o, today) for o in offers.values())
    categories = list(CATEGORY_LABELS)
    order = sorted(offers, key=lambda s: (STATES.index(state_of(offers[s], today)),
                                          categories.index(offers[s]["category"]), offers[s]["name"].lower()))
    rows = "".join(row(s, offers[s], reports.get(s, []), lists, countries, today) for s in order)
    used = {o["category"] for o in offers.values()}
    main = read_site("index.html").substitute(
        rows=rows, countries=options(countries), kinds=options(KIND_LABELS), audiences=options(WHO_LABELS),
        categories=options({k: v for k, v in CATEGORY_LABELS.items() if k in used}),
        open_count=f"{states['open']:,}", gone_count=states["closed"] + states["not-real"],
    )
    return page(main, "devperks-map: free developer and AI offers by country",
                "Free plans, credits, student and open-source offers for developers, with the countries where "
                "they work and a last-checked date on every one.", "", countries, today)


def main():
    offers, reports, lists, problems = load_all()
    if problems:
        print("\n".join(problems))
        print("\nNot built: fix these first")
        return 1
    today = dt.datetime.now(dt.timezone.utc).date()
    countries = load_countries()
    dist = ROOT / "dist"
    shutil.rmtree(dist / "offer", ignore_errors=True)
    (dist / "offer").mkdir(parents=True)

    def write(path, text):
        (dist / path).write_text(text, "utf-8", newline="\n")

    write("index.html", render_index(offers, reports, lists, countries, today))
    for slug, offer in offers.items():
        path = f"offer/{slug}.html"
        body = offer_page(slug, offers, reports.get(slug, []), lists, countries, today)
        write(path, page(body, f'{offer["name"]}: card, limits and countries', offer["what"], path, countries, today))
    write("404.html", page(f'<article class="offer"><h1>Page not found</h1><p><a href="{SITE}">See all offers</a></p></article>',
                           "Page not found", "This page does not exist.", "", countries, today)
          .replace("<head>", f'<head>\n<base href="{SITE}">'))
    write("offers.csv", "\ufeff" + offers_csv(offers, today))
    write("offers.json", json.dumps({
        "built": today.isoformat(), "offers": {s: {**o, "state": state_of(o, today)} for s, o in offers.items()},
        "reports": reports, "country_lists": lists}, ensure_ascii=False))
    urls = "".join(f"<url><loc>{SITE}{p}</loc></url>" for p in ["", *(f"offer/{s}.html" for s in offers)])
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n'
          f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n')
    for asset in (ROOT / "site").iterdir():
        if asset.suffix != ".html":
            shutil.copyfile(asset, dist / asset.name)
    print(f"Built dist/ with {len(offers)} offers")
    return 0


if __name__ == "__main__":
    sys.exit(main())
