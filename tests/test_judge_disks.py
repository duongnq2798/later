"""prove/judge.py must pass the group disks when it is right, and fail it by
every bar and by every sign it has.

The samples are what the machines of one run said, on an EPYC 7763."""

import copy
import unittest

from tests.test_judge import AMD, BARS, TOLD, but, judge, run


def postgres(told, lost=0, rows=None, amcheck=0, over_50ms=0, took=(1500, 9000, 21000), writer=0, errors=0,
             checkpoints=1, recoveries=0, kernel=0):
    """What `checks` and the logs said of a Postgres."""
    return {
        "told": told, "lost": lost, "rows": rows or told, "amcheck_ended": amcheck, "over_50ms": over_50ms,
        "took_us": dict(zip(("p50", "p99", "p100"), took)), "writer_ended": writer, "postgres_errors": errors,
        "checkpoints": checkpoints, "recoveries": recoveries, "kernel_errors": kernel,
    }


def trip(hops, disk, owed=0):
    figures = TOLD["figures"] | {"hops_disk_owed": owed}
    return copy.deepcopy(TOLD | {"hops": hops, "stayed": TOLD["stayed"] | {"disk": disk}, "figures": figures})


SPOILT = {"checkpoints": 1, "over_50ms": 4, "took": (3090, 8548, 173135)}
DISKS = [
    run("right", postgres(7140, checkpoints=57, over_50ms=2, took=(3945, 10547, 53281)),
        [trip(29359, 1266), trip(27238, 1049)]),
    run("captured", postgres(5380, **SPOILT), None),
    run("cold-right", postgres(3600, over_50ms=2, took=(4014, 10773, 53281), writer=None, recoveries=1), None),
    run("cold-captured", postgres(3580, rows=3584, over_50ms=2, took=(2983, 8008, 54827), writer=None,
                                  recoveries=1), None),
    run("files-right", {"e2fsck_ended": 0, "passes": 5}, None),
    run("files-captured", {"e2fsck_ended": 0, "passes": 5}, None),
    run("fault-disk", postgres(7140, checkpoints=60, over_50ms=17, took=(3237, 14177, 567356)),
        [trip(58287, 0, owed=1174)]),
    run("fault-lost-row", postgres(5380, lost=1, rows=5379, **SPOILT), None),
    run("fault-postgres-error", postgres(5380, lost=1, rows=5379, errors=1, **SPOILT), None),
    run("fault-kernel-error", postgres(5380, lost=1, rows=5379, errors=1, kernel=1, **SPOILT), None),
    run("fault-kernel-log", postgres(5380, lost=1, rows=5379, errors=1, kernel=None, **SPOILT), None),
    run("fault-index", postgres(5380, lost=1, rows=5380, errors=3, kernel=None, amcheck=2, **SPOILT), None),
    run("fault-files", {"e2fsck_ended": 4, "passes": 5}, None),
]
WHOLE = ("right", "captured", "cold-right", "cold-captured")


def one_of(name):
    return next(one for one in DISKS if one["run"] == name)


def altered(name, saw):
    """The runs with one that saw something else."""
    one = one_of(name)
    return but(DISKS, run(name, one["saw"] | saw, one["told"]))


def wrong_with(runs):
    return judge.verdict("disks", runs, 1, AMD, BARS)[1]


