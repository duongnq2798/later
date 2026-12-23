"""prove/judge.py must pass the group disks when it is right, and fail it by
every bar and by every sign it has.

The samples are what the machines of one run said, on an EPYC 7763."""

import copy
import re
import unittest

from tests.test_judge import AMD, BARS, TOLD, but, judge, run

SCRIPT = (judge.HERE / "disks").read_text(encoding="utf-8")


def postgres(told, lost=0, rows=None, amcheck=0, over_50ms=0, before=0, took=(1500, 9000, 21000), most=21000,
             skipped=(358, 0, 0), writer=0, errors=0, checkpoints=1, recoveries=0, kernel=0):
    """What `checks` and the logs said of a Postgres."""
    return {
        "told": told, "lost": lost, "rows": rows or told, "amcheck_ended": amcheck, "over_50ms": over_50ms,
        "over_50ms_before": before, "took_us": dict(zip(("p50", "p99", "p100"), took)), "most_us": most,
        **dict(zip(("rounds", "skipped_in", "skipped_us"), skipped)),
        "writer_ended": writer, "postgres_errors": errors, "checkpoints": checkpoints, "recoveries": recoveries,
        "kernel_errors": kernel,
    }


def trip(hops, disk, owed=0):
    figures = TOLD["figures"] | {"hops_disk_owed": owed}
    return copy.deepcopy(TOLD | {"hops": hops, "stayed": TOLD["stayed"] | {"disk": disk}, "figures": figures})


