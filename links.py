"""Look for dead source links. Writes a Markdown report to stdout.

Many company sites turn scripts away, so only a clear "not found" or a host
that no longer exists counts as dead. Anything else is listed for a person to
open by hand.

usage: python links.py [name ...]    (exit code 1 when a link is dead)
"""
import argparse
import socket
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from check import load_all

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; link-check)"}


def look(url):
    """Return (state, detail), where state is ok, dead or unsure."""
    try:
        request = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(request, timeout=20) as response:
            return "ok", str(response.status)
    except urllib.error.HTTPError as error:
        return ("dead" if error.code in (404, 410) else "unsure"), f"answered {error.code}"
    except urllib.error.URLError as error:
        gone = isinstance(error.reason, socket.gaierror)
        return ("dead" if gone else "unsure"), str(error.reason)
    except (OSError, ValueError) as error:
        return "unsure", str(error) or type(error).__name__


def main(argv=None):
    parser = argparse.ArgumentParser(prog="links.py", add_help=True)
    parser.add_argument("names", nargs="*", help="offer or list names to check")
    args = parser.parse_args(argv)

    offers, _, lists, _ = load_all()
    if args.names:
        items_by_name = {}
        for name, item in (*offers.items(), *lists.items()):
            items_by_name.setdefault(name, []).append(item)
        unknown = [name for name in args.names if name not in items_by_name]
        if unknown:
            print(
                f"unknown name(s): {', '.join(unknown)}",
                file=sys.stderr,
            )
            return 2
        selected = [
            (name, item)
            for name in args.names
            for item in items_by_name[name]
        ]
    else:
        selected = [*offers.items(), *lists.items()]

    by_url = {}
    for name, item in selected:
        by_url.setdefault(item["source"], []).append(name)
    with ThreadPoolExecutor(64) as pool:
        results = dict(zip(by_url, pool.map(look, by_url)))

    dead = [u for u in by_url if results[u][0] == "dead"]
    unsure = [u for u in by_url if results[u][0] == "unsure"]
    print(f"{len(by_url)} links: {len(dead)} dead, {len(unsure)} to open by hand.")
    for title, urls in (("Dead", dead), ("Open by hand", unsure)):
        if urls:
            print(f"\n## {title}\n")
            for url in urls:
                print(f"- {', '.join(by_url[url])}: {url} ({results[url][1]})")
    return 1 if dead else 0


if __name__ == "__main__":
    sys.exit(main())
