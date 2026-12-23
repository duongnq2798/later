"""prove/judge.py must pass what is right and fail what is wrong, by every bar
and by every sign it has; and prove/order.py must speak later.proto.

The samples are what machines of two processors said on GitHub's runners when
the skipping was first tried there, but for those marked as made up: nobody
has seen a clock go wrong in that way."""

import copy
import hashlib
import importlib.util
import io
import json
import os
import pathlib
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
PROVE = HERE.parent / "prove"


def program(name):
    found = importlib.util.spec_from_file_location(name, PROVE / f"{name}.py")
    loaded = importlib.util.module_from_spec(found)
    found.loader.exec_module(loaded)
    return loaded


judge, order = program("judge"), program("order")
BARS = json.loads((PROVE / "bars.json").read_text(encoding="utf-8"))
AMD, INTEL = "AuthenticAMD", "GenuineIntel"

# The right run, on an EPYC 9V74, as `ticks` printed it.
TICKS = json.loads("""
{"cpus":2,"timers":1000,"fired":1000,"missed":0,"early":0,"late_1ms_or_more":0,
"late_ns":{"p0":34313,"p50":96272,"p90":114502,"p99":157792,"p100":525711},
"beats":14033,"beats_early":0,"beats_late_1ms_or_more":1,"any_late_10ms_or_more":0,"beat_late_most_ns":1006800,
"wakes":999,"reads":15034,"reads_crossing":10672,"back":{"tsc":[0,0,0],"monotonic":[0,0,0],"raw":[0,0,0],
"realtime":[0,0,0],"boottime":[0,0,0]},"monotonic_ns":3599630456345,"tsc":9345165617590,"realtime_set_by_ns":120,
"late_monotonic":0,"late_realtime":0,"late_boottime":0,"log_apart_ns":-202345}
""")
# Its trip, and the figures of it that have the same name now or a new one.
TOLD = {
    "end": "THERE", "why": "", "ahead_ns": 3610000000000, "gone_ns": 3610000329788, "real_ns": 14590751599,
    "hops": 72243, "stayed": {"awake": 152, "disk": 4, "interrupt": 222, "near": 447},
    "figures": {
        "tsc_khz": 2596146, "looks": 73448, "late": 0, "clock_untied": 0, "clock_tries_most": 1,
        "clock_off_ns_most": 200, "hop_held_ns_p50": 114400, "hop_held_ns_p99": 183600,
        "hop_held_ns_p100": 2715100, "hop_farthest_ns": 502845352, "hops_disk_owed": 0,
    },
}


def ticks(p50=96272, p100=525711, back=None, **seen):
    """What `ticks` saw, where it is not as in the right run."""
    clocks = TICKS["back"] | (back or {})
    return copy.deepcopy(TICKS | seen | {"late_ns": TICKS["late_ns"] | {"p50": p50, "p100": p100}, "back": clocks})


def reads(count, skipped_in, skipped_most, p50, p99, p100):
    return {"disk_reads": count, "skipped_in": skipped_in, "skipped_most": skipped_most, "p50": p50, "p99": p99, "p100": p100}


def told(khz=2596146, untied=0, disk=0, owed=0, **word):
    """The last word of a trip, where it is not as in the right run."""
    figures = TOLD["figures"] | {"tsc_khz": khz, "clock_untied": untied, "hops_disk_owed": owed}
    return copy.deepcopy(TOLD | {"figures": figures, "stayed": TOLD["stayed"] | {"disk": disk}} | word)


def run(name, saw, word):
    return {"run": name, "saw": saw, "told": word}