SPOILT = {"checkpoints": 1, "over_50ms": 5, "took": (3189, 10423, 264572), "most": 264572}
CRASHED = SPOILT | {"checkpoints": 2, "recoveries": 1}
PLAYED = {"e2fsck_ended": 0, "passes": 5, "journal_played": 1}
DISKS = [
    run("right", postgres(7140, checkpoints=57, before=2, took=(3966, 11104, 55855)),
        [trip(29154, 1371), trip(27056, 1049)]),
    # Most of its hops within a round are of half a millisecond, and few are far.
    run("fault-disk", postgres(7200, checkpoints=60, over_50ms=2, took=(1009, 3882, 567412), most=567412,
                               skipped=(360, 41, 588000)),
        [trip(57978, 0, owed=493)]),
    run("captured", postgres(4940, **SPOILT), None),
    run("fault-lost-row", postgres(4940, lost=1, rows=4939, **SPOILT), None),
    run("fault-postgres-error", postgres(4940, lost=1, rows=4939, errors=1, **SPOILT), None),
    run("fault-crash", postgres(4940, lost=1, rows=4939, errors=2, **CRASHED), None),
    run("fault-kernel-error", postgres(4940, lost=1, rows=4939, errors=2, kernel=1, **CRASHED), None),
    run("fault-kernel-log", postgres(4940, lost=1, rows=4939, errors=2, kernel=None, **CRASHED), None),
    run("fault-index", postgres(4940, lost=1, rows=4940, errors=4, kernel=None, amcheck=2, **CRASHED), None),
    run("cold-right", postgres(3600, before=2, took=(3974, 11379, 55855), writer=None, recoveries=1), None),
    run("cold-captured", postgres(3440, rows=3460, over_50ms=2, took=(3011, 8331, 54610), writer=None,
                                  recoveries=1), None),
    run("fault-mount", postgres(7140, over_50ms=17, before=2, took=(3409, 12243, 538524), recoveries=1, kernel=1),
        None),
    run("files-right", PLAYED, None),
    run("files-captured", PLAYED, None),
    run("fault-journal", PLAYED | {"journal_played": 0}, None),
    run("fault-files", PLAYED | {"e2fsck_ended": 4}, None),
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
            "crashes": {},
            "kernel_errors": {"kernel_errors": 1},
            "kernel_log_unread": {"kernel_errors": None},
        }
        most = BARS["disks"]["at most"]
        self.assertEqual(over.keys(), most["postgres"].keys())
        for name in WHOLE:
            # The start on a captured disk is a recovery too, and is right.
            over["crashes"] = {"recoveries": one_of(name)["saw"]["recoveries"] + 1}
            for bar, saw in over.items():
                with self.subTest(name, bar=bar):
                    self.fails(altered(name, saw), f"{name}: {bar} is 1, at most 0")
        self.assertEqual(list(most["files"]), ["e2fsck_ended", "journal_unplayed"])
        for name in ("files-right", "files-captured"):
            with self.subTest(name):
                self.fails(altered(name, {"e2fsck_ended": 4}), f"{name}: e2fsck_ended is 4, at most 0")
                self.fails(altered(name, {"journal_played": 0}), f"{name}: journal_unplayed is 1, at most 0")

    def test_time_that_is_skipped_while_it_waits_for_its_disk_fails(self):
        self.assertEqual(list(BARS["disks"]["at most"]["skipped"]), ["skipped_waiting_ms"])
        # Once in a while a round waits for a timer of Postgres's own, as here on a Xeon 8573C.
        self.assertEqual(wrong_with(altered("right", {"skipped_in": 1, "skipped_us": 673})), [])
        self.fails(altered("right", {"skipped_in": 40, "skipped_us": 20100}), "right: skipped_waiting_ms is 20.1, at most 20")

    def test_a_disk_that_is_slow_for_a_moment_is_let_be(self):
        self.assertEqual(wrong_with(altered("right", {"over_50ms": 22, "most_us": 411670})), [])
        slow = altered("fault-disk", {"over_50ms": 22, "most_us": 411670, "skipped_in": 0, "skipped_us": 0})
        self.fails(slow, "fault-disk: NOT CAUGHT: skipped_waiting_ms is 0, caught at 20")

    def test_rounds_that_were_not_timed_prove_nothing(self):
        for name in ("right", "fault-disk"):
            self.fails(altered(name, {"rounds": 0}), f"{name} proves nothing: none of its rounds was timed")

    def test_a_postgres_that_did_little_in_all_that_time_fails(self):
        self.fails(altered("right", {"told": 5999}), "right: told_rows is 5999, under 6000")
        self.fails(altered("right", {"checkpoints": 49}), "right: checkpoints is 49, under 50")

    def test_a_fault_that_leaves_no_sign_is_not_caught(self):
        signs = BARS["disks"]["caught when at least"]
        self.assertEqual(sorted(signs), sorted(name for name in judge.DISKS if name.startswith("fault-")))
        clean = {"skipped_us": 19000, "lost": 0, "amcheck_ended": 0, "postgres_errors": 0, "kernel_errors": 0}
        for name in signs:
            saw = PLAYED if name in judge.FILES else clean | {"recoveries": int(name in judge.COLD)}
            with self.subTest(name):
                self.fails(altered(name, saw), f"{name}: NOT CAUGHT: ")

    def test_a_sign_from_before_the_fault_is_no_catch(self):
        before = "fault-crash", "fault-kernel-error"
        self.fails(altered(before[0], {"kernel_errors": 1}), f"{before[1]} proves nothing: kernel_errors was so before")
        for before, name in zip(judge.SPOILT, judge.SPOILT[1:]):
            # As if the fault had been planted a look too early.
            runs = altered(before, one_of(name)["saw"])
            with self.subTest(name):
                self.assertIn(f"{name} proves nothing: ", " ".join(wrong_with(runs)))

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
        for name in judge.FILES:
            for ended in (0, 8):
                with self.subTest(name, ended=ended):
                    runs = altered(name, {"e2fsck_ended": ended, "passes": 0})
                    self.fails(runs, f"{name} proves nothing: e2fsck went through 0 of its 5 passes")

    def test_the_run_must_have_been_what_its_name_says(self):
        for name in judge.COLD:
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
                    if what not in ("rows", "writer_ended"):
                        self.fails(but(DISKS, run(name, saw, one["told"])), f"its report lacks '{what}'")


def counted(pattern, but, line):
    """Whether prove/disks counts the line, by two of its patterns for grep."""
    found, passed_over = (re.search(rf"^{name}='(.*)'$", SCRIPT, re.MULTILINE)[1] for name in (pattern, but))
    return bool(re.search(found, line, re.IGNORECASE) and not re.search(passed_over, line))


