"""prove/judge.py on the group serving: it must pass what is right, and fail what
is wrong by every bar and sign it has; and prove/ask.py must count and time by its
schedule. The samples are made up."""

import asyncio
import copy
import importlib.util
import json
import pathlib
import time
import unittest

PROVE = pathlib.Path(__file__).resolve().parent.parent / "prove"


def program(name):
    found = importlib.util.spec_from_file_location(name, PROVE / f"{name}.py")
    loaded = importlib.util.module_from_spec(found)
    found.loader.exec_module(loaded)
    return loaded


judge, ask = program("judge"), program("ask")
BARS = json.loads((PROVE / "bars.json").read_text(encoding="utf-8"))


# A clock that gains 0.4 ms in 10 s, as is seen, and goes on so in a window that
# begins 70 s later.
STILL, THEN = (0, 0.4, 0.8, 1.2, 1.6, 2), (2.8, 3.2, 3.6, 4, 4.4, 4.8)


def window(asked=6000, failed=0, p99=(4, 5, 4), clock=THEN, began_s=170):
    late = [{"p50": 1.5, "p99": part, "p100": 30} for part in p99]
    return {"began_s": began_s, "asked": asked, "answers": asked - failed, "late_ms": late, "clock_ms": list(clock)}


def still():
    return window(clock=STILL, began_s=100)


def copies(count):
    words = [["GOING", 500.0 * second] for second in range(60)]
    seen = {"still": still(), "then": window(p99=(6, 14, 7)), "trips": [words] * count}
    return {"run": f"copies-{count}", "saw": seen}


SHORT = {"asked": 2000, "p99": (4,), "clock": THEN[:2]}
RUNS = [
    {"run": "captured", "saw": {"then": window(**SHORT | {"clock": (0, -40)})}},
    copies(1),
    copies(2),
    copies(4),
    {"run": "fault-stalled", "saw": {"still": still(), "then": window(**SHORT | {"p99": (102,)})}},
    {"run": "fault-dropped", "saw": {"still": still(), "then": window(**SHORT, failed=1)}},
    {"run": "fault-date", "saw": {"still": still(), "then": window(**SHORT | {"clock": (3, -1000)})}},
]


def judged(name=None, change=None, cores=4):
    runs = copy.deepcopy(RUNS)
    for run in runs:
        if run["run"] == name:
            change(run["saw"])
    return judge.verdict("serving", runs, 1, "AuthenticAMD", BARS, cores)[1]


