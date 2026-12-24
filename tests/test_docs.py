"""The pages of the repository: that each link to a file or to a heading leads
somewhere, and that the pictures are what tools/draw draws."""

import pathlib
import re
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGES = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md")), ROOT / "patches/README.md", ROOT / "results/README.md",
         ROOT / "results/trials.md"]


def without_code(text):
    return re.sub(r"^```.*?^```", "", text, flags=re.S | re.M)


def anchors(page):
    """The names that GitHub gives a page's headings."""
    found = set()
    for line in without_code(page.read_text(encoding="utf-8")).splitlines():
        if heading := re.match(r"#+ +(.*)", line):
            words = re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", heading[1]).lower()
            found.add(re.sub(r"[^\w\- ]", "", words).replace(" ", "-"))
    return found


def links(page):
    text = without_code(page.read_text(encoding="utf-8"))
    yield from re.findall(r"\]\(([^)\s]+)\)", text)
    yield from re.findall(r'(?:src|srcset|href)="([^"]+)"', text)


def broken(page):
    for link in links(page):
        if re.match(r"[a-z]+:", link):
            continue
        path, _, anchor = link.partition("#")
        there = (page.parent / path).resolve() if path else page
        if not there.exists():
            yield f"{page.name}: there is no {link}"
        elif anchor and there.suffix == ".md" and anchor not in anchors(there):
            yield f"{page.name}: no heading for {link}"


class Docs(unittest.TestCase):
    def test_links(self):
        self.assertEqual([one for page in PAGES for one in broken(page)], [])

    def test_a_broken_link_is_noticed(self):
        page = ROOT / "tests" / "broken.md"
        self.addCleanup(page.unlink)
        page.write_text("# A page\n[1](nowhere) [2](#a-page) [3](#no-heading) [4](../README.md#what-is-later)\n", encoding="utf-8")
        self.assertEqual(list(broken(page)), ["broken.md: there is no nowhere", "broken.md: no heading for #no-heading"])

    def test_pictures(self):
        run = subprocess.run([sys.executable, ROOT / "tools/draw", "--check"], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)


if __name__ == "__main__":
    unittest.main()