CLOCKS = [
    run("unskipped", ticks(late_1ms_or_more=4, p50=71532, p100=8864142, beats=95, reads_crossing=554,
        monotonic_ns=24994649779, tsc=64889768748, log_apart_ns=62221), None),
    run("right", TICKS, TOLD),
    run("right-disk", reads(30000, 0, 0, 243116, 321544, 2610077),
        told(disk=10700, hops=69344, gone_ns=850000204516, real_ns=23219685349)),
    run("right-kvm-clock", ticks(p50=96765, p100=223598, beats=4676, reads_crossing=3740,
        monotonic_ns=1199836573955, tsc=3114950936720, log_apart_ns=33045),
        told(hops=26446, gone_ns=1210000223253, real_ns=5380618019)),
    run("right-tscs-apart", ticks(p50=100020, p100=312588, beats=4676, beats_late_1ms_or_more=0, reads_crossing=3724,
        monotonic_ns=1199837929947, tsc=3114954254484, log_apart_ns=-41947),
        told(hops=25917, untied=25917, gone_ns=1210000191427, real_ns=5365736865)),
    run("right-tscs-apart-kvm-clock", ticks(p50=101395, p100=273759, beats=4676, reads_crossing=3738,
        monotonic_ns=1199836582279, tsc=3114950956930, log_apart_ns=35721, realtime_set_by_ns=-581),
        told(hops=26349, untied=26349, gone_ns=1210000285631, real_ns=5452102703)),
    run("fault-overshoot", ticks(late_1ms_or_more=975, p50=20124561, p100=78194881, beats=1168,
        beats_late_1ms_or_more=1139, any_late_10ms_or_more=1783, beat_late_most_ns=96801239, reads_crossing=1200,
        monotonic_ns=299979726795, tsc=733580016563, log_apart_ns=22205),
        told(khz=2445432, hops=5741, gone_ns=310020305836, real_ns=1767041834)),
    run("fault-kvm-clock", ticks(p50=120733, p100=388040, beats=1168, reads_crossing=1206,
        monotonic_ns=299960244245, tsc=733532373094, log_apart_ns=-296932029245),
        told(khz=2445432, hops=9369, gone_ns=310000287777, real_ns=2539400208)),
    run("fault-timers", ticks(timers=200, fired=134, missed=66, late_1ms_or_more=128, p50=18525047765,
        p100=24605381214, beats=56, beats_late_1ms_or_more=56, any_late_10ms_or_more=184,
        beat_late_most_ns=24931322546, reads_crossing=5, monotonic_ns=25670667186, tsc=62775880102,
        log_apart_ns=25814), told(khz=2445432, hops=374, gone_ns=25000277992, real_ns=70193485)),
    # Its disk was passed over at so many looks. The vmm now counts the hops.
    run("fault-disk", reads(6000, 4078, 485121000, 492113, 1083217, 485803345),
        told(khz=2445432, owed=3042, hops=13859, gone_ns=170000298233, real_ns=6237370330)),
    run("fault-last-tsc", ticks(timers=200, fired=200, late_1ms_or_more=98, p50=211661, p100=1195214835, beats=28,
        beats_late_1ms_or_more=14, any_late_10ms_or_more=108, beat_late_most_ns=851249649, reads_crossing=34,
        back={"tsc": [16, 16, 15936209918], "monotonic": [5, 5, 1038920], "raw": [5, 5, 1041044],
              "realtime": [5, 5, 1041074], "boottime": [5, 5, 1041104]},
        monotonic_ns=8061015002, tsc=3378516602, log_apart_ns=1412998),
        told(khz=2445432, hops=4510, untied=4510, gone_ns=9000132705, real_ns=1309230070)),
    run("fault-last-timers", ticks(timers=200, fired=200, late_1ms_or_more=93, p50=214347, p100=4251044402, beats=56,
        beats_late_1ms_or_more=29, any_late_10ms_or_more=120, beat_late_most_ns=4438367090, reads_crossing=80,
        monotonic_ns=16657904391, tsc=40735780963, log_apart_ns=30609),
        told(khz=2445432, hops=2358, gone_ns=25000290205, real_ns=661985623)),
]

# The right run on two processors of a Xeon 8573C: over the bar for late timers.
XEON = run("right", ticks(late_1ms_or_more=12, p50=469148, p100=1954773, beats_late_1ms_or_more=83,
    beat_late_most_ns=2332663, monotonic_ns=3599630875735, tsc=8279143940967, log_apart_ns=-1398735),
    told(khz=2299999, hops=71554, gone_ns=3609999835273, real_ns=32723703618))