class Disks(unittest.TestCase):
    def fails(self, runs, *words):
        """That one run is wrong, in these words, and no other."""
        wrong = wrong_with(runs)
        self.assertEqual(len(wrong), 1, wrong)
        for word in words:
            self.assertIn(word, wrong[0])

    def test_what_is_right_passes(self):
        figures, wrong = judge.verdict("disks", DISKS, 1, AMD, BARS)
        self.assertEqual(wrong, [])
        self.assertEqual(sorted(figures), sorted(judge.DISKS))

    def test_each_bar_has_what_goes_over_it(self):
        over = {
            "lost_rows": {"lost": 1},
            "tables_broken": {"amcheck_ended": 2},
            "postgres_errors": {"postgres_errors": 1},
            "kernel_errors": {"kernel_errors": 1},
            "kernel_log_unread": {"kernel_errors": None},
        }
        most = BARS["disks"]["at most"]
        self.assertEqual(over.keys(), most["postgres"].keys())
        for name in WHOLE:
            for bar, saw in over.items():
                with self.subTest(name, bar=bar):
                    self.fails(altered(name, saw), f"{name}: {bar} is 1, at most 0")
        self.assertEqual(list(most["files"]), ["e2fsck_ended"])
        for name in ("files-right", "files-captured"):
            with self.subTest(name):
                self.fails(altered(name, {"e2fsck_ended": 4}), f"{name}: e2fsck_ended is 4, at most 0")

    def test_slow_transactions_fail_where_time_was_skipped(self):
        self.assertEqual(list(BARS["disks"]["at most"]["skipped"]), ["over_50ms"])
        self.assertEqual(wrong_with(altered("right", {"over_50ms": 2})), [])
        self.fails(altered("right", {"over_50ms": 3}), "right: over_50ms is 3, at most 2")

    def test_a_postgres_that_did_little_in_all_that_time_fails(self):
        self.fails(altered("right", {"told": 5999}), "right: told_rows is 5999, under 6000")
        self.fails(altered("right", {"checkpoints": 49}), "right: checkpoints is 49, under 50")

    def test_a_fault_that_leaves_no_sign_is_not_caught(self):
        signs = BARS["disks"]["caught when at least"]
        self.assertEqual(sorted(signs), sorted(name for name in judge.DISKS if name.startswith("fault-")))
        clean = {"over_50ms": 2, "lost": 0, "amcheck_ended": 0, "postgres_errors": 0, "kernel_errors": 0}
        for name in signs:
            saw = {"e2fsck_ended": 0} if name == "fault-files" else clean
            with self.subTest(name):
                self.fails(altered(name, saw), f"{name}: NOT CAUGHT: ")

    def test_a_host_that_stalls_is_no_catch(self):
        saw = one_of("fault-disk")["saw"]
        self.fails(but(DISKS, run("fault-disk", saw, [trip(58000, 2500)])), "NOT CAUGHT: hops_disk_owed is 0")

    def test_a_check_that_did_not_look_proves_nothing(self):
        for name in WHOLE:
            for why, saw in {
                "Postgres said of no row that it is committed": {"told": 0},
                "pg_amcheck did not look: it ended with 1": {"amcheck_ended": 1},
                "pg_amcheck did not look: it ended with 127": {"amcheck_ended": 127},
            }.items():
                with self.subTest(name, why=why):
                    self.fails(altered(name, saw), f"{name} proves nothing: {why}")
        for name in ("files-right", "files-captured", "fault-files"):
            for ended in (0, 8):
                with self.subTest(name, ended=ended):
                    runs = altered(name, {"e2fsck_ended": ended, "passes": 0})
                    self.fails(runs, f"{name} proves nothing: e2fsck went through 0 of its 5 passes")

    def test_the_run_must_have_been_what_its_name_says(self):
        for name in ("cold-right", "cold-captured"):
            runs = altered(name, {"recoveries": 0})
            self.fails(runs, f"{name} proves nothing: Postgres did not have to recover")
        for name in ("right", "captured", "fault-disk"):
            for ended in (1, None):
                with self.subTest(name, ended=ended):
                    runs = altered(name, {"writer_ended": ended})
                    self.fails(runs, f"{name} proves nothing: what wrote to it ended with {ended}")

    def test_a_run_without_its_trips_proves_nothing(self):
        there = trip(29000, 1300)
        for name in ("right", "fault-disk"):
            saw = one_of(name)["saw"]
            for why, told in {
                "the order to skip was not answered": None,
                "nothing was skipped": [there, there | {"hops": 0}],
                "the trip ended as OUT_OF_TIME": [there | {"end": "OUT_OF_TIME"}, there],
                "the trip failed: refused": [there, {"failed": "refused"}],
            }.items():
                with self.subTest(name, why=why):
                    self.fails(but(DISKS, run(name, saw, told)), f"{name} proves nothing: {why}")
        saw = one_of("right")["saw"]
        runs = but(DISKS, run("right", saw, [trip(29000, 9), trip(29000, 10)]))
        self.fails(runs, "right proves nothing: the disk was seen owing an answer only 19 times")

    def test_what_was_not_looked_at_proves_nothing(self):
        for name in judge.DISKS:
            one = one_of(name)
            with self.subTest(name):
                unseen = but(DISKS, run(name, None, one["told"]))
                self.fails(unseen, f"{name} proves nothing: it was not looked at to the end")
                without = [one for one in DISKS if one["run"] != name]
                self.fails(without, f"{name} proves nothing: it is not in the report")
                for what in one["saw"]:
                    saw = {key: value for key, value in one["saw"].items() if key != what}
                    if what not in ("rows", "writer_ended", "recoveries"):
                        self.fails(but(DISKS, run(name, saw, one["told"])), f"its report lacks '{what}'")


if __name__ == "__main__":
    unittest.main()
