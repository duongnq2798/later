"""prove/judge.py must pass the group days when it is right, and fail it by
every bar and by every sign it has."""

import copy
import unittest

from tests.test_judge import AMD, BARS, TOLD, altered, but, judge, run

S, DAY = 10**9, 86400 * 10**9
# When this host's date was looked at first, and when the machine was booted.
NOW = 1_798_001_000 * S
BOOTED = NOW - 40 * S


def look(at, date_set=0, ahead=0):
    """`at` ns after the first look: the machine's clocks are `ahead` of the
    host's, and its date was then set on by `date_set`."""
    uptime = NOW + at - BOOTED + ahead
    inside = {"date_ns": BOOTED + uptime + date_set, "uptime_ns": uptime, "read_within_ns": 120}
    return {"inside": inside, "host_ns": [NOW + at - 30_000_000, NOW + at + 9_000_000]}


def looks(before, after):
    return {"before": before, "after": after}


FAR = 2142720 * S - 20 * S
WENT = TOLD | {"gone_ns": 2142720 * S, "ahead_ns": FAR}
REFUSED = "this machine is not a copy of another: skipping cannot be undone, so it is refused"
NOT_OURS = "the machine has no such guest service"

DAYS = [
    run("right-ahead", looks(look(0), look(30 * S, ahead=FAR)), WENT),
    run("right-paused", looks(look(0), look(36 * S, ahead=FAR)), WENT),
    run("right-captured", looks(look(0), look(42 * S, ahead=FAR)), WENT),
    # A copy's clocks stood still from its capture on.
    run("right-copied", looks(look(0), look(48 * S, ahead=FAR - 4 * S)), WENT),
    run("right-woken", looks(look(0), look(60 * S, ahead=FAR - 7 * S)), WENT),
    *(run(f"fault-{how}", looks(look(70 * S, ahead=DAY), look(76 * S, date_set=-DAY, ahead=DAY)), WENT)
      for how in ("paused", "captured", "copied", "woken")),
    run("host-unskipped", looks(look(90 * S, date_set=-3600 * S), look(95 * S, date_set=-20_000_000)), None),
    run("host-original", looks(look(100 * S), look(110 * S, date_set=7 * S, ahead=-7 * S)), {"failed": REFUSED}),
    run("host-stock", looks(look(60 * S, ahead=FAR), look(130 * S, date_set=60 * S - FAR, ahead=FAR - 60 * S)),
        {"failed": NOT_OURS}),
]


def wrong_with(runs):
    return judge.verdict("days", runs, 1, AMD, BARS)[1]


def seen(name):
    return copy.deepcopy(next(one["saw"] for one in DAYS if one["run"] == name))


