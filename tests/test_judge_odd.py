"""prove/judge.py on the group odd: it must pass what is right, and fail what is
wrong by every word, thing left behind, look and clock that it goes by. The
samples are made up from what `later` and virtax say."""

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

USERS = {"mch_1": "plain", "dsk_1": "plain", "net_1": "originals"}
MADE = USERS | {"pnt_9": "later-ab", "dsk_9": "", "net_9": "later-ab", "mch_9": "later-ab-1h"}
THEIRS = MADE | {"pnt_5": "mine", "dsk_5": "theirs", "mch_5": "theirs"}


def said(must, words, text):
    return {"must": must, "words": words, "code": must, "said": text}


def left(before=USERS, made=MADE, after=USERS, removed=0):
    return {"before": before, "made": made, "after": after, "removed": removed}


def told(end, ahead_s):
    return {"end": end, "ahead_ns": ahead_s * 10**9}


def cut_off(asked_s):
    return {
        "from_ns": 0, "asked_s": asked_s,
        "going": [told("GOING", 300), told("GOING", 700)],
        "rest": [
            {"told": told("IDLE", 800), "uptime_s": 850.5, "host_s": 100.25},
            {"told": told("IDLE", 800), "uptime_s": 853.0, "host_s": 102.75},
        ],
    }


PASSED = said(0, r"^\+1h: .*; passed$", "plain (mch_1) is captured; it serves on.\n+1h: reached in 5 s; passed\nthe end")
NO_SH = said(2, "has no sh", "later: the machine's image has no sh, by which later looks at it and asks the check")
CALLED_OFF = said(
    3, "called off before it was done",
    "the point later-ab (pnt_9) is left\nthe network later-ab (net_9) is left\nthe machine later-ab-1h (mch_9) is left\n"
    "`later rm wakes` removes what is left.\nlater: called off before it was done",
)
DAY = 86400
# An original that started at 1,000 s by the date, and a fork of it that is a day ahead.
ORIGINAL, AHEAD = [500, 1500], [500 + DAY - 6, 1500 + DAY - 6]
WENT = json.dumps({
    "verdict": "passed", "reached_in_s": 6.0, "uptime_s": AHEAD[0] - 1.0,
    "date_inside": "1970-01-02T00:24:53Z",
})


def a_way(name, clocks):
    return {"run": name, "saw": said(0, '"verdict": "passed"', "is captured\n" + WENT) | {"span_s": DAY, "clocks": clocks}}


LOOKS = [None, {"fork": AHEAD, "original": ORIGINAL}]
FURTHER = [
    {"fork": [1000 + DAY, 2000 + DAY], "original": [1000, 2000]},
    {"fork": [1500 + 2 * DAY - 6, 2500 + 2 * DAY - 6], "original": [1500, 2500]},
]
FURTHER_SAID = json.dumps({
    "verdict": "passed", "reached_in_s": 6.0, "uptime_s": 1500 + 2 * DAY - 6, "date_inside": "1970-01-03T00:41:34Z",
})
BACK = [None, {"fork": [4000, 1400], "original": [500, 1500]}]
# The uptime of each original, and this host's when it was read.
BEGAN = {"mch_1": [20.5, 100.25], "mch_2": [18, 100.5]}
LIVED = {"mch_1": [320.5, 400.25], "mch_2": [319.5, 402]}

ONE = [
    *({"run": name, "saw": PASSED | left()} for name in judge.LEAVE_NOTHING if name not in (
        "stock", "no-sh", "called-off", "removed", "date-back", "two-cpus")),
    {"run": "stock", "saw": NO_SH | left(made=USERS)},
    {"run": "no-sh", "saw": NO_SH | left(made=USERS)},
    {"run": "called-off", "saw": CALLED_OFF | left() | cut_off(7200)},
    {"run": "killed", "saw": cut_off(DAY)},
    {"run": "date-back", "saw": PASSED | left() | {"clocks": BACK}},
    a_way("ahead", LOOKS),
    {"run": "further", "saw": a_way("further", FURTHER)["saw"] | {"said": FURTHER_SAID}},
    {"run": "theirs", "saw": NO_SH},
    {"run": "removed", "saw": PASSED | left(after=USERS | {k: THEIRS[k] for k in ("pnt_5", "dsk_5", "mch_5")})
        | {"theirs": THEIRS}},
    {"run": "held", "saw": dict(NO_SH)},
    {"run": "originals", "saw": {"before": BEGAN, "after": LIVED}},
    {"run": "fault-originals", "saw": {"before": BEGAN, "after": {"mch_1": [None, 400], "mch_2": [2, 402]}}},
]
TWO = [
    {"run": "two-cpus", "saw": PASSED | left()},
    {
        "run": "broken",
        "saw": {
            "before": {"kept": True, "why": "", "answers": True, "phase": "running"},
            "at_once": {
                "kept": False, "why": "error: the point could not be kept, and never becomes ready", "answers": False, "phase": "running",
            },
            "after": {
                "kept": False, "why": '{"failure":"conflict","phase":"stopped","reason":"the machine cannot do this"}',
                "answers": False, "phase": "stopped",
            },
        },
        "told": {"end": "BROKEN", "why": "KVM refused to move the clock of processor 1, as was ordered"},
    },
]


