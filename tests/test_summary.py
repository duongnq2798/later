"""tools/summary must say what tools/table says of the same rows, name each planted
fault that was not noticed, and find a results/summary.json that says anything else."""

import importlib.machinery
import importlib.util
import json
import pathlib
import re
import unittest

from tests import test_table
from tests.test_table import INTEL, NEXT, died, failed, row

ROOT = pathlib.Path(__file__).resolve().parent.parent
loader = importlib.machinery.SourceFileLoader("summary", str(ROOT / "tools" / "summary"))
summary = importlib.util.module_from_spec(importlib.util.spec_from_loader("summary", loader))
loader.exec_module(summary)


class Summary(unittest.TestCase):
    # The folder that the tests of tools/table work in.
    setUp, put, lock, results = (getattr(test_table.Table, name) for name in ("setUp", "put", "lock", "results"))

    def said(self, *rows):
        self.results(*rows)
        summary.main([], self.root)
        return json.loads((self.root / "results/summary.json").read_text(encoding="utf-8"))

    def test_a_round_is_counted_with_its_release_run_and_faults(self):
        self.lock("vmm/0.1.18.lock", NEXT, "0.1.18")
        said = self.said(row("clocks", 1), row("days", 1, INTEL), row("try", 1, round_=2) | {"virtax": "0.1.18", "vmm": NEXT})
        self.assertEqual(said["rounds"], 3)
        self.assertEqual([(one["virtax"], one["rounds"], one["try_right"], one["try"]) for one in said["releases"]],
                         [("0.1.17", 2, 0, 0), ("0.1.18", 1, 1, 1)])
        self.assertEqual({one["url"]: (one["rounds"], one["right"]) for one in said["runs"]}, {"https://run/1": (2, 2), "https://run/2": (1, 1)})
        self.assertEqual({one["group"] for one in said["faults"]}, {"clocks", "days"})
        self.assertEqual(said["planted"], sum(len(one["noticed"]) for one in said["faults"]))
        self.assertEqual(said["noticed"], said["planted"])

    def test_a_fault_that_was_not_noticed_is_said_to_be_so(self):
        one = row("days", 1)
        name = next(name for name in one["figures"] if name.startswith("fault-"))
        for sign in one["figures"][name]:
            one["figures"][name][sign] = 0
        said = self.said(one)
        self.assertEqual((said["planted"] - said["noticed"], sum(len(fault["missed"]) for fault in said["faults"])), (1, 1))

    def test_a_round_that_left_no_figures_and_one_of_another_vmm_are_not_in_it(self):
        said = self.said(row("clocks", 1), died(row("clocks", 2)), row("days", 1) | {"vmm": "d" * 64})
        self.assertEqual((said["rounds"], len(said["runs"])), (1, 1))

    def test_a_service_that_did_not_get_there_has_no_time(self):
        one = row("stock-web", 1)
        one["figures"]["nginx"]["uptime_days"] = 49.9
        names = [service["name"] for service in self.said(one)["services"]]
        self.assertNotIn("nginx 1", names)
        self.assertIn("Caddy 2", names)

    def test_a_service_that_was_ill_there_has_no_time(self):
        names = [one["name"] for one in self.said(failed(row("stock-web", 1), "nginx: its check ends with 1 at last: "))["services"]]
        self.assertNotIn("nginx 1", names)
        self.assertIn("Caddy 2", names)

    def test_a_round_that_failed_is_not_called_right(self):
        said = self.said(row("try", 1), failed(row("try", 1, round_=2), "originals: silent"))
        self.assertEqual([(one["try_right"], one["try"]) for one in said["releases"]], [(1, 2)])
        self.assertEqual({one["url"]: (one["right"], one["rounds"]) for one in said["runs"]}, {"https://run/1": (1, 1), "https://run/2": (0, 1)})

    def test_a_release_without_rounds_is_not_in_it(self):
        self.lock("vmm/0.1.18.lock", NEXT, "0.1.18")
        self.assertEqual([one["virtax"] for one in self.said(row("clocks", 1))["releases"]], ["0.1.17"])

    def test_a_search_has_its_median_and_its_widest_stretch(self):
        rows = [row("real", 1, round_=round_) for round_ in (1, 2, 3)]
        for one, took, wide in zip(rows, (100, 220, 130), (1.5, 2.831, 2)):
            one["figures"]["haproxy"] |= {"took_s": took, "wide_s": wide}
        [one] = [one for one in self.said(*rows)["ends"] if one["name"] == "HAProxy 3.5.1"]
        self.assertEqual((one["begins_s"], one["median_s"], one["took_s"], one["wide_s"]), (2147484.6, 130, [100, 130, 220], 2.84))

    def test_a_search_that_named_other_seconds_is_not_passed_over(self):
        one = row("real", 1)
        one["figures"]["haproxy"]["outside_s"] = 4
        self.results(one)
        with self.assertRaisesRegex(SystemExit, "HAProxy 3.5.1"):
            summary.main([], self.root)

    def test_another_file_is_noticed(self):
        self.said(row("clocks", 1))
        summary.main(["--check"], self.root)
        self.results(row("clocks", 1), row("days", 1))
        with self.assertRaisesRegex(SystemExit, "writes it anew"):
            summary.main(["--check"], self.root)

    def test_what_is_here_says_what_the_table_says(self):
        summary.main(["--check"])
        said = json.loads((ROOT / "results/summary.json").read_text(encoding="utf-8"))
        table = (ROOT / "results/README.md").read_text(encoding="utf-8").replace("&nbsp;", " ").split("Faults were planted to see")[1]
        found = [(int(a), int(b) - int(c or 0)) for a, b, c in re.findall(r"\| \*\*(\d+) of (\d+)\*\*(?:<br>(\d+) without a result)? \|", table)]
        self.assertEqual([(len(one["noticed"]), len(one["noticed"]) + len(one["missed"])) for one in said["faults"]], found)
        self.assertEqual(len(said["services"]), len(summary.SERVICES))
        stock = {name for group, sizes in summary.judge.RUNS.items() if group.startswith("stock-") for name in sizes[1]}
        self.assertEqual(set(summary.SERVICES), stock - {"mysql", "fault-old-node", "originals"})
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"In {said['rounds']} rounds", readme)
        self.assertIn(f"{said['noticed']:,} of {said['planted']:,}", readme)


if __name__ == "__main__":
    unittest.main()