# And of an early way of hopping that made timers late, on one processor of a Xeon.
SLOW = run("right", ticks(cpus=1, late_1ms_or_more=922, p50=1228513, p100=4367755, beats=7048,
    beats_late_1ms_or_more=4113, beat_late_most_ns=5616741, reads_crossing=0, monotonic_ns=3599631444400,
    tsc=8279145224451, log_apart_ns=-1499400),
    told(khz=2299999, hops=45026, gone_ns=3609999771811, real_ns=68742543885))

SPEED = [
    run("postgres", {"uptime_s": [21.43, 10822.05], "host_uptime_s": [512.10, 537.93]},
        told(gone_ns=10800000177885, real_ns=25016809962)),
    run("node", {"uptime_s": [9.12, 10809.61], "host_uptime_s": [560.02, 577.40]},
        told(gone_ns=10800000100112, real_ns=16803113005)),
]


def wrong_with(runs, group="clocks", cpus=2, maker=AMD, bars=BARS):
    return judge.verdict(group, runs, cpus, maker, bars)[1]


def but(runs, *changed):
    """The runs with these in place of those of the same names."""
    names = {one["run"]: one for one in changed}
    return [names.get(one["run"], one) for one in runs]


def altered(name, saw=None, word=None, runs=CLOCKS):
    """The runs with one that saw or told something else."""
    [one] = [one for one in runs if one["run"] == name]
    return but(runs, run(name, one["saw"] | (saw or {}), (one["told"] or {}) | (word or {})))


