"""prove/judge.py must pass what ./try shows when all is right, and fail it
for every single thing that can be wrong.

What `later` says of a fork is made up here after its own document, with the
figures that the first trial had: 24.8 days in steps in 24 s and two hours from
timer to timer in 12 s. Node 10.8.0's timer went off last at 2147483 s then."""

import copy
import importlib.util
import json
import pathlib
import unittest

PROVE = pathlib.Path(__file__).resolve().parent.parent / "prove"
found = importlib.util.spec_from_file_location("judge", PROVE / "judge.py")
judge = importlib.util.module_from_spec(found)
found.loader.exec_module(judge)
BARS = json.loads((PROVE / "bars.json").read_text(encoding="utf-8"))
AMD = "AuthenticAMD"

OWN = "2b7f36000ff80a8c"
SILENT = "its timer went off last at 2147483 s, 2493 s ago"


def fork(to, uptime, verdict="passed", why=""):
    return {"to": to, "verdict": verdict, "why": why, "uptime_s": uptime, "reached_in_s": 38.2, "date_inside": "2027-01-17T07:16:22Z"}


def report():
    seen = {
        "node-10.8.0": {"process": "4711", "started": "91240", "program": OWN},
        "node-10.9.0": {"process": "4802", "started": "91877", "program": OWN},
    }
    runs = {
        "node-10.8.0": {"exit": 1, "forks": [fork("1h", 3652.1), fork("24d21h12m", 2149976.4, "failed", SILENT)]},
        "node-10.9.0": {"exit": 0, "forks": [fork("1h", 3649.8), fork("24d21h12m", 2149971.9)]},
        "originals": {"own": OWN, "before": seen, "after": copy.deepcopy(seen), "answers": 380, "unanswered": 0},
    }
    return {name: {"run": name, "saw": saw, "told": None} for name, saw in runs.items()}


def wrong(runs):
    return judge.verdict("try", list(runs.values()), 1, AMD, BARS)[1]


class Try(unittest.TestCase):
    def setUp(self):
        self.runs = report()

    def saw(self, name):
        return self.runs[name]["saw"]

    def fails(self, *whys):
        said = wrong(self.runs)
        self.assertEqual(len(said), len(whys), said)
        for one, why in zip(said, whys):
            self.assertIn(why, one)

    def test_what_is_right_passes(self):
        figures, why = judge.verdict("try", list(self.runs.values()), 1, AMD, BARS)
        self.assertEqual(why, [])
        self.assertEqual(figures["node-10.8.0"]["timer_stopped_s"], 2147483)

    def test_a_report_that_lacks_a_run_fails(self):
        for name in list(self.runs):
            with self.subTest(name):
                self.runs = report()
                del self.runs[name]
                self.fails(f"{name} proves nothing: it is not in the report")
                self.runs = report()
                self.runs[name]["saw"] = None
                self.fails(f"{name} proves nothing: there is no report of it")

    def test_a_fork_that_is_not_there_proves_nothing(self):
        for name in ("node-10.8.0", "node-10.9.0"):
            for at in (0, 1):
                self.runs = report()
                del self.saw(name)["forks"][at]
                self.fails(f"{name} proves nothing: later said nothing of the fork at +")

    def test_a_fork_that_is_unproven_proves_nothing(self):
        self.saw("node-10.9.0")["forks"][0] |= {"verdict": "unproven", "why": "the vmm said nothing"}
        self.fails("node-10.9.0 proves nothing: the fork at +1h is unproven: the vmm said nothing")

    def test_a_fork_that_passed_without_having_been_there_proves_nothing(self):
        self.saw("node-10.9.0")["forks"][1]["uptime_s"] = 7300.0
        self.fails("node-10.9.0 proves nothing: the fork at +24d21h12m was up for no more than 7300.0 s")

    def test_the_timer_that_must_stop_did_not(self):
        self.saw("node-10.8.0")["forks"][1] |= {"verdict": "passed", "why": ""}
        self.saw("node-10.8.0")["exit"] = 0
        self.fails("the fork at +24d21h12m passed, and it should have failed: all was well", "later ended with 0, and 1 is right")

    def test_the_timer_stopped_an_hour_ahead_already(self):
        self.saw("node-10.8.0")["forks"][0] |= {"verdict": "failed", "why": "its timer went off last at 60 s, 3592 s ago"}
        self.fails("the fork at +1h failed, and it should have passed: its timer went off last at 60 s")

    def test_the_timer_that_was_mended_stopped(self):
        self.saw("node-10.9.0")["forks"][1] |= {"verdict": "failed", "why": SILENT}
        self.saw("node-10.9.0")["exit"] = 1
        self.fails("the fork at +24d21h12m failed, and it should have passed", "later ended with 1, and 0 is right")

    def test_a_failure_of_another_kind_is_not_the_timer_s(self):
        self.saw("node-10.8.0")["forks"][1]["why"] = "the service ended on the way, and virtax does not say with what code"
        self.fails("node-10.8.0 proves nothing: the fork at +24d21h12m failed, and not by its timer: the service ended")

    def test_a_timer_that_stopped_at_another_time_is_not_that_fault(self):
        for last in (2142720, 2149000):
            self.saw("node-10.8.0")["forks"][1]["why"] = f"its timer went off last at {last} s, 2493 s ago"
            self.fails("timer_stopped_off_by_s is")

    def test_later_ended_as_it_should_not(self):
        self.saw("node-10.9.0")["exit"] = 3
        self.fails("later ended with 3, and 0 is right")

    def test_an_original_that_did_not_run_on(self):
        for changed in ({"process": "5000"}, {"started": "99000"}, {"started": "", "program": ""}, {"program": "2c31ebe7"}):
            for name in ("node-10.8.0", "node-10.9.0"):
                with self.subTest(name, **changed):
                    self.runs = report()
                    self.saw("originals")["after"][name] |= changed
                    self.fails(f"originals: {name} did not run on as it was: at first")

    def test_an_original_that_was_never_seen_on_virtax_s_own_vmm(self):
        for changed in ({"started": "", "program": ""}, {"program": "2c31ebe7"}):
            self.runs = report()
            for when in ("before", "after"):
                self.saw("originals")[when]["node-10.9.0"] |= changed
            self.fails("originals proves nothing: node-10.9.0 was not seen to run by virtax's own vmm at first")

    def test_an_original_that_was_silent_once(self):
        self.saw("originals")["unanswered"] = 1
        self.fails("originals: unanswered is 1, at most 0 is right")

    def test_originals_that_were_hardly_asked(self):
        self.saw("originals")["answers"] = 99
        self.fails("originals: answers is 99, under 100")