def judged(name, change=None):
    """What is said of a report in which the run is changed."""
    cpus, runs = (2, TWO) if name in ("two-cpus", "broken") else (1, ONE)
    runs = copy.deepcopy(runs)
    if change:
        change(next(run for run in runs if run["run"] == name))
    return judge.verdict("odd", runs, cpus, "AuthenticAMD", BARS)[1]


class Odd(unittest.TestCase):
    def says(self, name, words, change):
        wrong = judged(name, change)
        self.assertEqual(len(wrong), 1, wrong)
        self.assertRegex(wrong[0], f"^{name}[: ].*{words}")

    def saw(self, name, words, **seen):
        self.says(name, words, lambda run: run["saw"].update(seen))

    def test_what_is_right_passes(self):
        self.assertEqual(judged("ahead"), [])
        self.assertEqual(judged("broken"), [])

    def test_a_run_that_is_missing_proves_nothing(self):
        self.assertIn("ends proves nothing: it is not in the report", judge.verdict("odd", [], 1, None, BARS)[1])
        self.says("ends", "proves nothing: nothing was seen", lambda run: run.update(saw=None))
        self.says("ends", "proves nothing: its report lacks 'code'", lambda run: run["saw"].pop("code"))

    def test_the_exit_code_and_the_words_count(self):
        self.saw("ends", "ended with 3, and 0 is right: .*serves on", code=3)
        self.saw("ends", "does not say", said="+1h: FAILED: it ended with code 1")
        self.saw("theirs", "ended with 0, and 2 is right", code=0)

    def test_what_later_leaves_counts(self):
        self.saw("disk", "later rm leaves later-ab-1h .mch_9.$", after=USERS | {"mch_9": "later-ab-1h"})
        self.saw("disk", "later rm took what is the user's: plain .dsk_1.$", after={"mch_1": "plain", "net_1": "originals"})
        self.saw("disk", "later rm ended with 3", removed=3)
        self.saw("disk", "proves nothing: nothing that later made was seen", made=USERS)
        self.saw("stock", "it refused, and left a nameless one .dsk_9.$", made=USERS | {"dsk_9": ""})

    def test_what_a_user_made_of_a_fork_stays(self):
        self.saw("removed", "took what is the user's: mine .pnt_5.$", after=USERS | {"dsk_5": "theirs", "mch_5": "theirs"})
        self.saw("removed", "proves nothing: the user made nothing", theirs=MADE)

    def test_one_that_was_called_off_names_what_it_leaves(self):
        words = CALLED_OFF["said"].replace("the network later-ab (net_9) is left\n", "").replace("later-ab-1h", "a fork")
        self.saw("called-off", "does not say that it leaves later-ab-1h", said=words)

    def test_a_trip_ends_with_whoever_asked_for_it(self):
        def at(look, end, ahead_s):
            return lambda run: run["saw"]["rest"][look].update(told=told(end, ahead_s))

        def went_on(run):
            at(0, "GOING", 800)(run)
            at(1, "GOING", 1200)(run)

        wrong = judged("killed", went_on)
        self.assertEqual(wrong, [
            "killed: looks_not_idle is 2, at most 0 is right",
            "killed: goes_on_s is 400, at most 0 is right",
        ])
        self.says("killed", "looks_not_idle is 1", at(0, "GOING", 800))
        self.says("killed", "goes_on_s is 1", at(1, "IDLE", 801))
        self.says("killed", "lives_apart_s is 60", lambda run: run["saw"]["rest"][1].update(uptime_s=913))
        self.saw("killed", "proves nothing: it was GOING and then IDLE", going=[told("GOING", 1), told("IDLE", 100)])
        self.saw("killed", "proves nothing: it went on by 1 s only", going=[told("GOING", 1), told("GOING", 2)])
        self.saw("killed", "proves nothing: .*by itself", asked_s=800)
        self.saw("killed", "proves nothing: its vmm did not answer: gone", going=[{"failed": "gone"}, told("GOING", 2)])

    def test_the_clocks_of_the_fork_count(self):
        def at(uptime, date):
            return lambda run: run["saw"]["clocks"][1].update(fork=[uptime, date])

        up, date = AHEAD
        self.says("ahead", "date_apart_s is 60", lambda run: run["saw"]["clocks"][1].update(original=[500, 1560]))
        for wrong in judged("ahead", at(up + 60, date + 60)):
            self.assertRegex(wrong, "way_apart_s is 60|told_uptime_apart_s is 61|told_date_apart_s is 61")
        self.saw("ahead", "way_apart_s is 3600", span_s=DAY + 3600)
        self.saw("ahead", "told_uptime_apart_s is", said=WENT.replace(f'"uptime_s": {up - 1.0}', '"uptime_s": 5'))
        self.saw("ahead", "told_date_apart_s is", said=WENT.replace("1970-01-02", "1970-01-03"))
        self.saw("further", "way_apart_s is 8.64e", clocks=[FURTHER[0], {"fork": FURTHER[1]["fork"], "original": [1500 + DAY, 2500 + DAY]}])

    def test_the_originals_must_live_on(self):
        def after(uptime, host=402):
            return {"before": BEGAN, "after": LIVED | {"mch_2": [uptime, host]}}

        self.saw("originals", "silent is 1, at most 0", **after(None))
        self.saw("originals", "lives_apart_s is 317.5, at most 1", **after(2))
        self.saw("originals", "lives_apart_s is 3600, at most 1", **after(3919.5))
        self.saw("originals", "proves nothing: not every original was seen", before={})
        self.saw("originals", "proves nothing: not every original was seen", before=BEGAN | {"mch_3": [None, 101]})
        self.saw("originals", "proves nothing: its report lacks 'mch_2'", after={"mch_1": LIVED["mch_1"]})
        self.saw("fault-originals", "NOT CAUGHT: silent is 0", after=LIVED | {"mch_2": [2, 402]})
        self.saw("fault-originals", "NOT CAUGHT: lives_apart_s is 0", after=LIVED | {"mch_1": [None, 400]})

    def test_a_date_that_was_set_back_is_seen_by_the_clocks_too(self):
        self.saw("date-back", "NOT CAUGHT: date_apart_s is 0", clocks=[None, {"fork": [4000, 5000], "original": [500, 1500]}])

    def test_a_machine_whose_clocks_were_moved_in_part_must_have_ended(self):
        def at(look, **seen):
            return lambda run: run["saw"][look].update(seen)

        self.says("broken", "NOT CAUGHT: the trip ended as THERE", lambda run: run["told"].update(end="THERE"))
        self.says("broken", "NOT CAUGHT: the trip ended as BROKEN", lambda run: run["told"].update(why="for another reason"))
        self.says("broken", "it is running, and not stopped", at("after", phase="running"))
        self.says("broken", "it answers later on", at("after", answers=True))
        self.says("broken", "it answers right then", at("at_once", answers=True))
        self.says("broken", "a point of it was kept right then", at("at_once", kept=True))
        self.says("broken", "a point of it was kept later on", at("after", kept=True))
        self.says("broken", "not refused for its being stopped: no room", at("after", why="no room"))
        self.says("broken", "proves nothing: .*was kept right then: .*Waiting", at("at_once", why="Waiting for the point pnt_1"))
        self.says("broken", "proves nothing: .*was kept right then: $", at("at_once", why=""))
        self.assertEqual(judged("broken", at("at_once", why='{"phase":"stopped"}')), [])
        self.says("broken", "proves nothing: the machine was not well before", at("before", answers=False))
        self.says("broken", "proves nothing: the machine was not well before", at("before", kept=False))
        self.says("broken", "proves nothing: the order to skip was not answered", lambda run: run.update(told=None))


if __name__ == "__main__":
    unittest.main()