class Clocks(unittest.TestCase):
    def fails(self, runs, *words, **about):
        """That one run is wrong, in these words, and no other."""
        wrong = wrong_with(runs, **about)
        self.assertEqual(len(wrong), 1, wrong)
        for word in words:
            self.assertIn(word, wrong[0])

    def test_what_is_right_passes(self):
        self.assertEqual(wrong_with(CLOCKS), [])

    def test_so_it_does_on_one_processor(self):
        alone = [run(one["run"], one["saw"] | {"cpus": 1, "reads_crossing": 0}, one["told"]) for one in CLOCKS]
        self.assertEqual(wrong_with(alone, cpus=1), [])

    def test_each_bar_has_what_goes_over_it(self):
        """Made up, but for the timers that came late."""
        ms = 1_000_000
        over = {
            "went_back": {"back": TICKS["back"] | {"raw": [1, 0, 40]}},
            "missed": {"missed": 1, "fired": 999},
            "early": {"beats_early": 1},
            "late_share": {"late_1ms_or_more": 11},
            "sleepers_late_share": {"beats_late_1ms_or_more": 141},
            "late_10ms": {"any_late_10ms_or_more": 3},
            "log_apart_share": {"log_apart_ns": -8 * ms},
            "tsc_apart_share": {"tsc": TICKS["tsc"] + 8 * 2596146},
            "date_set_ns": {"realtime_set_by_ns": -2 * ms},
        }
        most = BARS["clocks"]["at most"]
        self.assertEqual(over.keys(), most["ticks"].keys())
        for bar, saw in over.items():
            with self.subTest(bar):
                self.fails(altered("right", saw), f"right: {bar} is ")
        self.assertEqual(list(most["reads"]), ["disk_skipped_share"])
        self.fails(altered("right-disk", {"skipped_in": 1}), "right-disk: disk_skipped_share is 3.333e-05, at most 0")

    def test_what_is_just_within_the_bars_passes(self):
        saw = {"late_1ms_or_more": 10, "beats_late_1ms_or_more": 140, "any_late_10ms_or_more": 2}
        self.assertEqual(wrong_with(altered("right", saw)), [])

    def test_timers_that_came_late_are_seen(self):
        runs = [run(one["run"], one["saw"] | {"cpus": 1}, one["told"]) for one in CLOCKS]
        wrong = wrong_with(but(runs, SLOW), cpus=1)
        self.assertEqual(len(wrong), 2)
        self.assertIn("right: late_share is 0.922", wrong[0])
        self.assertIn("right: sleepers_late_share is 0.5836", wrong[1])

    def test_late_timers_are_only_measured_on_two_processors_of_intel(self):
        self.assertEqual(wrong_with(but(CLOCKS, XEON), maker=INTEL), [])
        self.fails(but(CLOCKS, XEON), "right: late_share is 0.012", maker=AMD)
        figures, _ = judge.verdict("clocks", but(CLOCKS, XEON), 2, INTEL, BARS)
        self.assertEqual(figures["right"]["late_share"], 0.012)
        for saw in ({"early": 1}, {"missed": 1}, {"any_late_10ms_or_more": 3}, {"back": {"tsc": [1, 1, 9]}}):
            runs = but(CLOCKS, run("right", XEON["saw"] | saw, XEON["told"]))
            with self.subTest(saw):
                self.fails(runs, "right: ", maker=INTEL)

    def test_with_four_processors_two_faults_show_less_often(self):
        """See judge.bars_of."""
        four = [run(one["run"], one["saw"] | {"cpus": 4}, one["told"]) for one in CLOCKS]
        for late, caught in ((46, True), (26, True), (24, False), (0, False)):
            runs = altered("fault-last-timers", {"cpus": 4, "timers": 200, "late_1ms_or_more": late, "missed": 0})
            runs = [one if one["run"] == "fault-last-timers" else other for one, other in zip(runs, four)]
            with self.subTest(late):
                wrong = wrong_with(runs, group="clocks-four", cpus=4)
                self.assertEqual(wrong == [], caught, wrong)
        for skipped, caught in ((28, True), (8, True), (7, False), (0, False)):
            runs = altered("fault-disk", {"disk_reads": 7615, "skipped_in": skipped}, {})
            runs = [one if one["run"] == "fault-disk" else other for one, other in zip(runs, four)]
            with self.subTest(skipped=skipped):
                wrong = wrong_with(runs, group="clocks-four", cpus=4)
                self.assertEqual(wrong == [], caught, wrong)
        late = [one if one["run"] != "right" else run("right", one["saw"] | {"late_1ms_or_more": 12}, one["told"]) for one in four]
        self.assertEqual(wrong_with(late, group="clocks-four", cpus=4, maker=INTEL), [])
        self.assertIn("late_share is 0.012", wrong_with(late, group="clocks-four", cpus=4)[0])
        self.assertEqual(judge.bars_of("clocks-four", BARS)["at most"], BARS["clocks"]["at most"])
        self.assertEqual(judge.bars_of("clocks-short", BARS), BARS["clocks"])

    def test_each_fault_that_leaves_no_sign_is_not_caught(self):
        """Each fault's run is given what the right run saw and what its vmm said."""
        signs = BARS["clocks"]["caught when at least"]
        self.assertEqual(sorted(signs), sorted(name for name in judge.ON_TWO if name.startswith("fault-")))
        for name in signs:
            saw = reads(6000, 0, 0, 273886, 431826, 12318572) if name == "fault-disk" else TICKS
            with self.subTest(name):
                wrong = wrong_with(altered(name, saw, {"figures": TOLD["figures"]}))
                self.assertEqual(len(wrong), len(signs[name]))
                self.assertIn(f"{name}: NOT CAUGHT", wrong[0])

    def test_a_fault_is_caught_by_its_own_sign_only(self):
        """What one fault does is no catch of another."""
        seen = {one["run"]: one["saw"] for one in CLOCKS}
        for name, others in {
            "fault-overshoot": "fault-last-timers",
            "fault-kvm-clock": "fault-overshoot",
            "fault-timers": "fault-kvm-clock",
            "fault-last-tsc": "fault-timers",
            "fault-last-timers": "fault-kvm-clock",
        }.items():
            with self.subTest(name):
                self.assertIn(f"{name}: NOT CAUGHT", wrong_with(altered(name, seen[others]))[0])

    def test_a_host_that_stalls_for_a_moment_is_no_catch(self):
        self.fails(altered("fault-last-timers", {"late_1ms_or_more": 49}), "NOT CAUGHT: late_share is 0.245")
        # A disk that is slow for a moment is as slow by the host's clock.
        slow = {"p50": 32 * 10**6, "p99": 90 * 10**6, "p100": 2 * 10**9}
        self.assertEqual(wrong_with(altered("right-disk", slow)), [])
        self.fails(altered("fault-disk", slow | {"skipped_in": 59}), "NOT CAUGHT: disk_skipped_share is 0.009833")
        stalled = altered("fault-disk", {}, told(owed=0))
        self.fails(stalled, "fault-disk: NOT CAUGHT: hops_disk_owed is 0, caught at 1")
        self.assertEqual(wrong_with(altered("fault-disk", {"skipped_in": 60}, told(owed=1))), [])

    def test_a_disk_that_was_hardly_read_proves_nothing(self):
        for name in ("right-disk", "fault-disk"):
            runs = altered(name, {"disk_reads": 99, "skipped_in": 0})
            self.fails(runs, f"{name} proves nothing: the disk was read only 99 times")

    def test_a_run_without_a_trip_proves_nothing(self):
        for name in ("right", "fault-overshoot"):
            for word, why in {
                "nothing was skipped": {"hops": 0},
                "the trip ended as BROKEN: KVM refused": {"end": "BROKEN", "why": "KVM refused"},
                "the trip ended as GOING": {"end": "GOING"},
                "the trip ended as IDLE": {"end": "IDLE"},
                "the trip failed: no such service": {"failed": "no such service"},
            }.items():
                with self.subTest(name, word=word):
                    self.fails(altered(name, word=why), f"{name} proves nothing: ", word)

    def test_a_fault_may_keep_the_trip_from_its_end_and_nothing_else_may(self):
        self.assertEqual(wrong_with(altered("fault-timers", word={"end": "OUT_OF_TIME"})), [])
        self.fails(altered("right", word={"end": "OUT_OF_TIME"}), "right proves nothing: the trip ended as OUT_OF_TIME")

    def test_what_is_missing_is_not_taken_for_a_nought(self):
        for name in TOLD["figures"]:
            figures = {what: value for what, value in TOLD["figures"].items() if what != name}
            with self.subTest(name):
                self.fails(altered("right", word={"figures": figures}), f"proves nothing: the trip does not say {name}")
        self.fails(altered("right", {"log_apart_ns": None}), "proves nothing: the kernel's log clock")
        without = {what: value for what, value in TICKS.items() if what != "missed"}
        self.fails(but(CLOCKS, run("right", without, TOLD)), "proves nothing: its report lacks 'missed'")
        self.fails(altered("right", word=told(khz=0)), "proves nothing: the trip does not say how fast")

    def test_a_program_or_a_trip_that_said_nothing_proves_nothing(self):
        for name in ("unskipped", "right", "fault-disk"):
            with self.subTest(name):
                self.fails(but(CLOCKS, run(name, None, TOLD)), f"{name} proves nothing: the program in the machine")
        self.fails(but(CLOCKS, run("right", TICKS, None)), "right proves nothing: the order to skip was not answered")

    def test_a_machine_that_gave_its_clock_up_proves_nothing(self):
        why = "the machine's clock was tsc and is now kvm-clock"
        self.fails(but(CLOCKS, run("right", {"failed": why}, TOLD)), f"right proves nothing: {why}")

    def test_a_run_that_is_not_there_fails(self):
        for name in judge.ON_TWO:
            with self.subTest(name):
                runs = [one for one in CLOCKS if one["run"] != name]
                self.fails(runs, f"{name} proves nothing: it is not in the report")

    def test_the_run_must_have_been_what_its_name_says(self):
        self.fails(altered("right", {"cpus": 1}), "proves nothing: the machine's processors number 1, not 2")
        self.fails(altered("right", {"reads_crossing": 0}), "proves nothing: the clocks were never read on one")
        self.fails(altered("right-disk", word=told(disk=19)), "proves nothing: the disk was seen owing an answer only 19")
        self.fails(altered("right-tscs-apart", word=told(untied=72242)), "proves nothing: KVM's clock was free")


