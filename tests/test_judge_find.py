"""prove/judge.py on the group find: it must pass what is right, and fail each
thing that `later find` can say wrong of a fault whose time is known. The samples
are made up from what `later` says."""

import copy
import importlib.util
import json
import pathlib
import unittest

PROVE = pathlib.Path(__file__).resolve().parent.parent / "prove"
SPEC = importlib.util.spec_from_file_location("judge", PROVE / "judge.py")
judge = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(judge)
BARS = json.loads((PROVE / "bars.json").read_text(encoding="utf-8"))


def end(uptime, date="2027-01-02T03:04:05Z"):
    return {"ahead": "", "uptime_s": uptime, "date_inside": date}


def found(first, last, passed, failed, code=1, ruled_out=True):
    """What later said of a fault that came between the first and the last."""
    told = {
        "verdict": "failed", "why": "it ended with code 1", "failed_of_3": 3,
        "passed_at": passed, "failed_at": failed,
        "point": {"id": "pnt_1", "name": "later-ab-at-1h"} | end(passed["uptime_s"] - 14),
        "late_timers_ruled_out": ruled_out,
    }
    return {"code": code, "took_s": 200, "truth": [first, last], "told": told}


def nothing(code, why, truth=None):
    told = {"verdict": "", "why": why, "failed_of_3": None, "passed_at": None, "failed_at": None, "point": None}
    return {"code": code, "took_s": 90, "truth": truth, "told": told}


DATE = 1798859046  # 2027-01-02T03:04:06Z
LATE = (
    "; timers on the way fired up to 400 s late, so what the service does by a timer of its own may still come before"
    " --until"
)
USERS = {"mch_1": "by-uptime", "dsk_1": "by-uptime", "net_1": "originals"}
POINTS = {f"pnt_{number}": f"later-{number}" for number in range(5)}
SAW = {
    "node-10.8.0": found(2147487.6, 2147490.6, end(2147487.2), end(2147488.9), ruled_out=False),
    "node-10.9.0": nothing(0, f"checked every 1d, all passed{LATE}"),
    "by-uptime": found(5000, 5000, end(4999.4), end(5000.6)),
    "by-date": found(DATE, DATE, end(700.1, "2027-01-02T03:04:05Z"), end(701.2, "2027-01-02T03:04:06Z")),
    "vault-token": found(DATE, DATE + 1, end(2764790.2), end(2764790.9, "2027-01-02T03:04:07Z"), ruled_out=False),
    "by-its-end": found(7000.25, 7000.75, end(6999.9), end(7001.3)),
    "heals": nothing(0, f"checked every 6h, all passed{LATE}", [26000, 27800]),
    "nervous": nothing(3, "only after timers that fired late, or only for a moment, as far as was seen: it failed at"
                          " +6m41.4s (uptime 462 s), and when its way is gone exactly it passes up to +6h (uptime 21661"
                          " s)"),
    "typed": {"at_first": 0, "failed_after_s": 13},
    "left": {
        "before": USERS, "found": USERS | POINTS | {"dsk_7": ""}, "frozen": ["dsk_7"], "after": USERS,
        "removed": [0] * 8, "taken": {"before": 1.5, "most": 6.25, "after": 3},
    },
    "originals": {"before": {"mch_1": [10.0, 100.0]}, "after": {"mch_1": [910.2, 1000.0]}},
}
RUNS = [{"run": name, "saw": saw, "told": None} for name, saw in SAW.items()]