# What the clocks of the short group measured on an EPYC 9V74.
SHORT = {
    "right": {"hops": 56670, "times": 501.9, "missed": 0, "early": 0, "late_share": 0.0},
    "fault-overshoot": {"late_share": 0.978},
    "fault-kvm-clock": {"log_apart_share": 0.9948},
    "fault-timers": {"late_share": 0.965},
    "fault-disk": {"disk_skipped_share": 0.68},
}


class Summary(unittest.TestCase):
    def setUp(self):
        figures = judge.verdict("try", list(report().values()), 1, AMD, BARS)[0]
        self.rows = [
            {"group": "clocks-short", "pass": True, "why": "", "figures": SHORT},
            {"group": "try", "pass": True, "why": "", "figures": figures},
        ]

    def test_it_says_what_was_shown(self):
        said, well = judge.summary(self.rows)
        self.assertTrue(well)
        said = "\n".join(said)
        for one in ("after 2147483 s, which is 2^31 ms", "Asked 380 times", "502 times as fast", "98% of the timers", "68% of its answers"):
            self.assertIn(one, said)

    def test_a_group_that_failed_says_only_why(self):
        self.rows[0] |= {"pass": False, "why": "right: missed is 1, at most 0 is right"}
        said, well = judge.summary(self.rows)
        self.assertFalse(well)
        self.assertEqual(said[-1], "NOT RIGHT, clocks-short: right: missed is 1, at most 0 is right")

    def test_a_group_without_a_row_is_not_right(self):
        for group in ("try", "clocks-short"):
            said, well = judge.summary([one for one in self.rows if one["group"] != group])
            self.assertFalse(well)
            self.assertIn(f"NOT RIGHT, {group}: it has no verdict", said)

    def test_the_short_group_is_judged_by_the_bars_of_the_whole(self):
        self.assertLess(set(judge.RUNS["clocks-short"][1]), set(judge.RUNS["clocks"][1]))
        whys = judge.verdict("clocks-short", [], 1, AMD, BARS)[1]
        self.assertEqual(len(whys), 5)


if __name__ == "__main__":
    unittest.main()