class Speed(unittest.TestCase):
    """The hops are of real trips and the uptimes made up to go with them."""

    def test_what_is_right_passes(self):
        figures, wrong = judge.verdict("speed", SPEED, 1, AMD, BARS)
        self.assertEqual(wrong, [])
        self.assertEqual({name: round(one["times"]) for name, one in figures.items()}, {"postgres": 418, "node": 621})

    def test_too_slow_fails(self):
        runs = altered("node", {"host_uptime_s": [560.02, 600.02]}, runs=SPEED)
        self.assertEqual(wrong_with(runs, "speed", 1), ["node: times is 270, under 300"])

    def test_a_vmm_that_overstates_its_way_fails(self):
        runs = altered("postgres", word={"gone_ns": 11000000000000}, runs=SPEED)
        [wrong] = wrong_with(runs, "speed", 1)
        self.assertIn("postgres: apart_share is 0.01813", wrong)

    def test_what_did_not_get_there_proves_nothing(self):
        runs = altered("postgres", word={"end": "OUT_OF_TIME"}, runs=SPEED)
        [wrong] = wrong_with(runs, "speed", 1)
        self.assertIn("postgres proves nothing", wrong)
        [wrong] = wrong_with(but(SPEED, run("node", None, TOLD)), "speed", 1)
        self.assertIn("node proves nothing", wrong)


