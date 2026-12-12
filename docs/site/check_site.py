"""Offline link audit of a built Pages directory.

Run python3 docs/site/check_site.py OUTPUT [--git] from a local checkout.
--git also checks the repository file links and needs the referenced revisions locally.
"""
import argparse
from html.parser import HTMLParser
from pathlib import Path
import subprocess
from urllib.parse import unquote, urljoin, urlsplit

from build_site import REPO, ROOT, SITE


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.path = path
        self.ids = set()
        self.refs = []
        self.errors = []
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if "id" in data:
            if data["id"] in self.ids:
                self.errors.append(f'duplicate ID {data["id"]}')
            self.ids.add(data["id"])
        if tag == "img" and "alt" not in data:
            self.errors.append(f'missing alt on {data.get("src")}')
        for key in ("href", "src", "poster", "data-three"):
            if data.get(key):
                self.refs.append(data[key])
        if "srcset" in data:
            self.refs.extend(s.split()[0] for s in data["srcset"].split(",") if s.strip())


def check(directory, check_git):
    pages = {p.relative_to(directory).as_posix(): Page(p) for p in directory.rglob("*.html")}
    if "index.html" not in pages:
        raise SystemExit(f"No index.html in {directory}")
    git_links = set()
    errors = []
    count = 0
    for name, page in pages.items():
        errors.extend(f"{name}: {e}" for e in page.errors)
        for ref in page.refs:
            url = urljoin(SITE + name, ref)
            if url.startswith(REPO + "/"):
                parts = urlsplit(url[len(REPO) + 1:]).path.split("/", 2)
                if len(parts) == 3 and parts[0] in ("blob", "tree"):
                    _, rev, path = parts
                    git_links.add(f"{'HEAD' if rev == 'main' else rev}:{unquote(path)}")
            if not url.startswith(SITE):
                continue
            count += 1
            target = urlsplit(url[len(SITE):])
            path = unquote(target.path)
            if not path or path.endswith("/"):
                path += "index.html"
            if not (directory / path).is_file():
                errors.append(f"{name}: missing {ref}")
            elif target.fragment and path in pages and unquote(target.fragment) not in pages[path].ids:
                errors.append(f"{name}: missing anchor {ref}")
    if check_git:
        result = subprocess.run(["git", "cat-file", "--batch-check"], cwd=ROOT, check=True,
                                input="".join(f"{s}\n" for s in sorted(git_links)), text=True, capture_output=True)
        errors.extend(line for line in result.stdout.splitlines() if line.endswith(" missing"))
    print(f"{len(pages)} pages, {count} local references" +
          (f", {len(git_links)} repository paths" if check_git else ""))
    if errors:
        raise SystemExit("\n".join(sorted(set(errors))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--git", action="store_true")
    args = parser.parse_args()
    check(args.directory, args.git)