class Logs(unittest.TestCase):
    """What a log says of trouble is counted, whenever it says it, and what it
    says of no trouble is not."""

    def test_the_kernel_s(self):
        for line in (
            "blk_update_request: I/O error, dev vda, sector 2048 op 0x0:(READ) flags 0x0 phys_seg 1 prio class 2",
            "INFO: task postgres:88 blocked for more than 122 seconds.",
            "rcu: INFO: rcu_sched self-detected stall on CPU",
            "watchdog: BUG: soft lockup - CPU#0 stuck for 26s! [postgres:88]",
            "clocksource: timekeeping watchdog on CPU0: Marking clocksource 'tsc' as unstable because the skew is too large:",
            "WARNING: CPU: 0 PID: 88 at kernel/time/timekeeping.c:1000 timekeeping_advance+0x5a/0x5e0",
            "Oops: general protection fault, probably for non-canonical address 0xdead000000000100: 0000 [#1] SMP",
            "Out of memory: Killed process 88 (postgres) total-vm:215120kB, anon-rss:1200kB",
            "EXT4-fs error (device vda): ext4_validate_block_bitmap:423: comm postgres: bg 0: bad block bitmap checksum",
            "EXT4-fs warning (device vda): ext4_clear_journal_err:6373: Filesystem error recorded from previous mount",
            "EXT4-fs (vda): warning: mounting fs with errors, running e2fsck is recommended",
            "EXT4-fs (vda): error loading journal",
            "EXT4-fs (vda): Remounting filesystem read-only",
            "JBD2: Detected IO errors while flushing file data on vda-8",
            "Aborting journal on device vda-8.",
            "postgres[88]: segfault at 0 ip 000055d0c8a3f2b1 sp 00007ffd3c2b8a10 error 4 in postgres[55d0c8600000+5c0000]",
            "traps: postgres[88] general protection fault ip:55d0c8a3f2b1 sp:7ffd3c2b8a10 error:0 in postgres[55d0c8600000]",
            "traps: postgres[88] trap invalid opcode ip:55d0c8a3f2b1 sp:7ffd3c2b8a10 error:0 in postgres[55d0c8600000]",
        ):
            for when in ("[    0.312345] ", "[  900.312345] "):
                with self.subTest(when + line):
                    self.assertTrue(counted("trouble", "of_processor", when + line))
        for line in (
            "[    0.084462] Speculative Return Stack Overflow: WARNING: See"
            " https://kernel.org/doc/html/latest/admin-guide/hw-vuln/srso.html for mitigation options.",
            "[    0.000000] x86/split lock detection: #DB: warning on user-space bus_locks",
            "[    0.312345] EXT4-fs (vda): recovery complete",
            "[    0.312345] EXT4-fs (vda): mounted filesystem 5f0c r/w with ordered data mode. Quota mode: none.",
            "[    0.137522] clocksource: Switched to clocksource kvm-clock",
        ):
            with self.subTest(line):
                self.assertFalse(counted("trouble", "of_processor", line))

    def test_postgres_s(self):
        for line in (
            "ERROR:  division by zero",
            "PANIC:  could not write to file \"pg_wal/xlogtemp.88\": Input/output error",
            "LOG:  could not fsync file \"base/5/16384\": Input/output error",
            "LOG:  checkpointer process (PID 27) was terminated by signal 11: Segmentation fault",
            "FATAL:  the database system is in recovery mode",
            "FATAL:  terminating connection due to administrator command",
        ):
            with self.subTest(line):
                self.assertTrue(counted("complaint", "starting", line))
        for line in (
            "FATAL:  the database system is starting up",
            "FATAL:  the database system is not yet accepting connections",
            "LOG:  database system is ready to accept connections",
            "LOG:  database system was not properly shut down; automatic recovery in progress",
        ):
            with self.subTest(line):
                self.assertFalse(counted("complaint", "starting", line))


if __name__ == "__main__":
    unittest.main()