class Rows(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        vmm = self.folder / "virtax-vmm"
        vmm.write_bytes(b"a vmm")
        env = {"VMM": str(vmm), "VIRTAX_VERSION": "0.1.18", "ROUND": "3",
               "GITHUB_SHA": "c0ffee", "GITHUB_RUN_ID": "7", "GITHUB_RUN_ATTEMPT": "2",
               "GITHUB_SERVER_URL": "https://github.com", "GITHUB_REPOSITORY": "some/repo"}
        for patch in (mock.patch.dict(os.environ, env), mock.patch.object(judge, "processor", lambda: (AMD, "EPYC"))):
            patch.start()
            self.addCleanup(patch.stop)

    def said(self, *words):
        """What the program prints as rows, and its exit code."""
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
            code = judge.main([str(word) for word in words])
        return [json.loads(line) for line in out.getvalue().splitlines()], int(code)

    def report(self, runs):
        path = self.folder / "report.jsonl"
        path.write_text("".join(json.dumps(one) + "\n" for one in runs), encoding="utf-8")
        return path

    def left(self, job, text):
        """What a job left for collect."""
        there = self.folder / "found" / f"proof-{job}"
        there.mkdir(parents=True)
        (there / "rows.jsonl").write_text(text, encoding="utf-8")

    def collected(self, groups, rounds, result="success"):
        return self.said("collect", json.dumps(groups), json.dumps(rounds), result, self.folder / "found")

    def test_a_row_says_what_was_proved_and_where(self):
        [row], code = self.said("judge", "clocks", 2, self.report(CLOCKS))
        self.assertEqual(code, 0)
        self.assertEqual(list(row), "group round cpus cpu cores virtax vmm commit bars run at pass why figures".split())
        self.assertEqual((row["group"], row["round"], row["cpus"], row["cpu"]), ("clocks", 3, 2, "EPYC"))
        self.assertEqual((row["virtax"], row["vmm"]), ("0.1.18", hashlib.sha256(b"a vmm").hexdigest()))
        self.assertEqual(row["bars"], hashlib.sha256(json.dumps(BARS["clocks"], sort_keys=True).encode()).hexdigest())
        self.assertEqual((row["commit"], row["run"]), ("c0ffee", "https://github.com/some/repo/actions/runs/7/attempts/2"))
        self.assertEqual((row["pass"], row["why"]), (True, ""))
        self.assertEqual(sorted(row["figures"]), sorted(judge.ON_TWO))

    def test_a_row_does_not_guess_the_release(self):
        with mock.patch.dict(os.environ, {"VIRTAX_VERSION": ""}):
            self.assertIsNone(judge.row("clocks", 1, 1, True, "")["virtax"])
            del os.environ["VIRTAX_VERSION"]
            self.assertIsNone(judge.row("clocks", 1, 1, True, "")["virtax"])

    def test_the_bars_of_another_group_may_change(self):
        kept = {group: judge.bars_kept(group) for group in ("clocks", "clocks-short", "speed", "sped")}
        self.assertEqual(kept["clocks"], kept["clocks-short"])
        self.assertNotEqual(kept["clocks"], judge.bars_kept("clocks-four"))
        self.assertIsNone(kept["sped"])
        changed = BARS | {"speed": BARS["speed"] | {"at least": {"times": 301}}}
        (self.folder / "bars.json").write_text(json.dumps(changed, indent=4), encoding="utf-8")
        with mock.patch.object(judge, "HERE", self.folder):
            self.assertEqual(judge.bars_kept("clocks"), kept["clocks"])
            self.assertNotEqual(judge.bars_kept("speed"), kept["speed"])

    def test_a_group_that_fails_says_why(self):
        [row], code = self.said("judge", "clocks", 2, self.report(altered("right", {"missed": 1})))
        self.assertEqual((code, row["pass"]), (1, False))
        self.assertIn("right: missed is 1", row["why"])

    def test_a_row_names_the_bars_that_were_only_measured(self):
        only = "only measured here: late_share, sleepers_late_share"
        with mock.patch.object(judge, "processor", lambda: (INTEL, "Xeon")):
            [row], code = self.said("judge", "clocks", 2, self.report(but(CLOCKS, XEON)))
            self.assertEqual((code, row["pass"], row["why"]), (0, True, only))
            missed = run("right", XEON["saw"] | {"missed": 1}, XEON["told"])
            [row], code = self.said("judge", "clocks", 2, self.report(but(CLOCKS, missed)))
            self.assertEqual((code, row["pass"]), (1, False))
            self.assertRegex(row["why"], f"^right: missed is 1, .*; {only}$")

    def test_every_group_and_round_that_was_asked_for_has_a_row(self):
        good, _ = self.said("judge", "clocks", 2, self.report(CLOCKS))
        self.left("clocks+speed-3", json.dumps(good[0]) + "\n")
        rows, code = self.collected(["clocks+speed"], [3, 4], "failure")
        self.assertEqual(code, 1)
        self.assertEqual(
            [(row["group"], row["round"], row["cpus"], row["pass"]) for row in rows],
            [("clocks", 3, 1, False), ("clocks", 3, 2, True), ("clocks", 4, 1, False), ("clocks", 4, 2, False),
             ("speed", 3, 1, False), ("speed", 4, 1, False)],
        )
        self.assertEqual({row["why"] for row in rows if not row["pass"]}, {"no verdict: failure"})
        self.assertEqual({(row["virtax"], row["vmm"]) for row in rows}, {("0.1.18", good[0]["vmm"])})

    def test_no_job_left_anything(self):
        rows, code = self.collected(["speed"], [1], "cancelled")
        self.assertEqual((len(rows), code, rows[0]["why"]), (1, 1, "no verdict: cancelled"))

    def test_what_one_job_spoils_is_not_lost_to_the_others(self):
        good, _ = self.said("judge", "speed", 1, self.report(SPEED))
        self.left("speed-3", json.dumps(good[0]) + "\n")
        self.left("speed-4", json.dumps(good[0])[:40])
        rows, code = self.collected(["speed", "sped"], [3, 4], "failure")
        self.assertEqual(code, 1)
        self.assertEqual(rows[0], good[0])
        self.assertEqual(
            [(row["group"], row["round"], row["pass"], row["why"]) for row in rows[1:]],
            [("speed", 4, False, "no verdict: failure"), ("sped", 3, False, "no verdict: no group is called sped"),
             ("sped", 4, False, "no verdict: no group is called sped")],
        )

    def test_rounds_may_be_given_as_strings(self):
        good, _ = self.said("judge", "speed", 1, self.report(SPEED))
        self.left("speed-3", json.dumps(good[0]) + "\n")
        self.assertEqual(self.collected(["speed"], ["3"]), (good, 0))

    def test_a_group_that_was_not_to_run_does_not_count(self):
        rows, code = self.said("skip", "clocks+speed", 2, "not a processor of GenuineIntel")
        self.assertEqual(code, 0)
        self.assertEqual([(row["group"], row["cpus"], row["pass"]) for row in rows],
                         [("clocks", 1, None), ("clocks", 2, None), ("speed", 1, None)])
        self.assertEqual({row["why"] for row in rows}, {"skipped: not a processor of GenuineIntel"})

    def test_a_group_that_was_skipped_in_every_round_fails(self):
        """In one round of two it may be."""
        skipped, _ = self.said("skip", "speed", 2, "not a processor of GenuineIntel")
        self.left("speed-2", json.dumps(skipped[0]) + "\n")
        self.assertEqual(self.collected(["speed"], [2]), (skipped, 1))
        good, _ = self.said("judge", "speed", 1, self.report(SPEED))
        self.left("speed-3", json.dumps(good[0]) + "\n")
        self.assertEqual(self.collected(["speed"], [2, 3]), (skipped + good, 0))


class Order(unittest.TestCase):
    WIRE = json.loads((HERE / "wire.json").read_text(encoding="utf-8"))

    def test_an_order_is_the_bytes_that_protobuf_makes(self):
        for case in self.WIRE["SkipRequest"]:
            with self.subTest(case["name"]):
                self.assertEqual(order.encode(case["fields"]).hex(), case["hex"])

    def test_an_answer_is_read_as_protobuf_reads_it(self):
        nothing = order.decode(b"")
        self.assertEqual(nothing["end"], 0)
        for case in self.WIRE["Skipping"]:
            with self.subTest(case["name"]):
                self.assertEqual(order.decode(bytes.fromhex(case["hex"])), nothing | case["fields"])

    def test_an_answer_cut_short_is_not_read(self):
        whole = bytes.fromhex(self.WIRE["Skipping"][-1]["hex"])
        with self.assertRaises(ValueError):
            order.decode(whole[:-1])

    def answers(self, script, limit=300, span_ns=5):
        """What an order gives when `vx` is this Python script."""
        started = order.subprocess.Popen

        def instead(_words, **how):
            return started([order.sys.executable, "-c", script], **how)

        with mock.patch.object(order.subprocess, "Popen", instead):
            return list(order.order("mch", {"span_ns": span_ns, "within_ms": 1000}, limit))

    # Says what it was asked, and then two answers: GOING, and one that is filled in.
    VX = (
        "import base64, json, sys\n"
        "asked = sys.stdin.buffer.read()\n"
        "assert asked.hex() == '080518e807', asked.hex()\n"
        "for hex in ('0802', '%s'): print(json.dumps({'bytes': base64.b64encode(bytes.fromhex(hex)).decode()}))\n"
    )

    def test_the_last_word_is_the_trip_s_end(self):
        self.assertEqual([told["end"] for told in self.answers(self.VX % "0803")], ["GOING", "THERE"])

    def test_answers_that_end_on_the_way_are_a_failure(self):
        self.assertEqual(self.answers(self.VX % "0802")[-1], {"failed": "the answers ended before the trip did"})
        self.assertEqual(self.answers("pass"), [{"failed": "the answers ended before the trip did"}])

    def test_who_only_asks_may_hear_of_another_s_trip(self):
        going = "print('{\"bytes\": \"CAI=\"}')"
        self.assertEqual([told["end"] for told in self.answers(going, span_ns=0)], ["GOING"])

    def test_a_call_that_nothing_answers_is_given_up(self):
        self.assertEqual(self.answers("import time; time.sleep(600)", 0.5), [{"failed": "no last word within 0.5 s"}])

    def test_a_refusal_says_why(self):
        refused = "import sys; sys.stderr.write('no such guest service'); sys.exit(3)"
        self.assertEqual(self.answers(refused), [{"failed": "no such guest service"}])


if __name__ == "__main__":
    unittest.main()
