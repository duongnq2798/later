"""prove/judge.py must pass the group days when it is right, and fail it by
every bar and by every sign it has.

The samples are what the machines of one run said, on an EPYC 7763."""

import copy
import unittest

from tests.test_judge import AMD, BARS, TOLD, altered, but, judge, run

S, DAY = 10**9, 86400 * 10**9


def look(date, uptime, host_before, host_after):
    inside = {"date_ns": date, "uptime_ns": uptime, "read_within_ns": 49}
    return {"inside": inside, "host_ns": [host_before, host_after]}


def looks(before, after):
    return {"before": before, "after": after}


def later(one, by, date_set=0):
    """A look `by` ns after this one, at a machine whose date was set on by
    `date_set` meanwhile."""
    date, uptime, (before, after) = one["inside"]["date_ns"], one["inside"]["uptime_ns"], one["host_ns"]
    return look(date + by + date_set, uptime + by, before + by, after + by)


FIRST = look(1798001222227581110, 2751625385, 1798001222227037552, 1798001222255097810)
CAPTURED = look(1798087684685916699, 172808073295281, 1798001286000603944, 1798001286016945757)
WENT = TOLD | {"gone_ns": 2142720000088608, "ahead_ns": 2142686148948686, "hops": 5357}
A_DAY = TOLD | {"gone_ns": 86400000087630, "ahead_ns": 0, "hops": 216}
REFUSED = "this machine is not a copy of another: skipping cannot be undone, so it is refused"