class Serving(unittest.TestCase):
    def says(self, name, words, change):
        wrong = judged(name, change)
        self.assertEqual(len(wrong), 1, wrong)
        self.assertRegex(wrong[0], f"^{name}[: ].*{words}")

    def then(self, name, words, **seen):
        self.says(name, words, lambda saw: saw.update(then=window(**seen)))

    def test_what_is_right_passes(self):
        self.assertEqual(judged(), [])
        drift, moved = judge.strayed(still(), window())
        self.assertAlmostEqual(drift, 40)
        self.assertAlmostEqual(moved, 0)

    def test_every_bar(self):
        self.then("copies-1", "failures is 1, at most 0 is right", failed=1)
        self.then("captured", "failures is 1, at most 0 is right", **SHORT, failed=1)
        self.then("copies-1", "answers is 5400, under 5500", asked=5400)
        self.then("copies-1", "late_p99_more_ms is 12, at most 10", p99=(4, 4, 16))
        self.then("copies-1", "clock_moved_ms is 6, at most 5", clock=[ms + 6 for ms in THEN])
        self.then("copies-1", "clock_moved_ms is 5.2, at most 5", clock=[*THEN[:5], -0.4])

    def test_what_was_wrong_before_the_copies_were_skipped_hides_nothing(self):
        def noisy(saw):
            saw.update(still=window(clock=STILL, began_s=100, p99=(3, 60, 3)), then=window(p99=(65, 65, 65)))

        def fast(saw):
            """A clock that gains 1 ms a second, all the time."""
            saw["still"]["clock_ms"] = [10 * part for part in range(6)]
            saw["then"]["clock_ms"] = [70 + 10 * part for part in range(6)]

        def slow(saw):
            for part in ("still", "then"):
                saw[part]["clock_ms"] = [-ms for ms in saw[part]["clock_ms"]]

        self.says("copies-1", "late_p99_more_ms is 62, at most 10", noisy)
        self.says("copies-1", "clock_drift_ppm is 1000, at most 100", fast)
        self.says("copies-1", "clock_drift_ppm is 1000, at most 100", lambda saw: (fast(saw), slow(saw)))

    def test_every_sign(self):
        self.then("fault-stalled", "NOT CAUGHT: late_p99_more_ms", **SHORT)
        self.then("fault-dropped", "NOT CAUGHT: failures", **SHORT)
        self.then("fault-date", "NOT CAUGHT: clock_moved_ms", **SHORT)

    def test_copies_that_were_not_skipped_all_through_prove_nothing(self):
        def words(change):
            return lambda saw: change(saw["trips"][0])

        proves_nothing = "proves nothing: .*"
        self.says("copies-2", proves_nothing + "1 copies were skipped, and not 2", lambda saw: saw["trips"].pop())
        self.says("copies-1", proves_nothing + "over before .*: THERE", words(lambda trip: trip.append(["THERE", 1e6])))
        self.says("copies-1", proves_nothing + "said only 20 words", words(lambda trip: trip.__delitem__(slice(20, None))))
        self.says("copies-1", proves_nothing + "went on by 0 s only", words(lambda trip: trip.insert(30, trip[30])))

    def test_a_time_without_an_answer_proves_nothing(self):
        self.says("copies-1", "proves nothing: for a while nobody", lambda saw: saw["then"]["late_ms"].append(None))
        self.says("copies-1", "proves nothing: for a while nobody", lambda saw: saw["still"]["clock_ms"].append(None))
        self.says("copies-1", "proves nothing: its report lacks 'trips'", lambda saw: saw.pop("trips"))

    def test_a_host_of_two_cores_is_judged_by_one_copy(self):
        runs = [run for run in RUNS if run["run"] not in ("copies-2", "copies-4")]
        self.assertEqual(judge.verdict("serving", runs, 1, None, BARS, cores=2)[1], [])
        self.assertEqual(len(judge.verdict("serving", runs, 1, None, BARS, cores=4)[1]), 2)
        self.assertEqual(judge.due("serving", 1, 2)[1:3], ["copies-1", "fault-stalled"])


class Ask(unittest.TestCase):
    def test_who_stands_still_is_late_for_all_that_was_asked_meanwhile(self):
        """A service that drops its 10th request, and stands still for 0.3 s at its 50th."""
        numbers = iter(range(1, 101))

        async def serve(reader, writer):
            number = next(numbers)
            await reader.readuntil(b"\r\n\r\n")
            if number == 50:
                time.sleep(0.3)
            if number != 10:
                writer.write(b'HTTP/1.1 200 OK\r\n\r\n{"now": %d}' % (time.perf_counter() * 1e3 + 5000))
            writer.close()

        # A clock that nobody sets, as Windows has no raw one.
        self.addCleanup(setattr, ask, "raw_ms", ask.raw_ms)
        ask.raw_ms = lambda: time.perf_counter() * 1e3

        async def run():
            server = await asyncio.start_server(serve, "127.0.0.1", 0)
            async with server:
                return await ask.keep_asking("127.0.0.1", server.sockets[0].getsockname()[1], 1)

        _, answers, failures = asyncio.run(run())
        self.assertEqual((len(answers), sum(failures.values())), (99, 1), failures)
        self.assertGreaterEqual(sum(late > 100 for _, late, _ in answers), 15)
        self.assertAlmostEqual(ask.statistics.median(ahead for _, _, ahead in answers), 5000, delta=200)

    def test_the_figures_are_of_each_part_of_the_time(self):
        self.assertEqual(ask.spread(range(1, 201)), {"p50": 100, "p99": 198, "p100": 200})
        self.assertEqual(ask.each(1, 3, [(0, 7), (99, 9), (200, 5)], 1, max), [9, None, 5])


if __name__ == "__main__":
    unittest.main()
