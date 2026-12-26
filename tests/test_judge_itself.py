"""prove/judge.py on the group itself: it must pass what is right of virtax's own
control node, and fail each other thing that `later find` can say of it. The samples
are made up from what `later` says."""

import unittest

from tests.test_judge_find import BARS, DATE, LATE, end, found, judge, nothing

ENDED = "the certificate is issued until 2027-01-02T03:04:06Z, and it is 2027-01-02T03:04:06Z"


def runs():
    """What was seen when all is right, anew each time."""
    fails = found(
        DATE, DATE, end(2592003.4, "2027-01-02T03:04:05Z"), end(2592004.3, "2027-01-02T03:04:06Z"), ruled_out=False)
    fails["told"]["why"] = f"{ENDED}; timers fired up to 400 s late before the last good point"
    saw = {
        "control": nothing(0, f"checked every 5d, all passed{LATE}"),
        "control-no-issuer": fails,
        "originals": {"before": {"mch_1": [10.0, 100.0]}, "after": {"mch_1": [910.2, 1000.0]}},
    }
    return [{"run": name, "saw": one, "told": None} for name, one in saw.items()]


RUNS = runs()


class Itself(unittest.TestCase):
    def wrong(self, name, change, *words):
        seen = runs()
        for run in seen:
            if run["run"] == name:
                change(run["saw"])
        _, wrong = judge.verdict("itself", seen, 1, "AuthenticAMD", BARS)
        self.assertEqual(len(wrong), 1, wrong)
        for word in (name, *words):
            self.assertIn(word, wrong[0])

    def test_what_is_right_passes(self):
        figures, wrong = judge.verdict("itself", RUNS, 1, "GenuineIntel", BARS)
        self.assertEqual(wrong, [])
        self.assertEqual(figures["control-no-issuer"]["outside_s"], 0)

    def test_it_is_right_too_where_virtax_calls_it_expired(self):
        seen = runs()
        [run] = [run for run in seen if run["run"] == "control-no-issuer"]
        run["saw"]["told"]["why"] = f"{ENDED}, and virtax calls it expired; timers fired up to 400 s late"
        _, wrong = judge.verdict("itself", seen, 1, "AuthenticAMD", BARS)
        self.assertEqual(wrong, [])

    def test_a_certificate_that_ended_before_or_after_the_named_seconds(self):
        for by in (-3, 3):
            with self.subTest(by=by):
                self.wrong("control-no-issuer", lambda saw: saw.update(truth=[DATE + by] * 2), "outside_s")

    def test_another_exit_code(self):
        for name, must in BARS["itself"]["ends with"].items():
            for code in {0, 1, 2, 3, 124} - {must}:
                with self.subTest(name, code=code):
                    self.wrong(name, lambda saw: saw.update(code=code), f"ended with {code}, and {must} is right")

    def test_the_node_fails_in_another_way(self):
        def change(saw):
            saw["told"]["why"] = "it did not keep what it was given"
        self.wrong("control-no-issuer", change, "it fails in another way")

    def test_an_original_that_does_not_answer(self):
        self.wrong("originals", lambda saw: saw["after"].update(mch_1=[None, 1000.0]), "silent")

    def test_a_run_that_is_not_there_or_says_nothing(self):
        for name in BARS["itself"]["ends with"]:
            with self.subTest(name):
                self.wrong(name, lambda saw: saw.update(told=None), "proves nothing")
                _, wrong = judge.verdict("itself", [run for run in RUNS if run["run"] != name], 1, "GenuineIntel", BARS)
                self.assertEqual(wrong, [f"{name} proves nothing: it is not in the report"])


if __name__ == "__main__":
    unittest.main()
