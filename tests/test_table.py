"""tools/table must count every round that is to count and no other, show the
worst of them beside its bar, and find a results/README.md that says anything else.

The rows are what prove/judge.py makes of the samples that its own tests have."""

import copy
import importlib.machinery
import importlib.util
import io
import json
import pathlib
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from decimal import ROUND_CEILING, ROUND_FLOOR
from unittest import mock

from tests.test_judge import AMD, BARS, CLOCKS, INTEL, SPEED, judge, run
from tests.test_judge_days import DAYS
from tests.test_judge_disks import DISKS
from tests.test_judge_find import RUNS as FIND
from tests.test_judge_real import RUNS as REAL
from tests.test_judge_itself import RUNS as ITSELF
from tests.test_judge_odd import ONE, TWO
from tests.test_judge_serving import RUNS as SERVING
from tests.test_judge_stock import runs as stock
from tests.test_judge_try import report

PROGRAM = pathlib.Path(__file__).resolve().parent.parent / "tools" / "table"
loader = importlib.machinery.SourceFileLoader("table", str(PROGRAM))
table = importlib.util.module_from_spec(importlib.util.spec_from_loader("table", loader))
loader.exec_module(table)

ALONE = [run(one["run"], one["saw"] | {"cpus": 1, "reads_crossing": 0}, one["told"]) for one in CLOCKS]
FOUR = [run(one["run"], one["saw"] | {"cpus": 4}, one["told"]) for one in CLOCKS]
SAMPLES = {
    ("clocks", 1): ALONE,
    ("clocks", 2): CLOCKS,
    ("speed", 1): SPEED,
    ("days", 1): DAYS,
    ("disks", 1): DISKS,
    ("serving", 1): SERVING,
    ("odd", 1): ONE,
    ("odd", 2): TWO,
    ("find", 1): FIND,
    ("real", 1): REAL,
    ("itself", 1): ITSELF,
    ("try", 1): list(report().values()),
    ("clocks-short", 1): ALONE,
    ("clocks-four", 4): FOUR,
    **{(group, 1): stock(group) for group in ("stock-data", "stock-web", "stock-apps")},
}
CPU = {AMD: "AMD EPYC 7763 64-Core Processor", INTEL: "INTEL(R) XEON(R) PLATINUM 8573C"}
PRESENT, NEXT, EARLIER = "a" * 64, "b" * 64, "c" * 64
NO_WORDS = "tools/table has no words for this group yet"
PAUSED = "days | The vmm forgets that a machine is a day ahead, and it is paused."
README = f"# later\n\n{table.BEGIN}\n{table.END}\n\nThe rest.\n"


def row(group, cpus, maker=AMD, round_=1, cores=4):
    """The row of a round in which all was right."""
    figures, wrong = judge.verdict(group, copy.deepcopy(SAMPLES[group, cpus]), cpus, maker, BARS, cores)
    assert not wrong, wrong
    link = f"https://run/{round_}"
    made = judge.row(group, round_, cpus, True, "", figures, CPU[maker], cores)
    return made | {"virtax": None, "vmm": PRESENT, "run": link}


def failed(one, why, **figures):
    """The same round, with these figures of some runs, and found wrong."""
    seen = {name: saw | figures.get(name, {}) for name, saw in one["figures"].items()}
    return one | {"pass": False, "why": why, "figures": seen}


def died(one):
    return one | {"cpu": None, "cores": None, "pass": False, "why": "no verdict: failure", "figures": {}}