class Days(unittest.TestCase):
    def fails(self, runs, *words):
        """That one run is wrong, in these words, and no other."""
        wrong = wrong_with(runs)
        self.assertEqual(len(wrong), 1, wrong)
        for word in words:
            self.assertIn(word, wrong[0])

    def set_by(self, name, ns):
        """The runs, with the date in one machine set by so much more."""
        saw = seen(name)
        saw["after"]["inside"]["date_ns"] += ns
        return altered(name, saw, runs=DAYS)

    def test_what_is_right_passes(self):
        figures, wrong = judge.verdict("days", DAYS, 1, AMD, BARS)
        self.assertEqual(wrong, [])
        self.assertEqual(sorted(figures), sorted(judge.DAYS))

    def test_a_skipped_machine_whose_date_was_set_fails(self):
        for how in ("ahead", "paused", "captured", "copied", "woken"):
            for ns in (6_000_000, -6_000_000):
                with self.subTest(how, ns=ns):
                    self.fails(self.set_by(f"right-{how}", ns), f"right-{how}: date_set_ms is 6, at most 5")
        self.assertEqual(wrong_with(self.set_by("right-paused", 4_900_000)), [])

    def test_a_skipped_machine_that_is_back_at_the_host_s_date_fails(self):
        wrong = wrong_with(self.set_by("right-copied", -FAR))
        self.assertEqual(len(wrong), 2, wrong)
        self.assertIn("right-copied: days_ahead is ", wrong[0])
        self.assertIn("right-copied: date_set_ms is 2.143e+09", wrong[1])

    def test_one_that_never_went_ahead_fails(self):
        """Its date agrees with its uptime, and neither went on."""
        runs = altered("right-ahead", looks(look(0), look(30 * S)), runs=DAYS)
        self.fails(runs, "right-ahead: days_ahead is 0, under 24.7")

    def test_the_fault_is_not_caught_where_the_date_did_not_fall_back(self):
        for how in ("paused", "captured", "copied", "woken"):
            name = f"fault-{how}"
            for left, date_set in {"0": 0, "3600": -3600 * S, "-8.64e+04": DAY}.items():
                saw = looks(look(70 * S, ahead=DAY), look(76 * S, date_set=date_set, ahead=DAY))
                with self.subTest(name, left=left):
                    self.fails(altered(name, saw, runs=DAYS), f"{name}: NOT CAUGHT: fell_back_s is {left}, caught at")

    def test_a_machine_that_is_not_given_the_host_s_date_fails(self):
        for name in ("host-unskipped", "host-original", "host-stock"):
            for ns in (-600_000_000, 600_000_000):
                with self.subTest(name, ns=ns):
                    self.fails(self.set_by(name, ns), f"{name}: off_host_ms is ", "at most 500")

    def test_a_date_that_was_never_wrong_proves_nothing(self):
        """The host's date would then be there whether or not it is given."""
        for name in ("host-unskipped", "host-original", "host-stock"):
            with self.subTest(name):
                runs = altered(name, looks(look(90 * S), look(95 * S)), runs=DAYS)
                self.fails(runs, f"{name} proves nothing: its date was set by 0 ms")

    def test_the_order_must_be_refused_for_the_right_reason(self):
        for name in ("host-original", "host-stock"):
            for told in (None, TOLD, {"failed": "no last word within 90 s"}):
                with self.subTest(name, told=told):
                    self.fails(but(DAYS, run(name, seen(name), told)), f"{name}: the order to skip it was not refused")

    def test_a_run_without_its_trip_proves_nothing(self):
        for name in (one for one in judge.DAYS if not one.startswith("host-")):
            for why, told in {
                "the order to skip was not answered": None,
                "nothing was skipped": WENT | {"hops": 0},
                "the trip ended as OUT_OF_TIME": WENT | {"end": "OUT_OF_TIME"},
                "the trip failed: no such machine": {"failed": "no such machine"},
            }.items():
                with self.subTest(name, why=why):
                    self.fails(but(DAYS, run(name, seen(name), told)), f"{name} proves nothing: {why}")

    def test_a_machine_that_was_not_looked_into_proves_nothing(self):
        for name in judge.DAYS:
            with self.subTest(name):
                unread = f"{name} proves nothing: the machine's clocks could not be read"
                self.fails(but(DAYS, run(name, None, WENT)), unread)
                without = [one for one in DAYS if one["run"] != name]
                self.fails(without, f"{name} proves nothing: it is not in the report")
        runs = altered("right-paused", {"after": {"host_ns": [1, 2]}}, runs=DAYS)
        self.fails(runs, "right-paused proves nothing: its report lacks 'inside'")

    def test_clocks_that_were_not_read_together_prove_nothing(self):
        for when in ("before", "after"):
            saw = seen("right-woken")
            saw[when]["inside"]["read_within_ns"] = 2_000_000
            with self.subTest(when):
                runs = altered("right-woken", saw, runs=DAYS)
                self.fails(runs, "right-woken proves nothing: ", "never read close together")

    def test_the_bars_name_the_runs_there_are(self):
        for bars, kind in {"caught when at least": "fault-", "set by at least, in ms": "host-"}.items():
            named = sorted(name for name in judge.DAYS if name.startswith(kind))
            self.assertEqual(sorted(BARS["days"][bars]), named)


if __name__ == "__main__":
    unittest.main()