DAYS = [
    run("right-ahead", looks(FIRST, look(
        1800143945066518985, 2142725590563260, 1798001258193815302, 1798001258209739416)), WENT),
    run("right-paused", looks(FIRST, look(
        1800143948168871187, 2142728692915471, 1798001261295808323, 1798001261312297909)), WENT),
    run("right-captured", looks(FIRST, look(
        1800143950401053528, 2142730925097803, 1798001263518556442, 1798001263546337835)), WENT),
    run("right-copied", looks(FIRST, look(
        1800143950361824687, 2142730885868962, 1798001265833776697, 1798001265858683572)), WENT),
    run("right-woken", looks(FIRST, look(
        1800143955021446967, 2142735545491251, 1798001273383933561, 1798001273409887218)), WENT),
    run("fault-paused", looks(
        look(1798087677946348343, 86402821909632, 1798001279416178922, 1798001279441826879),
        look(1798001282523364543, 86405910743134, 1798001282509012205, 1798001282531731522)), A_DAY),
    run("fault-captured", looks(CAPTURED, look(
        1798001288195199639, 172810267254273, 1798001288189612924, 1798001288213275272)), A_DAY),
    run("fault-copied", looks(CAPTURED, look(
        1798001290495146621, 172810230913783, 1798001290499608268, 1798001290523425939)), A_DAY),
    run("fault-woken", looks(
        look(1798087692798871209, 259214870925834, 1798001294174427974, 1798001294190233235),
        look(1798001301596605220, 259217045702777, 1798001301598082727, 1798001301634310600)), A_DAY),
    run("host-unskipped", looks(
        look(1797997703066130128, 2784667786, 1798001304096729634, 1798001304116928508),
        look(1798001307192296860, 5866711815, 1798001307181533224, 1798001307197651384)), None),
    run("host-original", looks(
        look(1798001309347577982, 90491686286, 1798001309382530256, 1798001309405975987),
        look(1798001316859777874, 92660512185, 1798001316867374295, 1798001316889843928)), {"failed": REFUSED}),
    run("host-stock", looks(
        look(1800143957095568754, 2142737619613038, 1798001275459478152, 1798001275482336560),
        look(1798001319989403877, 2142730954469628, 1798001320005961497, 1798001320028807110)),
        {"failed": "the machine has no such guest service"}),
]
HOW = ("paused", "captured", "copied", "woken")
OF_THE_HOST = ("host-unskipped", "host-original", "host-stock")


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
        return altered(name, saw | {"after": later(saw["after"], 0, date_set=ns)}, runs=DAYS)

    def test_what_is_right_passes(self):
        figures, wrong = judge.verdict("days", DAYS, 1, AMD, BARS)
        self.assertEqual(wrong, [])
        self.assertEqual(sorted(figures), sorted(judge.DAYS))

    def test_a_skipped_machine_whose_date_was_set_fails(self):
        for how in ("ahead", *HOW):
            for ns in (6_000_000, -6_000_000):
                with self.subTest(how, ns=ns):
                    self.fails(self.set_by(f"right-{how}", ns), f"right-{how}: date_set_ms is 6, at most 5")
        self.assertEqual(wrong_with(self.set_by("right-paused", 4_900_000)), [])

    def test_a_skipped_machine_that_is_given_the_host_s_date_fails(self):
        wrong = wrong_with(self.set_by("right-copied", -WENT["ahead_ns"]))
        self.assertEqual(len(wrong), 3, wrong)
        self.assertIn("right-copied: days_ahead is ", wrong[0])
        self.assertIn("right-copied: date_set_ms is 2.143e+09", wrong[1])
        self.assertIn("right-copied: lost_s is 2.143e+06", wrong[2])

    def test_a_skipped_machine_whose_whole_clock_was_moved_fails(self):
        """Its date still agrees with its uptime."""
        for how in ("ahead", *HOW):
            name = f"right-{how}"
            saw = seen(name)
            for moved, bar in {-400: "at most 60", 400: "under -5"}.items():
                inside = saw["after"]["inside"]
                set_on = inside | {key: inside[key] + moved * S for key in ("date_ns", "uptime_ns")}
                runs = altered(name, saw | {"after": saw["after"] | {"inside": set_on}}, runs=DAYS)
                with self.subTest(name, moved=moved):
                    self.fails(runs, f"{name}: lost_s is ", bar)

    def test_a_machine_that_never_went_ahead_fails(self):
        """Its date agrees with its uptime, but neither went on."""
        still = looks(FIRST, later(FIRST, 30 * S))
        self.fails(but(DAYS, run("right-ahead", still, WENT | {"ahead_ns": 0})), "right-ahead: days_ahead is 0, under 24.7")

    def test_the_fault_is_not_caught_where_the_date_did_not_fall_back(self):
        for how in HOW:
            name = f"fault-{how}"
            before = seen(name)["before"]
            for fell, date_set in {"0": 0, "3600": -3600 * S, "-8.64e+04": DAY}.items():
                runs = altered(name, looks(before, later(before, 6 * S, date_set)), runs=DAYS)
                with self.subTest(name, fell=fell):
                    self.fails(runs, f"{name}: NOT CAUGHT: fell_back_s is {fell}, caught at 86000")

    def test_a_date_that_fell_to_another_than_the_host_s_is_not_this_fault(self):
        for how in HOW:
            name = f"fault-{how}"
            to_1970 = 5 * S - seen(name)["after"]["inside"]["date_ns"]
            with self.subTest(name):
                self.fails(self.set_by(name, to_1970), f"{name}: off_host_ms is 1.798e+12, at most 500")

    def test_a_machine_that_is_not_given_the_host_s_date_fails(self):
        for name in OF_THE_HOST:
            for ns in (-600_000_000, 600_000_000):
                with self.subTest(name, ns=ns):
                    self.fails(self.set_by(name, ns), f"{name}: off_host_ms is ", "at most 500")

    def test_a_date_that_was_never_wrong_proves_nothing(self):
        """It would then be the host's whether or not it is given."""
        for name in OF_THE_HOST:
            after = seen(name)["after"]
            runs = altered(name, looks(later(after, -5 * S), after), runs=DAYS)
            with self.subTest(name):
                self.fails(runs, f"{name} proves nothing: its date was set by 0 ms")

    def test_the_order_must_be_refused_for_the_right_reason(self):
        for name in ("host-original", "host-stock"):
            for told in (None, TOLD, {"failed": "no last word within 90 s"}):
                with self.subTest(name, told=told):
                    runs = but(DAYS, run(name, seen(name), told))
                    self.fails(runs, f"{name}: the order to skip it was not refused")

    def test_a_run_without_its_trip_proves_nothing(self):
        for name in ("right-ahead", *(f"{kind}-{how}" for kind in ("right", "fault") for how in HOW)):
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
        self.assertEqual(sorted(BARS["days"]["caught when at least"]), sorted(f"fault-{how}" for how in HOW))
        self.assertEqual(sorted(BARS["days"]["set by at least, in ms"]), sorted(OF_THE_HOST))


if __name__ == "__main__":
    unittest.main()
