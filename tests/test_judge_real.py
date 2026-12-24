"""prove/judge.py on the group real: it must pass what is right of two programs of
today, and fail each other thing that `later find` can say of them. The samples
are made up from what `later` says."""

import unittest

from tests.test_judge_find import BARS, LATE, end, found, judge, nothing


TIMED_OUT = "wget: download timed out"
ASKED = (
    "; copies were slow to pass and so were asked at their beginning too: what shows only when nobody asks for long was"
    " not looked for"
)


def when(saw, only_when_nobody_asks):
    saw["told"]["only_when_nobody_asks"] = only_when_nobody_asks
    return saw


def says(saw, why):
    saw["told"]["why"] = why
    return saw


def runs():
    """What was seen when all is right, anew each time."""
    saw = {
        "haproxy": says(when(found(
            2147500.1, 2147501.3, end(2147499.8), end(2147502.9), ruled_out=False), True), f"{TIMED_OUT}; a copy that"),
        "freeunit": when(found(3690167.2, 3690167.4, end(3690166.4), end(3690170.2), ruled_out=False), True),
        **{name: nothing(0, f"checked every 1d, all passed{LATE}") for name in (
            "haproxy-one-visitor", "haproxy-no-limit", "haproxy-mended", "freeunit-mended")},
        "haproxy-rebuilt": nothing(1, TIMED_OUT), "freeunit-rebuilt": nothing(1, "it ended with code 1"),
        "originals": {"before": {"mch_1": [10.0, 100.0]}, "after": {"mch_1": [910.2, 1000.0]}},
    }
    return [{"run": name, "saw": one, "told": None} for name, one in saw.items()]


RUNS = runs()


class Real(unittest.TestCase):
    def wrong(self, name, change, *words):
        seen = runs()
        for run in seen:
            if run["run"] == name:
                run["saw"] = change(run["saw"]) or run["saw"]
        _, wrong = judge.verdict("real", seen, 1, "AuthenticAMD", BARS)
        self.assertEqual(len(wrong), 1, wrong)
        for word in (name, *words):
            self.assertIn(word, wrong[0])

    def test_what_is_right_passes(self):
        figures, wrong = judge.verdict("real", RUNS, 1, "GenuineIntel", BARS)
        self.assertEqual(wrong, [])
        self.assertAlmostEqual(figures["haproxy"]["known_to_s"], 1.2)
        self.assertEqual({figures[name]["outside_s"] for name in ("haproxy", "freeunit")}, {0})

    def test_a_fault_that_came_before_or_after_the_named_seconds(self):
        for name in ("haproxy", "freeunit"):
            for by in (-8, 8):
                def move(saw):
                    saw["truth"] = [one + by for one in saw["truth"]]
                with self.subTest(name, by=by):
                    self.wrong(name, move, "outside_s")

    def test_another_exit_code(self):
        for name, must in BARS["real"]["ends with"].items():
            for code in {0, 1, 2, 3, 124} - {must}:
                with self.subTest(name, code=code):
                    self.wrong(name, lambda saw: saw | {"code": code}, f"ended with {code}, and {must} is right")

    def test_whether_it_shows_only_when_nobody_asks(self):
        for told in (None, False):
            with self.subTest(told):
                self.wrong("haproxy", lambda saw: when(saw, told), "only when nobody asks")

    def test_it_fails_in_another_way(self):
        """As one that was built wrong would."""
        gone = "the service ended on the way, and virtax does not say with what code"
        for name in ("haproxy", "haproxy-rebuilt", "freeunit", "freeunit-rebuilt"):
            with self.subTest(name):
                self.wrong(name, lambda saw: says(saw, gone), "it fails in another way: the service ended on the way")

    def test_all_is_well_of_copies_that_were_asked_on_the_way(self):
        """HAProxy's fault is gone then, and so a 0 says nothing."""
        for name in ("haproxy-one-visitor", "haproxy-no-limit", "haproxy-mended"):
            with self.subTest(name):
                self.wrong(name, lambda saw: says(saw, "checked every 1d, all passed" + ASKED), "proves nothing")

    def test_when_the_last_visitor_came_is_not_known(self):
        self.wrong("haproxy", lambda saw: saw | {"truth": None}, "proves nothing")

    def test_all_that_is_missing_or_silent(self):
        for name in BARS["real"]["ends with"]:
            with self.subTest(name):
                self.wrong(name, lambda saw: saw | {"told": None}, "proves nothing")
                _, wrong = judge.verdict("real", [run for run in RUNS if run["run"] != name], 1, "GenuineIntel", BARS)
                self.assertEqual(wrong, [f"{name} proves nothing: it is not in the report"])


if __name__ == "__main__":
    unittest.main()