class Table(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        self.lock("vmm.lock", PRESENT, "0.1.17")
        self.put("results/README.md", README)

    def put(self, name, text):
        path = self.root / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def lock(self, name, vmm, release):
        self.put(name, f"# A lock.\nvirtax={release}\narchive_sha256={EARLIER}\nvmm_sha256={vmm}\n")

    def results(self, *rows, file="7-1"):
        self.put(f"results/{file}.jsonl", "".join(json.dumps(one) + "\n" for one in rows))

    def text(self):
        return (self.root / "results/README.md").read_text(encoding="utf-8")

    def written(self, *rows):
        """What stands in results/README.md for these rows, with plain spaces."""
        if rows:
            self.results(*rows)
        table.main([], self.root)
        return self.text().replace("&nbsp;", " ")

    def line(self, start, *rows):
        """The cells of the one line of a table that begins so."""
        [line] = [line for line in self.written(*rows).splitlines() if line.startswith(f"| {start}")]
        return line.strip("| ").split(" | ")

    def refuses(self, *words, args=()):
        with self.assertRaises(SystemExit) as end, redirect_stdout(io.StringIO()) as out:
            table.main(list(args), self.root)
        for word in words:
            self.assertIn(word, str(end.exception.code))
        return out.getvalue()

    def test_every_group_and_fault_of_the_judge_has_its_line_words_and_figures(self):
        rows = [row(group, cpus, maker) for group, cpus in SAMPLES for maker in (AMD, INTEL)]
        said = self.written(*rows)
        for one in ("no words", "not seen", ": none", "not known", "not right"):
            self.assertNotIn(one, said)
        # The name of a figure that has no words.
        self.assertNotRegex(said, r"`\w+`: ")
        self.assertEqual(said.count("<br>AMD: 1 of 1<br>Intel: 1 of 1 |"), len(SAMPLES))
        faults = {("odd", "broken")}
        for group, sizes in judge.RUNS.items():
            signs = judge.bars_of(group, BARS).get("caught when at least", {})
            runs = [name for names in sizes.values() for name in names if name in signs or name.startswith("fault-")]
            faults |= {(table.judged_with(group, name, BARS), name) for name in runs}
        groups = {(group, cpus) for group, sizes in judge.RUNS.items() for cpus in sizes}
        self.assertEqual((set(table.GROUPS), set(table.FAULTS)), (groups, faults))
        self.assertEqual(len(re.findall(r"\*\*([2468]) of \1\*\* \|\n", said)), len(faults))

    def test_a_table_is_no_wider_than_github_shows(self):
        for line in self.written(row("clocks", 2)).splitlines():
            if line.startswith("|"):
                self.assertEqual(line.count("|"), 5, line)
        # What is to be read as one does not break in a narrow cell.
        self.assertIn("**1&nbsp;of&nbsp;1**<br>AMD:&nbsp;1&nbsp;of&nbsp;1<br>", self.text())
        self.assertIn("reads of the disk in which time was skipped: **0%** (max&nbsp;0%)", self.text())
        self.assertIn("half of the timers late by: **20.1&nbsp;ms** (min&nbsp;10&nbsp;ms)", self.text())

    def test_the_worst_round_is_shown_beside_the_bar(self):
        slow, fast = row("speed", 1), row("speed", 1, INTEL, 2)
        slow["figures"]["node"]["times"] = 412.97
        cells = self.line("**speed**", slow, fast)
        self.assertEqual(cells[1], "**2 of 2**<br>AMD: 1 of 1<br>Intel: 1 of 1")
        self.assertIn("as fast as real time: **412 times** (min 300 times)", cells[2])
        self.assertEqual(cells[3], "[1](https://run/1) [2](https://run/2)")

    def test_a_figure_is_rounded_to_its_bad_side(self):
        for key, value, side, right in (
            ("late_share", 0.010001, ROUND_CEILING, "1.01%"),
            ("late_share", 0.0004, ROUND_CEILING, "0.04%"),
            ("times", 299.99, ROUND_FLOOR, "299 times"),
            ("date_set_ms", 1e-06, ROUND_CEILING, "0.01 ms"),
            ("late_median_ns", 20051164, ROUND_FLOOR, "20 ms"),
            ("lost_s", -0.001, ROUND_CEILING, "0 s"),
            ("told_rows", 7140, ROUND_FLOOR, "7,140"),
            ("went_back", 100, ROUND_CEILING, "100"),
        ):
            self.assertEqual(table.amount(key, value, side), right)

    def test_what_is_just_right_does_not_look_wrong(self):
        for (group, _), (_, figures) in table.GROUPS.items():
            for _, key, *path in figures:
                bar = judge.bars_of(group, BARS)
                if not path:
                    continue
                for name in (*path, key):
                    bar = bar[name]
                for side in (ROUND_CEILING, ROUND_FLOOR):
                    self.assertEqual(table.amount(key, bar, side), table.amount(key, bar))

    def test_a_round_that_failed_counts_and_says_why(self):
        why = "right: lost_rows is 3, at most 0 is `right` | and more"
        said = self.written(row("disks", 1), failed(row("disks", 1, INTEL, 2), why, right={"lost_rows": 3}))
        self.assertIn("**1 of 2**<br>AMD: 1 of 1<br>Intel: 0 of 1", said)
        self.assertIn("rows lost: **3** (max 0)", said)
        self.assertIn("\n- **disks**, 1 processor, [round 2](https://run/2), Intel: right: lost\\_rows is 3, ", said)
        self.assertIn(" is \\`right\\` \\| and more\n", said)

    def test_no_reason_pushes_out_the_next(self):
        why = f"stock: it does not say 'x': {'a' * 400}; originals: silent is 3, at most 0 is right"
        self.assertIn(f"{why}\n", self.written(failed(row("odd", 1), why)))

    def test_a_round_whose_job_died_counts_also_when_it_does_not_know_its_vmm(self):
        lost = died(row("days", 1, round_=3)) | {"vmm": None}
        cells = self.line("**days**", row("days", 1), died(row("days", 1, round_=2)), lost)
        self.assertEqual(cells[1], "**1 of 3**<br>AMD: 1 of 1<br>Intel: none<br>processor not known: 0 of 2")
        self.assertIn("rounds that left no figures: 2", cells[2])
        self.assertEqual(self.line(PAUSED)[3], "**1 of 3**<br>2 without a result")

    def test_what_was_skipped_is_no_failure(self):
        skipped = died(row("days", 1, round_=2)) | {"pass": None, "why": "skipped: not a processor of GenuineIntel"}
        said = self.written(row("days", 1), skipped)
        self.assertIn("**1 of 1**<br>AMD: 1 of 1<br>Intel: none", said)
        self.assertIn("another maker than was asked for: 1.", said)
        self.assertNotIn("not right", said)
        # Its rows are there, and those of another group are not.
        self.assertEqual(self.line("**days**", skipped)[1], "**none that counts**")
        self.assertEqual(self.line("**speed**")[1], "**none in results/**")
        sign = "its date fell back by: not seen (min 86,000 s)"
        self.assertEqual(self.line(PAUSED)[2:], [sign, "**none that counts**"])

    def test_rounds_of_before_are_set_aside_and_counted(self):
        lacks_a_run = row("days", 1)
        del lacks_a_run["figures"]["right-woken"]
        said = self.written(
            row("days", 1) | {"bars": "0" * 64},
            failed(row("days", 1), "x") | {"vmm": EARLIER},
            row("days", 1) | {"vmm": None},
            lacks_a_run,
        )
        self.assertIn("another virtax: 4. Of these 1 were not right: 0 gave no verdict, and 1 failed.", said)
        self.assertIn("has the host's. | **none that counts** |  |  |", said)
        self.assertIn("**none that counts**", self.line(PAUSED)[3])

    def test_the_same_line_in_two_files_counts_once(self):
        self.results(row("days", 1), file="7-1")
        self.results(row("days", 1), died(row("days", 1)), file="7-2")
        self.assertIn("**1 of 2**", self.line("**days**")[1])

    def test_a_bar_that_was_only_measured_is_said_to_be(self):
        here, there = row("clocks", 2), row("clocks", 2, INTEL)
        there["why"] = "only measured here: late_share, sleepers_late_share"
        here["figures"]["right"]["late_share"], there["figures"]["right"]["late_share"] = 0.002, 0.03
        worst = self.line("**clocks**, 2", here, there)[2]
        late = "timers lost, or 1 ms late or more"
        self.assertIn(f"{late}: **0.2%** (max 1%); on Intel it has no bar, and was **3%**<br>", worst)
        self.assertIn("timers lost: **0** (max 0)<br>", worst)
        worst = self.line("**clocks**, 2", there)[2]
        self.assertIn(f"{late}: on Intel it has no bar, and was **3%**<br>", worst)

    def test_what_the_capture_itself_costs_is_shown_without_a_bar(self):
        slow, fast = row("serving", 1), row("serving", 1, INTEL, 2)
        slow["figures"]["captured"] |= {"clock_moved_ms": 55.497, "late_most_ms": 168.329}
        slow["figures"]["copies-4"]["clock_moved_ms"] = 4.927
        worst = self.line("**serving**", slow, fast)[2]
        self.assertIn("while copies are skipped, its clock moved by: **4.93 ms** (max 5 ms)<br>", worst)
        self.assertIn("while it was captured, its clock moved by: **55.5 ms** (no bar)<br>", worst)
        self.assertIn("while it was captured, the slowest answer took: **169 ms** (no bar)", worst)

    def test_the_odd_cases_are_counted_and_not_the_looks_at_the_originals(self):
        less = failed(row("odd", 1, round_=2), "stock proves nothing: x")
        del less["figures"]["stock"]
        self.assertTrue(self.line("**odd**, 1", row("odd", 1))[2].startswith("cases tried: **22**<br>"))
        self.assertTrue(self.line("**odd**, 1", row("odd", 1), less)[2].startswith("cases tried: **21**<br>"))
        lost = died(row("odd", 2, round_=2))
        self.assertEqual(
            self.line("**odd**, 2", row("odd", 2), lost)[2], "cases tried: **2**<br>rounds that left no figures: 1"
        )
        self.assertEqual(self.line("**odd**, 2", lost)[2], "rounds that left no figures: 1")

    def test_runs_that_were_not_made_for_lack_of_cores_are_named(self):
        few = row("serving", 1, cores=2) | {"why": "not run on 2 cores: copies-2, copies-4"}
        worst = self.line("**serving**", few, row("serving", 1, round_=2))[2]
        for one in ("2 copies at once", "4 copies at once"):
            self.assertIn(f"{one}: not run in 1 of 2 rounds, for too few cores", worst)

    def test_a_fault_counts_as_caught_only_where_the_judge_says_nothing_of_it(self):
        def cell(why, **figures):
            wrong = failed(row("clocks", 1, round_=2), why, **figures)
            return self.line("clocks | Each hop goes", row("clocks", 1), wrong)

        why = "right: x; fault-overshoot: NOT CAUGHT: late_share is 0.1, caught at 0.9"
        missed = cell(why, **{"fault-overshoot": {"late_share": 0.1}})
        self.assertEqual(missed[3], "**1 of 2**")
        self.assertIn("timers lost, or 1 ms late or more: **10%** (min 90%)", missed[2])
        self.assertEqual(cell("fault-overshoot proves nothing: nothing was skipped")[3], "**1 of 2**")
        self.assertEqual(cell("right: early is 1, at most 0 is right")[3], "**2 of 2**")
        # The judge need not have said it: the figure beside it does.
        self.assertEqual(cell("", **{"fault-overshoot": {"late_median_ns": 9999999}})[3], "**1 of 2**")
        lacks_it = row("clocks", 1)
        del lacks_it["figures"]["fault-overshoot"]["late_share"]
        self.assertEqual(self.line("clocks | Each hop goes", lacks_it)[3], "**0 of 1**")

    def test_a_group_that_the_program_does_not_know_is_shown_as_that(self):
        typo = died(row("days", 1)) | {"group": "dys", "cpus": None, "bars": None}
        found = row("days", 1) | {"group": "unheard", "bars": "0" * 64}
        rounds = "**0 of 1**<br>AMD: none<br>Intel: none<br>processor not known: 0 of 1"
        self.assertEqual(self.line("**dys**", typo, found)[1], rounds)
        self.assertEqual(self.line(f"**unheard**, 1 processor<br>{NO_WORDS}.")[1], "**none that counts**")

    def test_nor_is_one_that_only_the_judge_knows_left_out(self):
        bars = BARS | {"unheard": {"caught when at least": {"fault-deaf": {"heard_s": 5}}}}
        found = row("speed", 1) | {"group": "unheard", "figures": {"right": {}, "fault-deaf": {"heard_s": 7.123}}}
        with mock.patch.dict(table.judge.RUNS, {"unheard": {1: ["right", "fault-deaf"]}}):
            with mock.patch.object(table.judge, "bars_kept", lambda group: found["bars"]):
                said = table.written([found], {PRESENT: "0.1.17"}, bars).replace("&nbsp;", " ")
        self.assertIn(f"| **unheard**, 1 processor<br>{NO_WORDS}. | **1 of 1**<br>", said)
        self.assertIn("| unheard | `fault-deaf`: tools/table has no words for this fault yet. |", said)
        self.assertIn("| `heard_s`: **7.12 s** (min 5 s) | **1 of 1** |", said)

    def test_with_two_releases_of_virtax_each_has_its_count(self):
        self.lock("vmm/0.1.18.lock", NEXT, "0.1.18")
        newer = row("days", 1, round_=2) | {"vmm": NEXT}
        lost = died(newer) | {"virtax": "0.1.18", "vmm": None}
        rounds = self.line("**days**", row("days", 1), newer, lost)[1]
        self.assertTrue(rounds.startswith("**2 of 3**<br>"), rounds)
        self.assertTrue(rounds.endswith("<br>virtax 0.1.18: 1 of 2<br>virtax 0.1.17: 1 of 1"), rounds)

    def test_a_vmm_counts_only_on_the_virtax_that_it_is_for(self):
        there = row("days", 1) | {"virtax": "0.1.18"}
        aside = "another virtax: 3. Of these 2 were not right: 1 gave no verdict, and 1 failed."
        for _ in range(2):
            # Nor does what failed on a virtax that no lock is for.
            lost = died(there) | {"virtax": "0.1.19", "vmm": None}
            self.assertIn(aside, self.written(there, failed(there, "x"), lost))
            self.assertEqual(self.line("**days**")[1], "**none that counts**")
            self.lock("vmm/0.1.18.lock", NEXT, "0.1.18")
        self.assertIn("**1 of 1**", self.line("**days**", there | {"vmm": NEXT})[1])
        self.assertIn("**1 of 1**", self.line("**days**", there | {"virtax": "0.1.17"})[1])

    def test_a_round_on_a_server_of_one_s_own_leads_to_its_file(self):
        self.assertEqual(self.line("**days**", row("days", 1) | {"run": None})[3], "[1](results/7-1.jsonl)")

    def test_check_passes_what_was_written_and_nothing_else(self):
        rows = [row("speed", 1), died(row("speed", 1, round_=2))]
        self.written(*rows)
        right = self.text()
        self.assertTrue(right.startswith("# later\n") and right.endswith("\nThe rest.\n"))
        table.main(["--check"], self.root)
        self.assertEqual(self.text(), right)

        # A figure is made better, a failure is taken away, and the vmm is another.
        better = right.replace("**1&nbsp;of&nbsp;2**", "**2&nbsp;of&nbsp;2**")
        self.assertNotEqual(better, right)
        self.put("results/README.md", better)
        self.assertIn("**1&nbsp;of&nbsp;2**", self.refuses("tools/table writes it anew", args=["--check"]))
        self.assertEqual(self.text(), better)
        self.put("results/README.md", right)
        self.results(rows[0])
        self.refuses("tools/table writes it anew", args=["--check"])
        self.results(*rows)
        self.lock("vmm.lock", NEXT, "0.1.17")
        self.refuses("tools/table writes it anew", args=["--check"])

    def test_it_says_what_it_lacks(self):
        self.refuses("there are no rows in results/", args=["--check"])
        self.put("results/7-1.jsonl", '{"group": "da')
        self.refuses("results/7-1.jsonl cannot be read")
        fast = row("speed", 1)
        for none in (float("nan"), float("inf")):
            fast["figures"]["node"]["times"] = none
            self.results(row("speed", 1), fast)
            self.refuses("results/7-1.jsonl cannot be read", "is no figure")
        self.results(row("days", 1))
        self.refuses("tools/table --check", args=["--chek"])
        (self.root / "vmm.lock").unlink()
        self.refuses("no lock says")
        for text in ("# later\n", f"{table.END}\n{table.BEGIN}\n"):
            self.put("results/README.md", text)
            self.refuses("results/README.md lacks the marks", table.BEGIN, table.END)
        (self.root / "results/README.md").unlink()
        self.refuses("there is no results/README.md")


if __name__ == "__main__":
    unittest.main()
