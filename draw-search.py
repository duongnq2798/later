"""Draws the recorded search of results/examples.txt (branch main) into index.html, between its two marks.

  python draw-search.py path/to/results/examples.txt
"""
import html
import pathlib
import re
import sys

UNITS = dict(d=86400, h=3600, m=60, s=1)
HERE = pathlib.Path(__file__).parent


def seconds(text):
    return round(sum(float(n) * UNITS[u] for n, u in re.findall(r"([\d.]+)([dhms])", text)), 1)


def long(s):
    """How long a stretch is, in words short enough for the row's name."""
    if s >= 86400:
        return f"{s / 86400:.0f} day" + ("" if round(s / 86400) == 1 else "s")
    if s >= 3600:
        return f"{s // 3600:.0f} h {s % 3600 // 60:.0f} min"
    return f"{s / 60:.0f} min" if s >= 60 else f"{s:.0f} s"


said = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8").split("== it ended")
checks = [(at, seconds(at), int(took), how == "passed") for at, took, how in
          re.findall(r"^\+(\S+): reached in (\d+) s; .*?; (passed|FAILED)", said[0], re.M)]
took = int(re.search(r"after (\d+) s", said[1])[1])
begins, ends = re.search(r"begins to fail between \+(\S+) and \+(\S+), in 3 of 3", said[0]).groups()

# Each row shows the stretch that was still in question, and the checks that were made in it.
ROWS = [("0s", "26d", 26), ("24d", "25d", 4), ("24d19h30m", "24d21h2.1s", 4), ("24d20h26m16.4s", "24d20h37m31.6s", 6),
        ("24d20h31m21s", "24d20h31m33s", 8)]
assert sum(row[2] for row in ROWS) == len(checks), len(checks)
LIMIT = 2 ** 31 / 1000

out, done = [], 0
for number, (lo, hi, count) in enumerate(ROWS):
    low, high = seconds(lo), seconds(hi)
    share = lambda s: round((s - low) / (high - low) * 100, 2)
    last = number == len(ROWS) - 1
    near = (seconds(begins), seconds(ends)) if last else (seconds(ROWS[number + 1][0]), seconds(ROWS[number + 1][1]))
    a, b = share(near[0]), share(near[1])
    marks = []
    for at, s, needed, passed in checks[done:done + count]:
        assert low <= s <= high, (at, lo, hi)
        marks.append(f'<i class="{"ok" if passed else "no"}" style="left:{share(s)}%" data-at="+{at}" data-took="{needed}"></i>')
    done += count
    line = f'<b class="limit" style="left:{share(LIMIT)}%"><span>2<sup>31</sup>&nbsp;ms</span></b>' if last else ""
    out.append(f'''      <div class="step{' last' if last else ''}"><p>{long(high - low)}</p>
        <div class="track"><u style="left:{a}%;width:{round(b - a, 2)}%">{"<span>begins here</span>" if last else ""}</u>{line}{"".join(marks)}</div>
        <p class="ends"><span>{"now" if low == 0 else "+" + html.escape(lo)}</span><span>+{html.escape(hi)}</span></p></div>''')
    out.append(f'''      <svg class="zoom" viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true"><path d="M{a} 0H{b}L100 10H0Z"/></svg>''')

page = HERE / "index.html"
text = page.read_text(encoding="utf-8")
first, second = "<!-- draw-search.py writes from here -->\n", "      <!-- to here -->"
head, rest = text.split(first)
page.write_text(head + first + "\n".join(out) + "\n" + second + rest.split(second)[1], encoding="utf-8", newline="\n")
print(f"{len(checks)} checks in {took // 60} min {took % 60} s, {sum(one[3] for one in checks)} passed; "
      f"named {seconds(ends) - seconds(begins):.1f} s, +{begins} to +{ends}")