class Find(unittest.TestCase):
    def judged(self, name=None, change=None):
        runs = copy.deepcopy(RUNS)
        for run in runs:
            if run["run"] == name:
                run["saw"] = change(run["saw"]) or run["saw"]
        return judge.verdict("find", runs, 1, "AuthenticAMD", BARS)

    def wrong(self, name, change, *words):
        _, wrong = self.judged(name, change)
        self.assertEqual(len(wrong), 1, wrong)
        for word in (name, *words):
            self.assertIn(word, wrong[0])

    def test_what_is_right_passes(self):
        figures, wrong = self.judged()
        self.assertEqual(wrong, [])
        self.assertAlmostEqual(figures["by-uptime"]["wide_s"], 1.2)
        self.assertAlmostEqual(figures["by-uptime"]["lead_s"], 14)
        self.assertEqual({figures[name]["outside_s"] for name in judge.FOUND}, {0})

    def test_a_fault_that_came_before_or_after_the_named_seconds(self):
        for name in judge.FOUND:
            for by in (-4, 4):
                def move(saw):
                    saw["truth"] = [one + by for one in saw["truth"]]
                with self.subTest(name, by=by):
                    self.wrong(name, move, "outside_s")

    def test_what_it_says_of_late_timers(self):
        for name in judge.FOUND:
            def turned(saw):
                saw["told"]["late_timers_ruled_out"] = not saw["told"]["late_timers_ruled_out"]
            with self.subTest(name):
                self.wrong(name, turned, "whether late timers have a part in it")

    def test_a_date_that_had_come_by_the_last_look_that_was_well(self):
        def early(saw):
            saw["told"]["passed_at"]["date_inside"] = "2027-01-02T03:04:06Z"
        self.wrong("by-date", early, "outside_s is 1")

        def late(saw):
            saw["told"]["failed_at"]["date_inside"] = "2027-01-02T03:04:05Z"
        self.wrong("by-date", late, "outside_s is 1")

    def test_too_many_seconds(self):
        def wider(saw):
            saw["told"]["failed_at"]["uptime_s"] += 2
        self.wrong("by-uptime", wider, "wide_s is 3.2")

    def test_ends_that_are_the_wrong_way_round(self):
        def swap(saw):
            told = saw["told"]
            told["passed_at"], told["failed_at"] = told["failed_at"], told["passed_at"]
        _, wrong = self.judged("by-uptime", swap)
        self.assertIn("by-uptime: it failed before it passed", wrong)

    def test_a_point_too_near_and_a_repeat_that_passed(self):
        def nearer(saw):
            saw["told"]["point"]["uptime_s"] += 7
        self.wrong("by-its-end", nearer, "lead_s is 7")

        def rarer(saw):
            saw["told"]["failed_of_3"] = 2
        self.wrong("by-its-end", rarer, "failed_of_3 is 2")

    def test_another_exit_code(self):
        for name, must in BARS["find"]["ends with"].items():
            for code in {0, 1, 2, 3, 124} - {must}:
                with self.subTest(name, code=code):
                    self.wrong(name, lambda saw: saw | {"code": code}, f"ended with {code}, and {must} is right")

    def test_nervous_for_another_reason(self):
        self.wrong("nervous", lambda _: nothing(3, "no worker has room for it"), "late timers are to blame")

    def test_no_answer_proves_nothing(self):
        self.wrong("heals", lambda saw: saw | {"told": None}, "proves nothing", "said nothing in JSON")

    def test_a_machine_from_the_last_good_point(self):
        self.wrong("typed", lambda saw: saw | {"at_first": 1}, "ended with 1 at first")
        self.wrong("typed", lambda saw: saw | {"failed_after_s": None}, "never came to fail")
        self.wrong("typed", lambda _: {"at_first": None, "failed_after_s": None}, "printed no words")

    def test_what_it_takes_of_the_pool(self):
        figures, _ = self.judged()
        self.assertEqual(figures["left"], {"took_gib": 4.75, "captures_keep_gib": 1.5})

    def test_what_is_left(self):
        found, after = SAW["left"]["found"], SAW["left"]["after"]
        changes = {
            "is left, but": {"found": found | {"mch_8": "later-copy"}},
            "(pnt_3)": {"found": found | {"pnt_9": "later-9"}},
            "for each of 5 faults": {"found": {one: name for one, name in found.items() if one != "pnt_3"}},
            "(dsk_7)": {"frozen": []},
            "later rm ended with": {"removed": [0, 3, 0]},
            "later rm leaves later-0 (pnt_0)": {"after": after | {"pnt_0": "later-0"}},
            "the user's are gone: by-uptime (mch_1)": {"after": {"dsk_1": "by-uptime", "net_1": "originals"}},
        }
        for words, change in changes.items():
            with self.subTest(words):
                self.wrong("left", lambda saw: saw | change, words)

    def test_an_original_that_stopped_or_was_held(self):
        self.wrong("originals", lambda saw: saw | {"after": {"mch_1": [None, 1000.0]}}, "silent is 1")
        self.wrong("originals", lambda saw: saw | {"after": {"mch_1": [900.0, 1000.0]}}, "lives_apart_s is 10")


if __name__ == "__main__":
    unittest.main()
