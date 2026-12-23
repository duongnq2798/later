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


def window(asked=6000, failed=0, p99=(4, 5, 4), clock=(-0.4, 0.3)):
    late = [{"p50": 1.5, "p99": part, "p100": 30} for part in p99]
    return {"asked": asked, "answers": asked - failed, "late_ms": late, "clock_ms": list(clock)}


def copies(count):
    words = [["GOING", 500.0 * second] for second in range(60)]
    seen = {"still": window(), "then": window(p99=(6, 14, 7)), "trips": [words] * count}
    return {"run": f"copies-{count}", "saw": seen}


SHORT = {"asked": 2000, "p99": (4,)}
RUNS = [
    {"run": "captured", "saw": {"then": window(**SHORT, clock=(0, -40))}},
    copies(1),
    copies(2),
    copies(4),
    {"run": "fault-stalled", "saw": {"still": window(), "then": window(asked=2000, p99=(102,))}},
    {"run": "fault-dropped", "saw": {"still": window(), "then": window(**SHORT, failed=1)}},
    {"run": "fault-date", "saw": {"still": window(), "then": window(**SHORT, clock=(-1.2, -1000))}},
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

    def test_every_bar(self):
        self.then("copies-1", "failures is 1, at most 0 is right", failed=1)
        self.then("captured", "failures is 1, at most 0 is right", **SHORT, failed=1)
        self.then("copies-1", "answers is 5400, under 5500", asked=5400)
        self.then("copies-1", "late_p99_more_ms is 11, at most 10", p99=(4, 4, 16))
        self.then("copies-1", "clock_moved_ms is 6.4, at most 5", clock=(0, 6))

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
        served = 0

        async def serve(reader, writer):
            nonlocal served
            served += 1
            await reader.readline()
            if served == 50:
                time.sleep(0.3)
            if served != 10:
                writer.write(b'HTTP/1.1 200 OK\r\n\r\n{"now": %d}' % (time.time() * 1e3 + 5000))
            writer.close()

        async def run():
            server = await asyncio.start_server(serve, "127.0.0.1", 0)
            async with server:
                return await ask.keep_asking("127.0.0.1", server.sockets[0].getsockname()[1], 1)

        answers, failures = asyncio.run(run())
        self.assertEqual((len(answers), sum(failures.values())), (99, 1))
        self.assertGreaterEqual(sum(late > 100 for _, late, _ in answers), 15)
        self.assertAlmostEqual(ask.statistics.median(ahead for _, _, ahead in answers), 5000, delta=200)

    def test_the_figures_are_of_each_part_of_the_time(self):
        self.assertEqual(ask.spread(range(1, 201)), {"p50": 100, "p99": 198, "p100": 200})
        self.assertEqual(ask.each(1, 3, [(0, 7), (99, 9), (200, 5)], 1, max), [9, None, 5])


if __name__ == "__main__":
    unittest.main()
