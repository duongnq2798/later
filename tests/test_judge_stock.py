"""prove/judge.py on the groups stock-*: services as they come must be well 50
days on, and each way in which one is not must fail its group. The samples are
made up from what `later` and the machines say."""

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

NEAR = "the trip ended with NO_PROGRESS: something in this machine wakes it all the time: a timer was less than 10 ms away"
STOPPED = "it ended with code 1: its timer went off last at 2147253 s, 12716 s ago"


def look(uptime, free=430_000, complaints=(), read=True):
    return {"uptime_s": uptime, "free_kib": free, "log_read": read, "complaints": list(complaints)}


def trip(took, code=0, why="", said="3 times asked"):
    return {"code": code, "took_s": took, "told": {"verdict": "", "why": why, "said": said}}


OFF = {"code": 1, "said": "connection refused"}
WELL = {
    "off": OFF,
    "fork": trip(51),
    "at_first": look(82.4, complaints=["[0.1] clocksource: unstable"]),
    "strides": trip(20), "exactly": trip(4),
    "then": {"code": 0, "said": "4 times asked"},
    "at_last": look(4320032.9, 428_000, ["[0.1] clocksource: unstable"]),
    "original": {"code": 0, "said": "3 times asked"},
}
MYSQL = {
    "off": OFF, "fork": trip(14, 3, NEAR), "at_first": look(45.2, read=False), "exactly": trip(60),
    "then": {"code": 0, "said": "2"}, "original": {"code": 0, "said": "1"},
}
OLD = {"off": OFF, "fork": trip(40, 1, STOPPED), "at_first": look(80), "original": {"code": 0, "said": "ok"}}
LIVED = {"before": {"mch_1": [10.0, 100.0]}, "after": {"mch_1": [910.2, 1000.0]}}


def runs(group):
    saws = {"mysql": MYSQL, "fault-old-node": OLD, "originals": LIVED}
    return [{"run": name, "saw": copy.deepcopy(saws.get(name, WELL)), "told": None} for name in judge.RUNS[group][1]]


class Stock(unittest.TestCase):
    def wrong(self, name, group="stock-data", **parts):
        """What is wrong with the group when this run saw something else."""
        seen = runs(group)
        for run in seen:
            if run["run"] == name:
                run["saw"] |= parts
        return judge.verdict(group, seen, 1, "AuthenticAMD", BARS)[1]

    def test_what_is_right_passes(self):
        for group in judge.STOCK:
            figures, wrong = judge.verdict(group, runs(group), 1, "AuthenticAMD", BARS)
            self.assertEqual(wrong, [], group)
            self.assertEqual(set(figures), set(judge.RUNS[group][1]))
        self.assertEqual(figures["vault"]["took_s"], 75)
        self.assertEqual(figures["vault"]["kernel_errors"], 0)
        self.assertAlmostEqual(figures["vault"]["memory_less_mib"], 1.95, 2)

    def test_each_thing_that_can_be_wrong_with_a_service_is_seen(self):
        for words, parts in {
            "redis: later fork ended with 1, and 0 is right: gone": {"fork": trip(51, 1, "gone")},
            "redis: later fork ended with 3, and 0 is right: late": {"fork": trip(51, 3, "late")},
            "redis: later skip ended with 3: ended with BROKEN": {"strides": trip(20, 3, "ended with BROKEN")},
            "redis: later skip ended with 1: it stopped": {"exactly": trip(4, 1, "it stopped")},
            "redis: later skip ended with 124: None": {"exactly": {"code": 124, "took_s": 900, "told": None}},
            "redis: its check ends with 7 at last: refused": {"then": {"code": 7, "said": "refused"}},
            "redis: it had 3 at 25 days and 1 at last, and one more is right": {"then": {"code": 0, "said": "1 times asked"}},
            "redis: it had 3 at 25 days and 3 at last, and one more is right": {"then": {"code": 0, "said": "3 times asked"}},
            "redis: uptime_days is 49.98, under 50": {"at_last": look(4318000)},
            "redis: kernel_errors is 2, at most 0 is right": {"at_last": look(4320033, complaints=["rcu: stall", "BUG: x"])},
            "redis: the machine that was forked does not pass its check any more: refused": {
                "original": {"code": 7, "said": "refused"}
            },
        }.items():
            with self.subTest(words):
                self.assertEqual(self.wrong("redis", **parts), [words])

    def test_what_was_not_seen_proves_nothing(self):
        for words, parts in {
            "redis proves nothing: its kernel's log could not be read": {"at_last": look(4320033, read=False)},
            "redis proves nothing: its check passes where the service was not started: ok": {"off": {"code": 0, "said": "ok"}},
            "redis proves nothing: it does not say how many it has: '3 times asked', 'ok 4'": {
                "then": {"code": 0, "said": "ok 4"}
            },
            "redis proves nothing: later fork ended with 2, and said nothing in JSON": {
                "fork": {"code": 2, "took_s": 1, "told": None}
            },
        }.items():
            with self.subTest(words):
                self.assertEqual(self.wrong("redis", **parts), [words])
        for name in judge.RUNS["stock-data"][1]:
            seen = [run | {"saw": None} if run["run"] == name else run for run in runs("stock-data")]
            self.assertEqual(
                judge.verdict("stock-data", seen, 1, "AuthenticAMD", BARS)[1], [f"{name} proves nothing: nothing was seen of it"]
            )
        # What a run lacks is named, and never taken for a nought.
        for part in WELL:
            seen = runs("stock-web")
            del seen[0]["saw"][part]
            [why] = judge.verdict("stock-web", seen, 1, "AuthenticAMD", BARS)[1]
            self.assertEqual(why, f"nginx proves nothing: its report lacks '{part}'")

    def test_mysql_must_be_said_not_to_get_there_and_why(self):
        [why] = self.wrong("mysql", fork=trip(300))
        self.assertIn("mysql: later fork ended with 0, and 3 is right", why)
        [why] = self.wrong("mysql", fork=trip(14, 3, "it ran out of its time"))
        self.assertIn("mysql: it does not say why it cannot be told", why)
        [why] = self.wrong("mysql", exactly=trip(60, 3, "it ran out of its time"))
        self.assertIn("mysql: later skip ended with 3", why)
        [why] = self.wrong("mysql", then={"code": 1, "said": "gone"})
        self.assertIn("mysql: its check ends with 1 at last", why)

    def test_a_known_fault_that_is_not_seen_fails_the_group(self):
        for fork in (trip(40), trip(40, 1, "it ended with code 1: refused"), trip(40, 3, STOPPED)):
            for group in judge.STOCK:
                [why] = self.wrong("fault-old-node", group, fork=fork)
                self.assertIn("fault-old-node: NOT CAUGHT: timer_stopped_s is 0", why)

    def test_an_original_that_was_stopped_or_ran_apart_is_seen(self):
        [why] = self.wrong("originals", after={"mch_1": [None, 1000.0]})
        self.assertIn("originals: silent is 1", why)
        [why] = self.wrong("originals", after={"mch_1": [800.0, 1000.0]})
        self.assertIn("originals: lives_apart_s is 110", why)

    def test_the_program_makes_the_runs_that_are_judged(self):
        said = (PROVE / "stock").read_text(encoding="utf-8")
        for group, names in judge.STOCK.items():
            [line] = [line for line in said.splitlines() if line.strip().startswith(f"{group}) all=(")]
            self.assertEqual(set(line.partition("(")[2].partition(")")[0].split()), set(names))
            self.assertIn(f"/stock\" \"$1\" {group}\n", (PROVE / group).read_text(encoding="utf-8"))
            for name in names:
                self.assertIn(f"        {name}) image=", said)


if __name__ == "__main__":
    unittest.main()
