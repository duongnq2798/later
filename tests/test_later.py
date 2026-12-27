#!/usr/bin/env python3
"""Tests of `later`: each runs the command itself, as a program, against the
fake vx, and looks at what it printed, at how it ended, and at what is then in
the fake's cluster. Many run at a time, since they mostly wait for programs."""
import calendar
import collections
import concurrent.futures
import importlib.machinery
import importlib.util
import itertools
import json
import math
import os
import random
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
LATER = str(HERE.parent / "later")
sys.dont_write_bytecode = True


def loaded():
    loader = importlib.machinery.SourceFileLoader("later", LATER)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("later", loader))
    loader.exec_module(module)
    return module


later = loaded()

S = 1_000_000_000
DAY = 86400
AT_ONCE = 16
# How long a run of `later` may take at the very most.
PATIENCE = 900
ASK = "wget -qO- localhost:8080/health"
SILENT = "timer silent for 5 s"
HOW = "24d19h12m in steps of 400 s (timers on the way fire late), the last 2h exactly"
# How many seconds `later` waits in these tests. A test of a limit makes that
# one short; the others are long, so that a busy host changes no verdict.
LIMITS = {"answer": 300, "word": 300, "point": 300, "start": 300, "soon": 1, "over": 300}


class Ran:
    def __init__(self, code, out, err):
        self.code = code
        self.out, self.err = (text.decode().replace("\r\n", "\n") for text in (out, err))

    @property
    def rows(self):
        return [json.loads(line) for line in self.out.splitlines()]

    def __str__(self):
        return f"exit {self.code}\n{self.out}{self.err}"


class Case(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.cluster, self.scenario = self.folder / "cluster.json", self.folder / "scenario.json"
        self.play()

    def play(self, still=True, **scenario):
        self.scenario.write_text(json.dumps({"still": still, **scenario}), encoding="utf-8")

    def named(self):
        return {"LATER_FAKE_CLUSTER": str(self.cluster), "LATER_FAKE_SCENARIO": str(self.scenario)}

    def start(self, *words, program=(LATER,), limits=None, **more):
        environment = os.environ | self.named() | {
            "LATER_VX": str(HERE / "fake_vx.py"),
            "LATER_LIMITS": json.dumps(LIMITS | (limits or {})),
            "PYTHONUTF8": "1",
            **more,
        }
        pipes = dict.fromkeys(("stdout", "stderr"), subprocess.PIPE)
        # In a group of its own, to which a signal can be sent as a terminal does.
        words = [sys.executable, *program, *words]
        running = subprocess.Popen(
            words, env=environment, stdin=subprocess.DEVNULL, start_new_session=True, **pipes
        )
        self.addCleanup(running.__exit__, None, None, None)
        self.addCleanup(running.kill)
        return running

    def later(self, *words, **more):
        running = self.start(*words, **more)
        out, err = running.communicate(timeout=PATIENCE)
        return Ran(running.returncode, out, err)

    def fork(self, *words, to="1h", ask=ASK, within="5m", **more):
        """`later fork web --json`, with a check unless ask is None."""
        check = ("--ask", ask, "--ask-within", within) if ask else ()
        return self.later("fork", "web", "--to", to, *check, *words, "--json", **more)

    def verdict(self, code, verdict, why="", **more):
        """Has one fork go its way, and compares the exit code, the verdict and its reason."""
        ran = self.fork(**more)
        self.assertEqual(ran.code, code, ran)
        [row] = ran.rows
        self.assertEqual(row["verdict"], verdict, ran)
        self.assertIn(why, row["why"], ran)
        ran.row = row
        return ran

    def there(self):
        return json.loads(self.cluster.read_text(encoding="utf-8"))

    def commands(self, *begin):
        """The words of each command that began so, in the order they began."""
        log = [entry["words"] for entry in self.there()["log"]]
        return [words for words in log if words[: len(begin)] == list(begin)]

    def assertNothingLeft(self):
        cluster = self.there()
        for kind, names in (("machines", ["web"]), ("points", []), ("networks", ["lab"])):
            self.assertEqual([thing["name"] for thing in cluster[kind].values()], names)
        self.assertFalse([disk["name"] for disk in cluster["disks"].values() if not disk["name"].startswith("web-")])

    def assertNamed(self, err, number):
        """That stderr names so many things that are left, and how to remove them."""
        lines = err.splitlines()
        left = [line for line in lines if re.fullmatch(r"the \w+ later-\S+ \(\w{3}_\w+\) is left", line)]
        self.assertEqual(len(left), number, err)
        self.assertIn("`later rm web` removes what is left.", lines)

    def refused(self, *words, why, **more):
        ran = self.later(*words, **more)
        self.assertEqual((ran.code, ran.out), (2, ""), ran)
        self.assertIn(why, ran.err)
        return ran


def fate(**keys):
    """How things go for the forks, whose machine is up for 60 s when they are made."""
    return {"machines": {"later-*": keys}}


# In a fork that has gone an hour ahead.
AFTER = {"from": 3600}
NO_MEMORY = "Cannot allocate memory (os error 12)"
# What nobody can tell from the host ending the vmm.
STOPPED = "the fork stopped: its service ended, or somebody or the host stopped it, and virtax does not say which"


class Words(unittest.TestCase):
    def test_spans(self):
        right = {"90s": 90, "1h": 3600, "1.5h": 5400, "24d21h12m": 2149920, "60d": 60 * DAY, "0.5s": 0.5}
        for word, seconds in right.items():
            with self.subTest(word):
                self.assertEqual(later.span(word), seconds * S)
        for word in ("", "0s", "0d0h", "90", "h", "1h30", "-1h", "1w", "1 h", "1.h", "60d1s", "61d", "nan"):
            with self.subTest(word), self.assertRaises(later.WrongWord):
                later.span(word)

    def test_a_span_is_said_as_it_can_be_given(self):
        for word in ("1s", "1h30m", "24d21h12m", "60d", "1m0.000000001s", "2h0.25s"):
            with self.subTest(word):
                self.assertEqual(later.spoken(later.span(word)), word)
        self.assertEqual(later.spoken(later.span("90m")), "1h30m")

    def wire(self, name):
        return json.loads((HERE / "wire.json").read_text(encoding="utf-8"))[name]

    def test_an_order_has_the_bytes_that_googles_library_gives_it(self):
        for case in self.wire("SkipRequest"):
            with self.subTest(case["name"]):
                asked = later.SkipRequest(**{"within_ms": 0} | case["fields"])
                self.assertEqual(later.encode(asked).hex(), case["hex"])
        # vx sends nothing at all when there is no byte, as in an order that only asks.
        self.assertTrue(later.encode(later.SkipRequest()))

    def test_what_the_vmm_says_is_read(self):
        for case in self.wire("Skipping"):
            with self.subTest(case["name"]):
                fields = case["fields"]
                told = later.decode(bytes.fromhex(case["hex"]))
                self.assertEqual(told, (later.ENDS[fields["end"]], fields.get("why", ""), fields.get("gone_ns", 0)))

    def test_what_the_vmm_may_say_some_day(self):
        self.assertEqual(later.decode(b""), ("", "", 0))
        self.assertEqual(later.decode(bytes.fromhex("082a")), ("end 42", "", 0))
        # An entry of a map with no value, and fields 9 and 10, which there are none of.
        self.assertEqual(later.decode(bytes.fromhex("0803" "3a060a046469736b" "4805" "520161")), ("THERE", "", 0))
        for cut in ("08", "0880", "09"):
            with self.subTest(cut), self.assertRaises((ValueError, LookupError)):
                later.decode(bytes.fromhex(cut))

    def test_how_many_forks_go_at_once(self):
        for there, cpus, forks in ((2, 1, 1), (4, 1, 1), (5, 1, 2), (8, 1, 3), (8, 2, 2), (1, 4, 1)):
            with self.subTest(there=there, cpus=cpus):
                machine = {"on": "worker-0", "shape": {"cpus": cpus}}
                members = [{"name": "worker-0", "cpus": there}, {"name": "ingress-0", "cpus": 64}]
                self.assertEqual(later.at_once(machine, members), forks)

    def test_what_a_pool_has_for_the_disks_that_are_there(self):
        """What another worker was handed is no room for this one's machines."""
        gib = 1 << 30
        pool = {"reserve": 64 * gib, "volumes": [
            {"size": 512 * gib, "handed": 192 * gib, "used": 40 * gib, "by": [
                {"node": "worker-0", "handed": 128 * gib, "used": 30 * gib},
                {"node": "worker-1", "handed": 64 * gib, "used": 10 * gib},
            ]},
            # Of nothing used, nothing is said.
            {"size": 100 * gib, "by": []},
        ]}
        self.assertEqual(later.free_in(pool, "worker-0"), (512 - 64 - 30 + 100 - 64) * gib)
        self.assertEqual(later.free_in(pool, "worker-1"), (512 - 128 - 10 + 100 - 64) * gib)
        self.assertEqual(later.free_in(pool, None), (512 - 192 + 100 - 64) * gib)

    def test_the_exit_code_of_many_forks(self):
        for verdicts, code in (
            ([True, True], 0), ([True, None], 3), ([None, None], 3), ([None, False], 1), ([True, False], 1),
            # A fork that is missing has not passed.
            ([True], 3), ([], 3),
        ):
            with self.subTest(verdicts):
                outcomes = [later.Outcome("1h", True, "", passed=passed) for passed in verdicts]
                self.assertEqual(later.exit_code(outcomes, 2), code)

    def test_words_that_are_refused(self):
        for words, why in (
            (("fork", "web", "--to", "soon"), "'soon' is not a span of time, such as 90s, 1.5h or 24d21h12m"),
            (("fork", "web", "--to", "1h,"), "'' is not a span of time"),
            (("fork", "web", "--to", "0s"), "'0s' is not a time ahead: give more than 0 and at most 60d"),
            (("fork", "web", "--to", "61d"), "'61d' is not a time ahead: give more than 0 and at most 60d"),
            (("fork", "web", "--to", "9" * 400 + "d"), "is not a span of time"),
            (("fork", "web", "--to", "1h,60m"), "1h is given twice"),
            (("fork", "web", "--to", "24d", "--to", "1h"), "--to is given twice"),
            (("fork", "web", "--to", "1h", "--ask", "a", "--ask", "b"), "--ask is given twice"),
            # The first says what would hold without it.
            (("fork", "web", "--to", "1h", "--ask-within=30s", "--ask-within=9s"), "--ask-within is given twice"),
            (("skip", "later-1", "--for", "1h", "--for", "2h"), "--for is given twice"),
            (("fork", "web"), "--to"),
            (("fork", "web", "--to", "1h", "--ask", " "), "there is nothing in it to ask"),
            (("fork", "web", "--to", "1h", "--ask-within", "1.5s"), "'1.5s' is not a number of whole seconds"),
            (("fork", "web", "--to", "1h", "--at-once", "0"), "'0' is not a number of forks, 1 or more"),
            (("skip", "later-1", "--for", "1h", "--steps", "401s"), "a step is at most 400 s"),
        ):
            with self.subTest(words):
                ran = subprocess.run([sys.executable, LATER, *words], capture_output=True)
                self.assertEqual((ran.returncode, ran.stdout), (2, b""))
                self.assertIn(why, " ".join(ran.stderr.decode().split()))


class Refusals(Case):
    """Exit 2, and nothing is left behind."""

    def test_no_such_machine(self):
        self.refused("fork", "db", "--to", "1h", why="no machine has the id or the name db")
        self.assertNothingLeft()

    def test_two_machines_of_one_name(self):
        self.play(originals=[{"name": "web"}, {"name": "web"}])
        ran = self.refused("fork", "web", "--to", "1h", why="2 machines have the name web")
        for id in self.there()["machines"]:
            self.assertIn(id, ran.err)
        self.assertEqual(self.commands("machine", "capture"), [])

    def test_a_machine_that_does_not_run(self):
        for phase in ("stopped", "hibernated", "paused"):
            with self.subTest(phase):
                self.cluster.unlink(missing_ok=True)
                self.play(originals=[{"phase": phase}])
                self.refused("fork", "web", "--to", "1h", why=f"web is {phase}")
                self.assertNothingLeft()

    def test_a_machine_that_is_about_to_stop(self):
        self.refused("fork", "db", "--to", "1h", why="no machine")
        cluster = self.there()
        [web] = cluster["machines"].values()
        web["wanted"] = "stopped"
        self.cluster.write_text(json.dumps(cluster), encoding="utf-8")
        self.refused("fork", "web", "--to", "1h", why="web is running and is to be stopped")
        self.assertNothingLeft()

    def test_machines_whose_time_cannot_be_skipped(self):
        for key, value, why in (("architecture", "arm64", "an arm64 machine"), ("kind", "efi", "its own firmware")):
            with self.subTest(value):
                self.cluster.unlink(missing_ok=True)
                self.play(originals=[{key: value}])
                self.refused("fork", "web", "--to", "1h", why=why)
                self.assertNothingLeft()

    def test_a_machine_on_the_stock_vmm(self):
        self.play(**fate(patched=False))
        ran = self.fork()
        self.assertEqual((ran.code, ran.out), (2, ""), ran)
        self.assertIn("not on the patched vmm", ran.err)
        self.assertNothingLeft()

    def test_what_the_vmm_itself_refuses(self):
        why = "the host's clock is not run by the TSC"
        self.play(commands=[{"words": "machine call *", "refuse": {"failure": "conflict", "reason": why}}])
        ran = self.fork(to="1h,2h")
        self.assertEqual((ran.code, ran.out), (2, ""), ran)
        self.assertIn(why, ran.err)
        self.assertNothingLeft()

    def test_an_image_without_sh(self):
        self.play(**fate(lacks=["sh"]))
        for ask in (None, ASK):
            with self.subTest(ask):
                ran = self.fork(ask=ask)
                self.assertEqual((ran.code, ran.out), (2, ""), ran)
                self.assertIn("has no sh", ran.err)
                self.assertNothingLeft()

    def test_init_has_no_memory_left_for_sh(self):
        """It begins to say so with the same words, and that is no word on the image."""
        self.play(**fate(check=[{"looks": True, "unbegun": NO_MEMORY}]))
        self.verdict(3, "unproven", f"the machine does not answer: init cannot run sh: {NO_MEMORY}")

    def test_no_vx(self):
        self.refused("fork", "web", "--to", "1h", why="there is no program no-such-vx here", LATER_VX="no-such-vx")

    def test_a_refusal_that_cannot_be_tidied_up_is_no_refusal(self):
        self.play(**fate(patched=False), commands=[
            {"words": "disk remove *", "refuse": {"failure": "unavailable", "reason": "no leader"}},
        ])
        ran = self.fork()
        self.assertEqual(ran.code, 3, ran)
        self.assertRegex(ran.err, r"the disk later-\w{8}-1h-boot \(dsk_\w+\) stays: no leader")
        self.assertIn("`later rm web`", ran.err)

    def test_a_refusal_after_a_fork_got_there(self):
        """The first fork's verdict is kept, and with it what was made."""
        busy = {"failure": "conflict", "reason": "not now"}
        self.play(commands=[{"words": "machine call *", "times": 1}, {"words": "machine call *", "refuse": busy}])
        ran = self.fork(to="1h,2h")
        self.assertEqual(ran.code, 3, ran)
        self.assertEqual([row["verdict"] for row in ran.rows], ["passed", "unproven"])
        self.assertIn("not now", ran.rows[1]["why"])
        self.assertEqual(len(self.there()["machines"]), 3)


class Forks(Case):
    """How a fork is made, and that it is well on day 0."""

    def test_a_fork_has_all_that_its_machine_has_and_is_alone(self):
        self.play(originals=[{
            "blocks": {"data": "/data", "raw": None}, "nets": ["main", "other"],
            "labels": {"team": "red"}, "tags": ["prod"],
        }])
        ran = self.fork(ask=None)
        self.assertEqual(ran.code, 0, ran)
        cluster, [row] = self.there(), ran.rows
        fork = cluster["machines"][row["fork"]]
        [web] = [machine for machine in cluster["machines"].values() if machine["name"] == "web"]
        [network] = [network for network in cluster["networks"].values() if network["name"] != "lab"]
        blocks = {one["name"]: one for one in fork["shape"]["devices"] if one["kind"] == "block"}
        nets = {one["name"]: one for one in fork["shape"]["devices"] if one["kind"] == "net"}
        places = {name: block.get("mountAt") for name, block in blocks.items()}
        self.assertEqual(places, {"boot": None, "data": "/data", "raw": None})
        own = {one.get("disk") for one in web["shape"]["devices"]}
        self.assertFalse(own & {one["disk"] for one in blocks.values()})
        self.assertEqual({name: (net["network"], net["egress"]) for name, net in nets.items()},
                         {"main": (network["id"], False), "other": (network["id"], False)})
        # Nothing that later makes is taken for the user's own.
        [point] = cluster["points"].values()
        made = [fork, network, point, *(cluster["disks"][one["disk"]] for one in blocks.values())]
        for thing in made:
            run = row["name"].split("-")[1]
            self.assertTrue(thing["name"].startswith(f"later-{run}-"), thing["name"])
            self.assertEqual(sorted(thing["labels"]), ["later.name", "later.of", "later.run"])
            self.assertEqual((thing["labels"]["later.of"], thing["labels"]["later.run"]), (web["id"], run))
            self.assertEqual(thing["tags"], ["later"])
        self.assertEqual((web["phase"], web["labels"], web["tags"]), ("running", {"team": "red"}, ["prod"]))

    def test_forks_do_not_meet(self):
        ran = self.fork(to="1h,2h", ask=None)
        self.assertEqual(ran.code, 0, ran)
        machines = self.there()["machines"]
        networks = [machines[row["fork"]]["shape"]["devices"][1]["network"] for row in ran.rows]
        self.assertEqual(len(set(networks)), 2)

    def test_a_machine_without_a_net_card(self):
        """The vmm cannot tell a copy of it from the machine itself, and takes later's word."""
        self.play(originals=[{"nets": []}])
        self.verdict(0, "passed")

    def test_two_runs_at_once_do_not_touch_each_other(self):
        words = ("fork", "web", "--to", "1h", "--ask", ASK, "--json")
        both = [self.start(*words) for _ in range(2)]
        rans = [Ran(one.returncode, out, err) for one in both for out, err in [one.communicate(timeout=PATIENCE)]]
        self.assertEqual([ran.code for ran in rans], [0, 0], rans[0].err + rans[1].err)
        self.assertNotEqual(rans[0].rows[0]["name"], rans[1].rows[0]["name"])
        self.assertEqual(len(self.there()["machines"]), 3)

    def test_no_check_is_asked_for(self):
        self.verdict(0, "not asked", ask=None)

    def test_the_check_fails_on_day_0(self):
        self.play(**fate(check=[{"code": 1, "says": "no way to 10.64.0.9\nand no name\n"}]))
        ran = self.verdict(3, "unproven", "fails on day 0 already")
        self.assertIn("ended with code 1, and said:\nno way to 10.64.0.9\nand no name\n", ran.err)
        for changed in ("no way out", "address", "name"):
            self.assertIn(changed, ran.err)
        self.assertEqual(ran.row["asked_on_day_0"], sum(ASK in words for words in self.commands("machine", "exec")))
        self.assertEqual(self.commands("machine", "call"), [])

    def test_the_check_passes_on_day_0_at_the_third_try(self):
        self.play(**fate(check=[{"times": 2, "code": 1}]))
        ran = self.verdict(0, "passed", limits={"soon": 60})
        self.assertEqual(ran.row["asked_on_day_0"], 3)
        self.assertIn("on day 0 the check passed at try 3", ran.err)

    def test_the_check_takes_too_long_on_day_0(self):
        self.play(**fate(check=[{"takes": 60}]))
        ran = self.verdict(3, "unproven", "fails on day 0 already", within="2s", limits={"soon": 5})
        self.assertIn("did not end within 2 s, and said:\n(nothing)\n", ran.err)

    def test_a_fork_that_ends_as_soon_as_it_runs(self):
        self.play(**fate(start="ends"))
        self.verdict(3, "unproven", "the fork stopped as soon as it ran")

    def test_a_fork_whose_service_ends_on_day_0(self):
        self.play(**fate(check=[{"does": "exits", "signal": "kill"}]))
        self.verdict(3, "unproven", "the fork stopped on day 0", limits={"soon": 60})

    def test_the_service_starts_again_on_day_0(self):
        """Whatever becomes of it later, it is not the one that served."""
        for does, service in (("restarts", []), ("restarts", [{"at": 120, "does": "restarts"}]), ("reboots", [])):
            with self.subTest(does, service=service):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(check=[{"times": 1, "does": does}], service=service))
                self.verdict(3, "unproven", "the service started again on day 0 already")
                self.assertEqual(self.commands("machine", "call"), [])

    def test_the_service_ends_right_before_the_trip(self):
        for ended in ("stopped", "ending", "missing"):
            with self.subTest(ended):
                self.cluster.unlink(missing_ok=True)
                ends = [{"looks": True, "times": 1}, {"looks": True, "does": "exits"}]
                self.play(**fate(once_ended=ended, check=ends))
                self.verdict(3, "unproven", "the fork stopped before it was skipped", limits={"soon": 60})
                self.assertEqual(len(self.there()["machines"]), 2)

    def test_a_sh_that_warns_whenever_it_begins(self):
        self.play(**fate(warns="sh: warning: setlocale: LC_ALL: cannot change locale (en_US.UTF-8)\n"))
        self.verdict(0, "passed")

    def test_what_was_just_made_is_not_known_everywhere_yet(self):
        """Each vx may ask another control node."""
        self.play(commands=[
            {"words": words, "times": 1, "refuse": {"failure": "missing", "reason": reason}}
            for words, reason in (("point wait *", "no such point"), ("machine get later-*", "no such machine"))
        ])
        self.verdict(0, "passed", limits={"soon": 60})

    def test_the_check_has_no_answer_on_day_0(self):
        """That is not put down to being a copy."""
        self.play(**fate(check=[{"signal": "int"}]))
        self.verdict(3, "unproven", "the check has no answer on day 0: it was ended by the signal int")

    def test_a_fork_that_is_called_off(self):
        self.play(**fate(start="called off"))
        self.verdict(3, "unproven", "the pool is full")

    def test_a_fork_that_waits_for_room(self):
        self.play(**fate(start="waits"))
        self.verdict(3, "unproven", "did not run within 2 s: no worker has room for it", limits={"start": 2})
        fork = next(one for one in self.there()["machines"].values() if one["name"] != "web")
        self.assertEqual(fork["wanted"], "stopped", "it would start when nobody waits for it any more")

    def test_a_fork_that_is_refused_for_want_of_memory(self):
        """The others go their way."""
        reason = "no worker has room for the machine"
        full = {"failure": "exhausted", "reason": reason}
        self.play(commands=[{"words": "machine create * later-*-2h *", "refuse": full}])
        ran = self.fork(to="2h,1h")
        self.assertEqual(ran.code, 3, ran)
        self.assertEqual([(row["to"], row["verdict"], row["why"]) for row in ran.rows],
                         [("2h", "unproven", reason), ("1h", "passed", "")])

    def test_a_point_that_waits_for_room(self):
        self.play(machines={"web": {"capture": "waits"}})
        ran = self.fork(limits={"point": 3})
        self.assertEqual((ran.code, ran.out), (3, ""), ran)
        self.assertIn("web was not captured within 3 s: the pool is full", ran.err)
        self.assertNothingLeft()

    def test_a_point_that_cannot_be_kept(self):
        self.play(machines={"web": {"capture": "fails"}})
        ran = self.fork()
        self.assertEqual((ran.code, ran.out), (3, ""), ran)
        self.assertIn("its machine stopped before the point's state was kept", ran.err)
        self.assertNothingLeft()

    def test_host_services_are_named(self):
        self.play(hostServices=["db", "proxy"])
        self.assertIn("which a fork still reaches: db, proxy", self.verdict(0, "passed").err)

    def test_forks_wait_for_processors(self):
        ran = self.fork(to="1h,2h", ask=None)
        self.assertEqual(ran.code, 0, ran)
        one, two = (row["fork"] for row in ran.rows)
        log = [" ".join(words) for words in self.commands()]
        last = max(at for at, words in enumerate(log) if one in words)
        self.assertGreater(min(at for at, words in enumerate(log) if two in words), last)
        self.assertNotIn("fire late", ran.err)

    def test_a_pool_without_room_for_the_point(self):
        """virtax would hold back what every machine writes, web's own too. Of 16
        GiB it keeps 8, and a point of 256 MiB with one fork may take 1.5."""
        self.play(pool={"used": 6.6})
        ran = self.fork(ask=None)
        self.assertEqual(ran.code, 2, ran)
        self.assertIn(
            "virtax's pool has 1.4 GiB for what machines write, and a point of web and what comes of it may take 1.5"
            " GiB: without room every machine there waits for its disk, web too",
            ran.err,
        )
        self.assertEqual(self.commands("machine", "capture"), [])
        self.play(pool={"used": 6.4})
        self.assertEqual(self.fork(ask=None).code, 0)
        # Each fork writes to a disk of its own.
        ran = self.fork(ask=None, to="1h,2h")
        self.assertEqual(ran.code, 2, ran)
        self.assertIn("may take 1.8 GiB", ran.err)

    def test_more_forks_than_there_are_processors_for(self):
        ran = self.fork("--at-once", "2", to="1h,2h", ask=None)
        self.assertEqual(ran.code, 0, ran)
        self.assertIn("warning: there are processors for 1 fork at once: timers may fire late", ran.err)


class Trips(Case):
    """What the last word of a trip, and the look at the machine after it, prove."""

    def test_the_last_two_hours_are_exact(self):
        self.play(**fate(check=[{"strode": 24 * DAY, "code": 1}, {"strode": 25 * DAY, "code": 1}]))
        ran = self.verdict(1, "failed", "it ended with code 1", to="24d21h12m")
        self.assertEqual(ran.row["how"], HOW)
        self.assertEqual(len(self.commands("machine", "call")), 2)
        guest = self.there()["guests"][ran.row["fork"]]
        self.assertEqual([[a // S, b // S] for a, b in (guest["strode"][0], guest["strode"][-1])],
                         [[60, 60 + 2142720 // 2], [60 + 2142720 // 2, 60 + 2142720]])
        self.assertEqual(guest["age"], (60 + 2149920) * S)

    def test_a_way_that_is_longer_than_one_order_may_be(self):
        ran = self.verdict(0, "passed", to="50d")
        self.assertEqual(ran.row["how"], HOW.replace("24d19h12m", "49d22h"))
        spans = [entry["asked"]["span_ns"] // S for entry in self.there()["log"] if "asked" in entry]
        self.assertEqual(spans, [40 * DAY, 10 * DAY - 7200, 7200])
        self.assertEqual(self.there()["guests"][ran.row["fork"]]["age"], (60 + 50 * DAY) * S)

    def test_a_short_way_is_exact(self):
        ran = self.verdict(0, "passed", to="2h")
        self.assertEqual((ran.row["how"], len(self.commands("machine", "call"))), ("exactly", 1))
        self.assertEqual(self.there()["guests"][ran.row["fork"]]["strode"], [])

    def test_a_long_way_that_is_exact(self):
        """What takes a timer that fires late for a changed clock, and keeps a time of its own then, fails only so."""
        fault = {"check": [{"counted": 60 + 2 * DAY, "code": 1}]}
        for words, code, verdict, how, spans in (
            ((), 0, "passed", HOW.replace("24d19h12m", "2d"), [2 * DAY + 0, 7200]),
            (("--exactly",), 1, "failed", "exactly", [2 * DAY + 7200]),
        ):
            with self.subTest(words):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(**fault))
                ran = self.later("fork", "web", "--to", "2d2h", "--ask", ASK, "--json", *words)
                self.assertEqual((ran.code, ran.rows[0]["verdict"], ran.rows[0]["how"]), (code, verdict, how), ran)
                asked = [entry["asked"]["span_ns"] // S for entry in self.there()["log"] if "asked" in entry]
                self.assertEqual(asked, spans)

    def ends(self, end, code, verdict, reason, **more):
        self.play(**fate(trips=[{"end": end, **more}]))
        self.verdict(code, verdict, reason)

    def test_off_and_stopped(self):
        self.ends("OFF", 1, "failed", "the service ended on the way, and virtax does not say with what code")

    def test_off_and_stopped_a_moment_later(self):
        self.play(**fate(trips=[{"end": "OFF", "does_after": 5}]))
        self.verdict(1, "failed", "the service ended", limits={"soon": 60})

    def test_off_and_still_running(self):
        self.ends("OFF", 3, "unproven", "virtax that it runs", does=None)

    def test_broken(self):
        self.ends("BROKEN", 3, "unproven", "BROKEN: its clocks were moved in part")

    def test_stopped(self):
        self.ends("STOPPED", 3, "unproven", "STOPPED: the machine restarted itself", why="the machine restarted itself")

    def test_stopped_though_the_machine_is_too(self):
        self.ends("STOPPED", 3, "unproven", "STOPPED", does="exits")

    def test_virtax_says_how_the_service_ended(self):
        """From 0.1.21 on it does, and may then stop the machine before that goes off by itself."""
        for tells, words in (
            ({"code": 7}, "with code 7"), ({"code": 0}, "with code 0"), ({"signal": "KILL"}, "by the signal KILL"),
        ):
            for end in ("OFF", "STOPPED"):
                with self.subTest(end, tells=tells):
                    self.cluster.unlink(missing_ok=True)
                    trips = [{"end": end, "does": "exits", "why": "the machine is being stopped"}]
                    self.play(**fate(trips=trips, tells=tells))
                    ran = self.verdict(1, "failed")
                    self.assertEqual(ran.row["why"], f"the service ended on the way {words}")

    def test_virtax_says_how_the_service_ended_after_a_trip(self):
        for ended in ("stopped", "ending", "missing"):
            with self.subTest(ended):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(once_ended=ended, tells={"code": 7}, trips=[{"does": "exits"}]))
                self.verdict(1, "failed", "the service ended on the way with code 7", limits={"soon": 60})

    def test_the_service_ends_as_its_skip_begins(self):
        """Then none of its time was skipped, or no more than a machine whose service has ended is held up for."""
        for end, gets, tells in (
            ("OFF", 0, {}), ("OFF", 5, {"tells": {"code": 7}}), ("STOPPED", 5, {"tells": {"code": 7}}),
        ):
            with self.subTest(end, gets=gets):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(trips=[{"end": end, "gets": gets, "does": "exits"}], **tells))
                self.verdict(3, "unproven", "the service ended as its time began to be skipped: that comes from being")

    def test_the_service_ends_as_its_second_leg_begins(self):
        self.play(**fate(trips=[{"times": 1}, {"end": "STOPPED", "gets": 0, "does": "exits"}], tells={"code": 7}))
        self.verdict(1, "failed", "the service ended on the way with code 7", to="1d")

    def test_the_answers_break_off_as_the_service_ends(self):
        for end in ("none", "broken"):
            with self.subTest(end):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(trips=[{"end": end, "does": "exits"}], tells={"code": 7}))
                self.verdict(1, "failed", "the service ended on the way with code 7")

    def test_out_of_time(self):
        self.ends("OUT_OF_TIME", 3, "unproven", "OUT_OF_TIME: it took longer than 1800 s")

    def test_no_progress(self):
        self.ends("NO_PROGRESS", 3, "unproven", "NO_PROGRESS: something in this machine wakes it all the time")

    def test_how_to_go_on_where_steps_do_not(self):
        """And what was really gone, and how, when it did not get to its end."""
        for to, trips, how, rest in (
            ("1d", [{"end": "NO_PROGRESS", "gets": 7201.5}],
             "2h1s in steps of 400 s (timers on the way fire late)", "21h59m59s"),
            ("1d", [{"end": "NO_PROGRESS", "gets": 0}], None, "1d"),
            ("1d", [{"times": 1}, {"end": "NO_TIMER", "gets": 60}],
             "22h in steps of 400 s (timers on the way fire late), the last 1m exactly", None),
            # Exactly it goes already.
            ("1h", [{"end": "NO_PROGRESS", "gets": 60}], "exactly", None),
            # An exact way is held up by these too.
            ("1d", [{"end": "NO_PROGRESS", "gets": 0, "why": "the machine sleeps, and yet could not be moved on for 10"
                     " s: disk, at 991 looks"}], None, None),
        ):
            with self.subTest(trips):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(trips=trips))
                ran = self.verdict(3, "unproven", trips[-1]["end"], to=to)
                self.assertEqual(ran.row["how"], how)
                name = ran.row["name"]
                hint = f"`later skip {name} --for {rest}` takes it on exactly, from timer to timer, which is slower.\n"
                if rest:
                    self.assertIn(hint, ran.err)
                else:
                    self.assertNotIn("later skip", ran.err)
        self.assertIn(name, [machine["name"] for machine in self.there()["machines"].values()])

    def test_how_to_go_on_when_time_is_up(self):
        for to, trips, got, rest in (
            ("20d", [{"times": 1}, {"end": "OUT_OF_TIME", "gets": 3600}], "19d23h", "1h"),
            ("1h", [{"end": "OUT_OF_TIME", "gets": 60.5}], "1m", "59m0s"),
            ("3d", [{"end": "OUT_OF_TIME", "gets": 86400}], "1d", "1d22h --steps 400s` and then `later skip {} --for 2h"),
            ("50d", [{"times": 1}, {"end": "OUT_OF_TIME", "gets": 86400}], "41d",
             "8d22h --steps 400s` and then `later skip {} --for 2h"),
            # All that was to be gone by strides is gone, but for a tick.
            ("1d", [{"times": 1, "gets": 22 * 3600 - 5e-7}, {"end": "OUT_OF_TIME", "gets": 60}], "22h59s", "1h59m1s"),
        ):
            with self.subTest(to):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(trips=trips))
                ran = self.verdict(3, "unproven", "OUT_OF_TIME", to=to)
                name = ran.row["name"]
                rest = rest.replace("59m0s", "59m").format(name)
                hint = f"It got {got} ahead, and `later skip {name} --for {rest}` take{'' if 'then' in rest else 's'} it on.\n"
                self.assertIn(hint, ran.err)

    def test_no_timer(self):
        self.ends("NO_TIMER", 3, "unproven", "NO_TIMER: every processor sleeps")

    def test_idle(self):
        self.ends("IDLE", 3, "unproven", "IDLE")

    def test_an_end_that_later_does_not_know(self):
        self.ends(42, 3, "unproven", "end 42")

    def test_no_last_word_though_vx_ends_well(self):
        self.ends("none", 3, "unproven", "the vmm's answers ended before the trip did")

    def test_the_stream_breaks(self):
        self.ends("broken", 3, "unproven", "does not answer")

    def test_the_stream_breaks_and_the_machine_has_stopped(self):
        """As when the host kills the vmm: that is no fault of the service."""
        self.ends("broken", 3, "unproven", "does not answer", does="exits")

    def test_vx_dies(self):
        self.ends("killed", 3, "unproven", "vx machine call ended with 137")

    def test_no_word_for_long(self):
        self.play(**fate(trips=[{"end": "silent"}]))
        self.verdict(3, "unproven", "vx machine call did not answer for 5 s", limits={"word": 5})

    def test_it_did_not_go_the_whole_way(self):
        self.ends("THERE", 3, "unproven", "the machine went on by 59m59s and not by 1h", last={"gone_ns": 3599 * S})

    def test_it_does_not_say_how_far_it_went(self):
        self.ends("THERE", 3, "unproven", "the machine went on by 0s and not by 1h", last={"gone_ns": None})

    def test_a_tick_short_is_there(self):
        self.ends("THERE", 0, "passed", "", last={"gone_ns": 3600 * S - 1})

    def test_the_exact_part_fails(self):
        self.play(**fate(trips=[{"times": 1}, {"end": "NO_TIMER"}]))
        ran = self.verdict(3, "unproven", "NO_TIMER", to="1d")
        self.assertEqual((ran.row["reached_in_s"], ran.row["date_inside"]), (None, None))

    def stops(self, to="1h", **keys):
        """Whether virtax knows already that the machine ended itself, or not yet."""
        for ended in ("stopped", "ending", "missing"):
            with self.subTest(ended):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(once_ended=ended, **keys))
                self.verdict(1, "failed", STOPPED, to=to, limits={"soon": 60})

    def test_the_service_ends_between_the_two_parts(self):
        self.stops(trips=[{"does": "exits"}], to="1d")

    def test_the_service_ends_right_after(self):
        self.stops(trips=[{"does": "exits"}])

    def test_the_service_ends_while_the_check_is_asked(self):
        self.stops(check=[{**AFTER, "signal": "kill", "does": "exits"}])

    def test_the_whole_machine_starts_again_right_after(self):
        self.play(**fate(trips=[{"does": "reboots"}]))
        self.verdict(3, "unproven", "the machine started again on the way")

    def test_the_whole_machine_starts_again_between_two_orders(self):
        """It is no copy any more, and so the next order is refused; but that is not what is to be said of it."""
        self.play(**fate(trips=[{"times": 1, "does": "reboots"}]))
        for to in ("1d", "50d"):
            with self.subTest(to):
                ran = self.verdict(3, "unproven", "the machine started again on the way, and its date is today's", to=to)
                self.assertNotIn("not a copy", ran.err)
                self.cluster.unlink()
                self.play(**fate(trips=[{"times": 1, "does": "reboots"}]))

    def test_the_date_inside_does_not_keep(self):
        self.play(**fate(trips=[{"date": -3600}]))
        self.verdict(3, "unproven", "the date inside did not keep: it is 3600 s behind")

    def test_the_uptime_says_that_it_did_not_get_there(self):
        self.play(**fate(trips=[{"uptime": -1800, "date": -1800}]))
        self.verdict(3, "unproven", "its uptime went on by 1800 s and not by 3600 s")

    def test_the_uptime_says_that_it_went_too_far(self):
        """The check was asked at another time then, whether the vmm says so or not."""
        for last, more in (({}, 10 * DAY), ({"gone_ns": 10**15}, 10**6 - 3600)):
            with self.subTest(last):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(trips=[{"last": last, "uptime": more, "date": more}]))
                self.verdict(3, "unproven", f"its uptime went on by {3600 + more} s and not by 3600 s")

    def test_the_service_starts_again_on_the_way(self):
        self.play(**fate(service=[{"at": 1800, "does": "restarts"}]))
        self.verdict(1, "failed", "the service was started again on the way")

    def test_a_service_with_spaces_and_brackets_in_its_name_starts_again(self):
        for name in ("npm start", "a) S 1 (b"):
            with self.subTest(name):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(process=name, service=[{"at": 1800, "does": "restarts"}]))
                self.verdict(1, "failed", "the service was started again on the way")


class Checks(Case):
    """What the check says after the trip."""

    def test_it_fails(self):
        self.play(**fate(check=[{**AFTER, "code": 7, "says": f"asked\n{SILENT}\n\n"}]))
        ran = self.verdict(1, "failed", SILENT)
        self.assertEqual(ran.row["said"], f"asked\n{SILENT}\n\n")

    def test_it_fails_with_a_code_of_vx_itself(self):
        self.play(**fate(check=[{**AFTER, "code": 125}]))
        self.verdict(1, "failed", "it ended with code 125")

    def test_it_is_asked_once(self):
        self.play(**fate(check=[{**AFTER, "times": 1, "code": 1}]))
        self.verdict(1, "failed", "it ended with code 1")

    def test_it_takes_too_long(self):
        self.play(**fate(check=[{**AFTER, "takes": 60, "says": "at it\n"}]))
        ran = self.verdict(1, "failed", "it did not end within 3 s", within="3s")
        self.assertEqual(ran.row["said"], "at it\n")

    def test_something_else_kills_it(self):
        self.play(**fate(check=[{**AFTER, "signal": "kill"}]))
        ran = self.verdict(3, "unproven", "ended by the signal kill", within="10m")
        self.assertEqual(ran.row["said"], "", "it said nothing itself")

    def test_another_signal_ends_it(self):
        self.play(**fate(check=[{**AFTER, "signal": "int"}]))
        self.verdict(3, "unproven", "ended by the signal int")

    def test_init_cannot_begin_it(self):
        """A long one's words are not all kept, and it is known all the same."""
        for ask in (ASK, f"{ASK} # {'x' * 5000}"):
            with self.subTest(len(ask)):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(check=[{**AFTER, "unbegun": "cannot start the command"}]))
                self.verdict(3, "unproven", "init cannot run sh: cannot start the command", ask=ask)

    def test_init_cannot_begin_the_look_at_the_machine(self):
        """There was an sh on day 0. What is in the way now may be what is looked for, and is kept."""
        for reason in (NO_MEMORY, "No such file or directory (os error 2)"):
            with self.subTest(reason):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(check=[{**AFTER, "looks": True, "unbegun": reason}]))
                self.verdict(3, "unproven", f"the machine does not answer: init cannot run sh: {reason}")
                self.assertEqual(len(self.there()["machines"]), 2)

    def test_the_service_starts_again_while_it_is_asked(self):
        """What passed then says nothing for the service that got there."""
        self.play(**fate(check=[{**AFTER, "does": "restarts"}]))
        self.verdict(1, "failed", "the service was started again on the way")

    def test_the_machine_starts_again_while_it_is_asked(self):
        self.play(**fate(check=[{**AFTER, "does": "reboots"}]))
        self.verdict(3, "unproven", "the machine started again on the way")

    def test_vx_does_not_say_how_it_ended(self):
        self.play(**fate(check=[{**AFTER, "code": None}]))
        self.verdict(3, "unproven", "vx does not say how it ended")

    def test_vx_cannot_reach_the_machine(self):
        lost = {"failure": "unavailable", "reason": "the connection to the machine was lost"}
        check = f"machine exec * {ASK}"
        self.play(commands=[{"words": check, "times": 1}, {"words": check, "refuse": lost}])
        self.verdict(3, "unproven", "the connection to the machine was lost")

    def test_the_machine_hangs(self):
        self.play(**fate(check=[{**AFTER, "hangs": True}]))
        self.verdict(3, "unproven", "vx machine exec did not answer for 10 s", within="5s", limits={"over": 5})

    def test_its_words_reach_sh_whole(self):
        ask = "echo \"it's\" 'two\nlines' \\ $x % ; exit 0"
        self.verdict(0, "passed", ask=ask)
        asked = [words[-1] for words in self.commands("machine", "exec") if "/proc/" not in words[-1]]
        self.assertEqual(asked, [ask, ask])

    def test_the_end_of_a_long_output_is_kept(self):
        self.play(**fate(check=[{**AFTER, "code": 1, "size": 10_000_000, "says": "the end é\n"}]))
        said = self.verdict(1, "failed", "the end é").row["said"]
        self.assertEqual((len(said.encode()), said[-10:]), (4096, "the end é\n"))


class Connections(Case):
    """What a fork has lost is not blamed on time."""

    DATABASE = ["10.64.0.2:41000 10.64.0.9:5432"]

    def lost(self, **keys):
        self.play(**fate(connections=self.DATABASE, **keys))
        ran = self.fork(within="3s")
        self.assertEqual((ran.code, ran.rows[0]["verdict"], ran.rows[0]["connections_lost"]), (3, "unproven", 1), ran)
        self.assertIn("had lost its connections to other machines", ran.rows[0]["why"])
        self.assertIn("Connections to other machines that were open at the capture: 1.", ran.err)

    def test_the_check_fails(self):
        self.lost(check=[{**AFTER, "code": 1}])

    def test_the_check_takes_too_long(self):
        self.lost(check=[{**AFTER, "takes": 60}])

    def test_the_service_ends(self):
        self.lost(trips=[{"end": "OFF"}])

    def test_the_service_starts_again(self):
        self.lost(service=[{"at": 1800, "does": "restarts"}])

    def test_all_is_well_even_so(self):
        self.play(**fate(connections=self.DATABASE))
        ran = self.verdict(0, "passed")
        self.assertIn("Connections to other machines that were open at the capture: 1.", ran.err)

    def test_those_within_the_machine_do_not_count(self):
        self.play(**fate(check=[{**AFTER, "code": 1}], connections=[
            "127.0.0.1:41000 127.0.0.53:53",
            "[::1]:41001 [::1]:5432",
            "[::ffff:127.0.0.1]:41002 [::ffff:127.0.0.1]:5432",
            "10.64.0.2:41003 10.64.0.2:5432",
            "[::ffff:10.64.0.2]:5432 [::ffff:10.64.0.2]:41003",
            "10.64.0.2:41004 10.64.0.9:5432 06",
            "10.64.0.2:41005 10.64.0.9:5432 08",
        ]))
        ran = self.verdict(1, "failed")
        self.assertEqual((ran.row["connections_lost"], ran.row["clients_lost"]), (0, 0))

    def test_clients_are_counted_apart(self):
        self.play(**fate(check=[{**AFTER, "code": 1}], connections=[
            "[::ffff:10.64.0.2]:8080 [::ffff:10.64.0.7]:51000",
            "[fd00::2]:8080 [fd00::7]:51001",
        ]))
        ran = self.verdict(1, "failed")
        self.assertEqual((ran.row["connections_lost"], ran.row["clients_lost"]), (0, 2))
        self.assertIn("Clients that were connected at the capture: 2.", ran.err)

    def test_a_port_that_is_listened_on_for_ipv6_alone_is_no_client_of_ipv4(self):
        self.play(**fate(check=[{**AFTER, "code": 1}], connections=["10.64.0.2:8080 10.64.0.9:5432"]))
        self.assertEqual(self.verdict(3, "unproven").row["connections_lost"], 1)


class Surprises(Case):
    """Whatever later did not think of is a 3, and never a 1 or a 0."""

    def test_an_answer_that_is_cut_short(self):
        for words, forked in (("machine list *", False), ("machine create *", True), ("machine exec *", True)):
            with self.subTest(words):
                self.cluster.unlink(missing_ok=True)
                self.play(commands=[{"words": words, "cut": 20}])
                ran = self.fork()
                self.assertEqual((ran.code, len(ran.rows)), (3, int(forked)), ran)
                self.assertIn("cannot be read", ran.out + ran.err)

    def test_an_answer_that_lacks_something(self):
        for words, key, forked in (
            ("machine list *", "phase", False), ("machine capture *", "id", False), ("disk copy *", "ready", True),
        ):
            with self.subTest(words):
                self.cluster.unlink(missing_ok=True)
                self.play(commands=[{"words": words, "without": key}])
                ran = self.fork()
                self.assertEqual((ran.code, len(ran.rows)), (3, int(forked)), ran)
                self.assertIn(f"itself failed: KeyError: '{key}'", ran.out + ran.err)
                self.assertIn("`later rm web`" if words != "machine list *" else "", ran.err)

    def test_the_cluster_is_away(self):
        for failure in ("unavailable", "exhausted", "forbidden"):
            with self.subTest(failure):
                self.cluster.unlink(missing_ok=True)
                self.play(commands=[{"words": "machine list *", "refuse": {"failure": failure, "reason": "not now"}}])
                ran = self.fork()
                self.assertEqual((ran.code, ran.out, ran.err), (3, "", "later: not now\n"))

    def test_vx_ends_badly_though_it_answered(self):
        self.play(commands=[{"words": "point wait *", "exit": 1}])
        ran = self.fork()
        self.assertEqual((ran.code, ran.out), (3, ""), ran)

    def test_vx_does_not_answer(self):
        self.play(commands=[{"words": "network create *", "delay": 600}])
        self.verdict(3, "unproven", "vx network create did not answer for 20 s", limits={"answer": 20})

    def test_a_fault_of_later_itself(self):
        """Python would end with 1 for it, which here means that a check failed."""
        ran = self.fork(LATER_LIMITS="{")
        self.assertEqual((ran.code, ran.out), (3, ""), ran)
        self.assertIn("later: itself failed: JSONDecodeError", ran.err)

    def test_what_it_says_reaches_nobody(self):
        running = self.start("rm", "web")
        running.stdout.close()
        self.assertEqual(running.wait(PATIENCE), 3)

    def test_nobody_reads_on(self):
        """As with `| head -1`. What is left is still named."""
        running = self.start("fork", "web", "--to", "1h", "--ask", ASK)
        self.assertEqual(running.stdout.readline().split(), b"web is captured; it serves on.".split())
        running.stdout.close()
        err = running.stderr.read().decode()
        self.assertEqual(running.wait(PATIENCE), 3)
        self.assertNamed(err, 4)

    def test_virtax_goes_away_while_it_is_tidied_up(self):
        """The first reason is told, and that something may be left."""
        self.play(commands=[
            {"words": words, "refuse": {"failure": "unavailable", "reason": reason}}
            for words, reason in (("point wait *", "no leader (wait)"), ("machine list --label *", "no leader (list)"))
        ])
        ran = self.fork()
        self.assertEqual((ran.code, ran.out), (3, ""), ran)
        self.assertEqual(ran.err.splitlines(), [
            "later: no leader (wait)",
            "it is not known what is left: no leader (list)",
            "`later rm web` removes what is left.",
        ])

    def test_an_unproven_fork_is_shown_beside_one_that_failed(self):
        self.play(machines={
            "later-*-1h": {"trips": [{"end": "NO_TIMER"}]},
            "later-*-2h": {"check": [{**AFTER, "code": 1, "says": SILENT}]},
        })
        ran = self.fork("--at-once", "3", to="3h,1h,2h")
        self.assertEqual(ran.code, 1, ran)
        verdicts = [(row["to"], row["verdict"]) for row in ran.rows]
        self.assertEqual(verdicts, [("3h", "passed"), ("1h", "unproven"), ("2h", "failed")])


# Runs later as if its output were a terminal.
TERMINAL = (
    "import runpy, sys; sys.stdout.isatty = lambda: True; sys.argv = sys.argv[1:];"
    " runpy.run_path(sys.argv[0], run_name='__main__')"
)


class Shown(Case):
    WAY = ("fork", "web", "--to", "1h,24d21h12m", "--ask", ASK)

    def setUp(self):
        super().setUp()
        self.play(**fate(check=[{"from": 2147483, "code": 1, "says": f"{SILENT}\x1b[31m\n"}]))

    def test_a_table_on_a_terminal(self):
        ran = self.later(*self.WAY, program=("-c", TERMINAL, LATER))
        self.assertEqual(ran.code, 1, ran)
        lines = ran.out.splitlines()
        self.assertEqual(lines[:2], [
            "web is captured; it serves on.",
            "              reached in   date inside            the check",
        ])
        date = r"20\d\d-\d\d-\d\d \d\d:\d\d:\d\d"
        self.assertRegex(lines[2], rf"^\+1h +\d+ s     {date}    passed$")
        self.assertRegex(lines[3], rf"^\+24d21h12m +\d+ s     {date}    FAILED: {SILENT} \[31m$")
        self.assertEqual([re.search(date, line).start() for line in lines[2:4]], [27, 27])
        self.assertEqual(lines[4], " " * 27 + HOW)
        forks = r"later-\w{8}-1h, later-\w{8}-24d21h12m"
        self.assertRegex(lines[5], rf"^`later rm web` removes what later made, .*: {forks}\.$")
        self.assertEqual(len(lines), 6)

    def test_a_line_for_each_fork_elsewhere(self):
        ran = self.later(*self.WAY)
        self.assertEqual((ran.code, ran.err), (1, ""), ran)
        lines = ran.out.splitlines()
        date = r"date inside 20\d\d-\d\d-\d\d \d\d:\d\d:\d\d"
        self.assertRegex(lines[1], rf"^\+1h: reached in \d+ s; {date}; passed$")
        self.assertRegex(lines[2], rf"^\+24d21h12m: reached in \d+ s; {date}; FAILED: {SILENT} \[31m; ")
        self.assertTrue(lines[2].endswith(f"; {HOW}"))

    def test_an_object_for_each_fork(self):
        ran = self.later(*self.WAY, "--json")
        self.assertEqual(ran.code, 1, ran)
        one, two = ran.rows
        self.assertEqual((one["to"], one["verdict"]), ("1h", "passed"))
        self.assertEqual((two["to"], two["verdict"], two["why"]), ("24d21h12m", "failed", f"{SILENT}\x1b[31m"))
        self.assertEqual((one["uptime_s"], two["uptime_s"]), (3660, 60 + 2149920))
        dates = [time.strptime(row["date_inside"], "%Y-%m-%dT%H:%M:%SZ") for row in (one, two)]
        self.assertAlmostEqual(time.mktime(dates[1]) - time.mktime(dates[0]), 2149920 - 3600, delta=200)
        self.assertIn("web is captured; it serves on.\n", ran.err)


class Skips(Case):
    def forked(self):
        ran = self.fork(ask=None)
        self.assertEqual(ran.code, 0, ran)
        return ran.rows[0]

    def test_a_fork_goes_further(self):
        name = self.forked()["name"]
        for more, how in (((), "exactly"), (("--steps", "400s"), "1d in steps of 400 s (timers on the way fire late)")):
            ran = self.later("skip", name, "--for", "1d", *more, "--json")
            self.assertEqual((ran.code, ran.rows[0]["verdict"], ran.rows[0]["how"]), (0, "not asked", how), ran)
        self.assertEqual(ran.rows[0]["uptime_s"], 3660 + 2 * DAY)

    def test_the_service_ends_on_the_way(self):
        self.play(**fate(service=[{"at": 7200, "does": "exits"}]))
        ran = self.later("skip", self.forked()["name"], "--for", "2h", "--json")
        self.assertEqual((ran.code, ran.rows[0]["verdict"]), (1, "failed"), ran)

    def test_the_service_ends_as_a_further_skip_begins(self):
        """The fork is ahead already: it is no copy made just now."""
        name = self.forked()["name"]
        self.play(**fate(trips=[{"end": "OFF", "gets": 3, "does": "exits"}]))
        ran = self.later("skip", name, "--for", "1h", "--json")
        self.assertEqual((ran.code, ran.rows[0]["verdict"]), (1, "failed"), ran)
        self.assertNotIn("captured", ran.rows[0]["why"])

    def test_a_fork_without_a_net_card_goes_further(self):
        self.play(originals=[{"nets": []}])
        ran = self.later("skip", self.forked()["name"], "--for", "1h", "--json")
        self.assertEqual((ran.code, ran.rows[0]["verdict"]), (0, "not asked"), ran)

    def test_what_the_fork_lost_is_not_forgotten(self):
        """Its lost connections have timed out since, and what fails may still be for them."""
        self.play(**fate(connections=["10.64.0.2:41000 10.64.0.9:5432"]))
        name = self.forked()["name"]
        self.play(**fate(trips=[{"end": "OFF"}]))
        ran = self.later("skip", name, "--for", "1d", "--json")
        self.assertEqual((ran.code, ran.rows[0]["verdict"], ran.rows[0]["connections_lost"]), (3, "unproven", 1), ran)
        self.assertIn("had lost its connections to other machines", ran.rows[0]["why"])
        ran = self.later("rm", "web")
        self.assertEqual(ran.out, "removed 4 things that later made from web\n", ran)

    def test_what_later_did_not_make_is_refused(self):
        self.refused("skip", "web", "--for", "1h", why="web is not a fork that later made")
        self.assertEqual(self.commands("machine", "call"), [])

    def test_the_users_own_copy_of_a_fork_is_refused(self):
        """It has the fork's labels, for want of its own."""
        self.forked()
        cluster = self.there()
        fork = next(one for one in cluster["machines"].values() if one["name"] != "web")
        cluster["machines"]["mch_1"] = {**fork, "id": "mch_1", "name": "new-web"}
        cluster["guests"]["mch_1"] = cluster["guests"][fork["id"]]
        self.cluster.write_text(json.dumps(cluster), encoding="utf-8")
        self.refused("skip", "new-web", "--for", "1h", why="new-web is not a fork that later made")

    def test_what_the_vmm_refuses(self):
        name = self.forked()["name"]
        busy = {"failure": "conflict", "reason": "this machine is being skipped already"}
        self.play(commands=[{"words": "machine call *", "refuse": busy}])
        self.refused("skip", name, "--for", "1h", why="this machine is being skipped already")
        self.assertIn(name, [machine["name"] for machine in self.there()["machines"].values()])

    def test_how_long_an_exact_way_may_take(self):
        """A machine that has much to do gets on as little as ten times as fast as real time."""
        name = self.forked()["name"]
        self.play(**fate(trips=[{"times": 2}, {"end": "OUT_OF_TIME", "gets": 5 * DAY}]))
        for more in ((), ("--steps", "400s")):
            ran = self.later("skip", name, "--for", "20d", *more, "--json")
            self.assertEqual(ran.code, 0, ran)
        exactly, by_steps = [asked["within_ms"] for asked in [one["asked"] for one in self.there()["log"] if "asked" in one][-2:]]
        self.assertGreaterEqual(exactly, 2 * DAY * 1000)
        self.assertEqual(by_steps, 30 * 60 * 1000)
        ran = self.later("skip", name, "--for", "20d", "--json")
        self.assertEqual((ran.code, ran.rows[0]["verdict"]), (3, "unproven"), ran)
        self.assertIn(f"It got 5d ahead, and `later skip {name} --for 15d` takes it on.\n", ran.err)

    def test_a_fork_that_does_not_run_is_refused(self):
        name = self.forked()["name"]
        cluster = self.there()
        next(one for one in cluster["machines"].values() if one["name"] == name).update(phase="paused", wanted="paused")
        self.cluster.write_text(json.dumps(cluster), encoding="utf-8")
        self.refused("skip", name, "--for", "1h", why=f"{name} is paused")


class Removes(Case):
    def test_all_that_later_made_goes_and_nothing_else(self):
        self.play(originals=[{"blocks": {"data": "/data"}}])
        self.assertEqual(self.fork(ask=None, to="1h,2h").code, 0)
        cluster = self.there()
        # Points of a fork that the user took have the fork's labels too, and one even its name.
        fork = next(one for one in cluster["machines"].values() if one["name"] != "web")
        [point] = cluster["points"].values()
        for id, name in (("pnt_1", "kept"), ("pnt_2", fork["name"])):
            cluster["points"][id] = {**point, "id": id, "name": name, "labels": fork["labels"], "disks": []}
            cluster["guests"][id] = cluster["guests"][point["id"]]
        self.cluster.write_text(json.dumps(cluster), encoding="utf-8")
        ran = self.later("rm", "web")
        self.assertEqual((ran.code, ran.out), (0, "removed 9 things that later made from web\n"), ran)
        self.assertEqual([one["name"] for one in self.there()["points"].values()], ["kept", fork["name"]])
        # The machines are stopped before they are removed, and all that they use goes after them.
        kinds = [words[0] for words in self.commands() if words[1] == "remove"]
        self.assertEqual(kinds, ["machine"] * 2 + ["point"] + ["disk"] * 4 + ["network"] * 2)
        self.assertEqual(len(self.commands("machine", "stop")), 2)
        ran = self.later("rm", "web")
        self.assertEqual((ran.code, ran.out), (0, "removed 0 things that later made from web\n"), ran)

    def test_what_was_made_from_a_fork_goes_too(self):
        """Without the fork nobody would know by what to find it."""
        fork = self.fork(ask=None).rows[0]["name"]
        self.assertEqual(self.later("fork", fork, "--to", "2h").code, 0)
        ran = self.later("rm", "web")
        self.assertEqual((ran.code, ran.out), (0, "removed 8 things that later made from web\n"), ran)
        self.assertNothingLeft()

    def test_what_is_in_use_stays_and_is_named(self):
        self.assertEqual(self.fork(ask=None).code, 0)
        cluster = self.there()
        disk = next(disk for disk in cluster["disks"].values() if disk["name"].startswith("later-"))
        web = next(one for one in cluster["machines"].values() if one["name"] == "web")
        web["shape"]["devices"].append({"kind": "block", "name": "borrowed", "disk": disk["id"]})
        self.cluster.write_text(json.dumps(cluster), encoding="utf-8")
        ran = self.later("rm", "web")
        self.assertEqual(ran.code, 3, ran)
        self.assertIn(f"the disk {disk['name']} ({disk['id']}) stays: a machine has the disk as a block\n", ran.err)
        self.assertEqual(sum(one["name"].startswith("later-") for one in self.there()["disks"].values()), 1)

    def test_a_disk_that_its_worker_has_not_let_go_of_yet(self):
        """From virtax 0.1.22 on that is refused for a moment after its machine went (cli/src/failure.rs:329)."""
        held = {"failure": "conflict", "reason": "a worker has not let the disk go yet", "disk": "dsk_1", "worker": "worker-0"}
        self.assertEqual(self.fork(ask=None).code, 0)
        self.play(commands=[{"words": "disk remove *", "times": 2, "refuse": held}])
        ran = self.later("rm", "web")
        self.assertEqual((ran.code, ran.out, ran.err), (0, "removed 4 things that later made from web\n", ""), ran)
        self.assertNothingLeft()
        # One that is never let go of is not waited for without end.
        self.cluster.unlink()
        self.play()
        self.assertEqual(self.fork(ask=None).code, 0)
        self.play(commands=[{"words": "disk remove *", "refuse": held}])
        ran = self.later("rm", "web", limits={"let go": 0.5})
        self.assertEqual(ran.code, 3, ran)
        self.assertRegex(ran.err, r"^the disk later-\S+ \(dsk_\w+\) stays: a worker has not let the disk go yet\n$")

    def test_a_machine_that_is_gone_itself(self):
        self.assertEqual(self.fork(ask=None).code, 0)
        cluster = self.there()
        web = next(id for id, one in cluster["machines"].items() if one["name"] == "web")
        del cluster["machines"][web], cluster["guests"][web]
        self.cluster.write_text(json.dumps(cluster), encoding="utf-8")
        ran = self.refused("rm", "web", why="no machine has the id or the name web")
        self.assertIn("`vx machine list --tag later --json` has it in the label later.of", ran.err)
        ran = self.later("rm", web)
        self.assertEqual((ran.code, ran.out), (0, f"removed 4 things that later made from {web}\n"), ran)
        self.assertEqual((self.there()["machines"], self.there()["points"]), ({}, {}))


# Runs later with the fake vx in the same process, with its cluster in memory
# until the end, and by a clock that only what waits moves: a find asks vx for
# hundreds of things, and on a busy host each program takes a second to start.
INSIDE = """
import contextlib, functools, importlib.machinery, importlib.util, io, json, os, sys, time
_, path, tests, *words = sys.argv
sys.dont_write_bytecode = True
class Killed(BaseException):
    pass
class Clock:
    now, until = time.time_ns(), None
def sleep(seconds):
    # Whoever asks again and again waits longer than on a host.
    Clock.now += round(max(seconds, 0.1) * 10**9)
    if Clock.until and Clock.now > Clock.until:
        Clock.now = Clock.until
        raise Killed()
time.sleep = sleep
time.time_ns = time.monotonic_ns = lambda: Clock.now
time.time = time.monotonic = lambda: Clock.now / 10**9
sys.path.insert(0, tests)
import fake_vx
loader = importlib.machinery.SourceFileLoader("later", path)
later = importlib.util.module_from_spec(importlib.util.spec_from_loader("later", loader))
loader.exec_module(later)
class Cluster(fake_vx.Cluster):
    text, log, lock = None, [], contextlib.nullcontext()
    def read(self):
        return Cluster.text and json.loads(Cluster.text) | {"log": Cluster.log}
    def write(self, all):
        # But for its log, which grows long: this is done a thousand times.
        Cluster.log = all["log"]
        Cluster.text = json.dumps(all | {"log": []})
on_disk, fake_vx.Cluster = fake_vx.Cluster, Cluster
fake_vx.scenario = functools.cache(fake_vx.scenario)
def lines(vx, *words, said=b"", within=None, anew=False):
    own = sys.stdin, sys.stdout, sys.stderr
    sys.stdin, *printed = streams = [io.TextIOWrapper(io.BytesIO(given)) for given in (said, b"", b"")]
    sys.stdout, sys.stderr = printed
    within = within or later.LIMITS["answer"]
    Clock.until = Clock.now + round(within * 10**9)
    try:
        code = fake_vx.main(list(words))
    except Killed:
        raise later.Late(f"vx {words[0]} {words[1]} did not answer for {within:.0f} s") from None
    finally:
        sys.stdin, sys.stdout, sys.stderr = own
        Clock.until = None
    out, err = (stream.buffer.getvalue() for stream in printed)
    yield from out.splitlines(keepends=True)
    if code:
        raise later.Refused(json.loads(err.splitlines()[-1]))
later.Vx.lines = lines
code = later.main(words)
if Cluster.text:
    on_disk(os.environ["LATER_FAKE_CLUSTER"], {}, []).write(Cluster.read(None))
sys.exit(code)
"""

Try = collections.namedtuple("Try", "passed began over strode", defaults=[True])
HOUR = 3600 * S


class Search(unittest.TestCase):
    """The search by itself, in which a try is a call of a function."""

    def ends(self, *ends):
        """A try that passed, and one that failed, at these uptimes."""
        self.tries = []
        return [Try(number == 0, later.Moment(at, 0), later.Moment(at, 0)) for number, at in enumerate(ends)]

    def probe(self, fault, late=lambda: 0, takes=lambda: 0):
        """Has a check fail from `fault` on, that is begun a moment after the
        machine is there, and asked in a moment after that."""
        def tried(at):
            self.tries.append(at)
            self.assertLess(len(self.tries), 100, "it has no end")
            began = at + late()
            asked = began + takes()
            return Try(asked < fault, later.Moment(began, 0), later.Moment(asked + takes(), 0))

        return tried

    def assertBetween(self, ends, fault, wide=S):
        good, bad = ends
        self.assertEqual((good.passed, bad.passed), (True, False))
        self.assertTrue(good.began.at < fault <= bad.over.at <= good.began.at + wide, ends)
        self.assertLess(len(self.tries), 40)

    def test_a_fault_at_any_second(self):
        for number in range(1000):
            chance = random.Random(number)
            end = chance.randint(60 * S, 3 * DAY * S)
            fault = chance.randint(1, end)
            with self.subTest(end=end, fault=fault):
                self.assertBetween(later.search(*self.ends(0, end), self.probe(fault), S), fault)
                # By strides it is halved as well, and no further than it has to be.
                left = later.narrowed(*self.ends(0, end), self.probe(fault), 2 * HOUR)
                self.assertBetween(left, fault, wide=2 * HOUR)
                self.assertEqual(len(self.tries), max(0, math.ceil(math.log2(end / (2 * HOUR)))))

    def test_a_check_that_takes_hours_to_fail(self):
        """What it takes is in every stretch, and no halving makes that shorter."""
        for hours in (1, 3):
            takes = hours * HOUR // 2
            left = later.narrowed(*self.ends(0, DAY * S), self.probe(15 * HOUR, takes=lambda: takes), 2 * HOUR)
            self.assertBetween(left, 15 * HOUR, wide=(2 + hours) * HOUR)

    def test_a_machine_lives_on_between_two_orders(self):
        for slow, wide in ((0.5, 3), (5, 20)):
            for number in range(500):
                chance = random.Random(number)
                fault = chance.randint(1, DAY * S)
                with self.subTest(slow=slow, fault=fault):
                    probe = self.probe(fault, late=lambda: chance.randint(0, int(slow * S)), takes=lambda: S // 4)
                    self.assertBetween(later.search(*self.ends(0, DAY * S), probe, S), fault, wide * S)

    def exactly(self, good, bad, fault):
        """Goes exactly to the ends that strides found in a leg of a day, all in
        hours, and says which two are left, and where it went."""
        [firm], tries = self.ends(0), self.ends(good * HOUR, bad * HOUR)
        left = later.gone_exactly(firm, tries[0] if good else firm, tries[1], 24 * HOUR, self.probe(fault * HOUR))
        self.assertEqual([one and one.passed for one in left], [True, left[1] and False])
        return [one and one.over.at / HOUR for one in left], [at / HOUR for at in self.tries]

    def test_what_strides_found_is_gone_to_exactly(self):
        for name, ends, fault, left, tries in (
            ("as strides had it", (19, 20), 19.5, [19, 20], [19, 20]),
            ("an end that passed after strides is no good end", (19, 20), 5, [0, 19], [19]),
            ("a while later than after strides", (19, 20), 21, [20, 22], [19, 20, 22]),
            ("much later, and in the leg yet", (19, 20), 23, [22, 24], [19, 20, 22, 24]),
            ("later than the leg", (19, 20), 25, [24, None], [19, 20, 22, 24]),
            ("right before the leg's end, and then later", (22, 23), 25, [24, None], [22, 23, 24]),
            ("the good end was gone to exactly before", (0, 2), 1, [0, 2], [2]),
            ("the leg's end is the bad end", (23, 24), 23.5, [23, 24], [23, 24]),
            ("it had failed before the good end, once", (20, 19), 23, [21, 24], [20, 21, 24]),
        ):
            with self.subTest(name):
                self.assertEqual(self.exactly(*ends, fault), (left, tries))

    def test_what_fails_before_it_passed(self):
        """A service that ends at any time has no stretch in which it begins to."""
        passes = self.probe(250 * S)

        def probe(at):
            tried = passes(at)
            return tried if tried.passed else tried._replace(began=None, over=later.Moment(90 * S, 0))

        why = "^it fails at another time each time: at an uptime of 90.00 s, and yet it passed at 200.00 s$"
        with self.assertRaisesRegex(later.Unproven, why):
            later.search(*self.ends(0, 400 * S), probe, S)

    def all_of_it(self, probe):
        """What `later find` makes of a leg of a day that failed at its end."""
        firm, bad = self.ends(0, DAY * S)
        finder = later.Finder(None, None, {"id": ""}, "", mock.Mock())
        finder.good = finder.sure = later.Kept(None, None, 0, firm)
        finder.attempt = lambda at, *_, **more: probe(at)
        return finder.narrow(firm, bad, DAY * S)

    def test_what_cannot_be_told_ends_it(self):
        fails = self.probe(10 * HOUR)

        def probe(at):
            if len(self.tries) == last:
                raise later.Unproven("the stream broke")
            return fails(at)

        # While it is halved by strides, and when that is gone exactly.
        for last in (1, 5):
            with self.subTest(last), self.assertRaisesRegex(later.Unproven, "the stream broke"):
                self.all_of_it(probe)
            self.assertEqual(len(self.tries), last)
        # In the search there are two ends already, that hold.
        last = 9
        self.assertBetween(self.all_of_it(probe), 10 * HOUR, wide=HOUR)
        self.assertEqual(len(self.tries), last)

    def test_what_fails_by_chance_ends_all_the_same(self):
        for number in range(200):
            chance, either = random.Random(number), (self.probe(0), self.probe(2 * DAY * S))
            with self.subTest(number):
                good, bad = self.all_of_it(lambda at: chance.choice(either)(at))
                self.assertEqual((good.passed, bad and bad.passed), (True, bad and False))
                self.assertLess(len(self.tries), 60)


# What virtax has of a machine whose service ended by itself, from 0.1.21 on.
TOLD = {"wanted": "stopped", "ended": {"code": 7}}


class Ended(unittest.TestCase):
    """A machine that went off shows no clocks. When that was is told by when it
    was heard of, and neither by when it was asked for nor by when virtax has the
    machine as stopped, which may be seconds later. An answer that is lost says
    nothing of it, though: the machine may run on, and end while it is looked at."""

    def inside(self, *_, **more):
        time.sleep(0.05)
        self.heard = time.monotonic_ns()
        return later.Said("lost", None, "")

    def skip(self, *_):
        self.heard = time.monotonic_ns()
        yield later.Skipping(self.end, "", self.gone)

    def ask(self, *words, **more):
        if words == ("cluster", "pool"):
            return {"volumes": [{"size": 1 << 40}]}
        if words[:2] != ("machine", "get"):
            self.heard = time.monotonic_ns()
            raise later.Refused({"failure": "conflict", "reason": "the machine cannot do this"})
        self.phases.append(time.monotonic_ns())
        return {"phase": "running" if self.slow or len(self.phases) == 1 else "stopped", **self.more}

    def setUp(self):
        self.end, self.gone, self.more, self.slow = "OFF", 5, {}, False

    def test_when_it_was_heard_of(self):
        outcome = later.Outcome("1h", True, "", uptime=60.0, last=later.Look("", 60.0, 0, 0, 0, 0))
        there = later.Outcome("1h", True, "", uptime=60.0)
        finder = later.Finder(self, None, {"id": "", "shape": {"memory": 256 << 20}}, "", None)

        def refused():
            self.heard = time.monotonic_ns()
            raise later.refused(self, there, later.Refused({"failure": "missing", "reason": ""}))

        ways = (
            ("by a trip", lambda: later.travel(outcome, self, later.SkipRequest(5))),
            ("by an order", refused),
            ("by a capture", lambda: finder.point(outcome)),
        )
        for (name, found), (self.more, says) in itertools.product(ways, (({}, "does not say"), (TOLD, "with code 7"))):
            with self.subTest(name, says=says):
                self.phases = []
                with self.assertRaisesRegex(later.Failed, says) as failed:
                    found()
                self.assertTrue(self.heard <= failed.exception.when <= self.phases[0])
        self.phases, self.more = [], {}
        with self.assertRaises(later.Failed) as failed:
            later.look(self, "", later.Failed(""))
        # Not before virtax had it as stopped, which it said the second time.
        self.assertLessEqual(self.phases[1], failed.exception.when)

    def test_when_it_was_heard_of_though_virtax_says_how(self):
        self.more = TOLD
        outcome = later.Outcome("1h", True, "", uptime=60.0, last=later.Look("", 60.0, 0, 0, 0, 0))
        for self.end in ("OFF", "STOPPED", "GOING"):
            with self.subTest(self.end):
                self.phases = []
                with self.assertRaisesRegex(later.Failed, "with code 7") as failed:
                    later.travel(outcome, self, later.SkipRequest(5))
                self.assertTrue(self.heard <= failed.exception.when <= self.phases[0])

    def test_how_far_it_was_at_the_latest(self):
        """After the last that was heard of it a machine may have gone on, to the end of the way at the most."""
        self.more = TOLD
        for self.end, self.gone, latest in (("STOPPED", 20 * later.S, 80), ("GOING", 20 * later.S, 3660)):
            with self.subTest(self.end):
                self.phases = []
                look = later.Look("", 60.0, 0, 0, 0, 0)
                outcome = later.Outcome("1h", True, "", uptime=60.0, last=look, looked=time.monotonic_ns())
                later.judged(outcome, later.travel, self, later.SkipRequest(3600 * later.S))
                self.assertEqual((outcome.passed, outcome.gone), (False, 20 * later.S))
                self.assertTrue(latest <= outcome.over.at / later.S < latest + 5, outcome.over)

    def test_nothing_was_heard_of_how_far_it_was(self):
        """Then the service may have ended before any of its time was skipped."""
        self.more, self.end, self.gone, self.phases = TOLD, "GOING", 0, []
        look = later.Look("", 60.0, 0, 0, 0, 0)
        outcome = later.Outcome("1h", True, "", first=look, last=look, looked=time.monotonic_ns())
        with self.assertRaisesRegex(later.Unproven, "as its time began to be skipped"):
            later.travel(outcome, self, later.SkipRequest(3600 * later.S))

    def test_virtax_says_how_before_it_has_the_machine_as_stopped(self):
        """That takes until its disks are let go of, however long that is."""
        self.more, self.slow, self.phases = TOLD, True, []
        outcome = later.Outcome("1h", True, "", uptime=60.0, last=later.Look("", 60.0, 0, 0, 0, 0))
        with self.assertRaisesRegex(later.Failed, "with code 7"):
            later.travel(outcome, self, later.SkipRequest(5))


# What is said of a stretch when timers were late on the way to it.
CAVEAT = (
    "; timers fired up to 400 s late before the last good point: what the service does by a timer of its own may come"
    " up to one period of that timer earlier or later, and much earlier if it builds up each time that the timer goes"
    " off"
)


def seconds_of(date):
    return calendar.timegm(time.strptime(date, "%Y-%m-%dT%H:%M:%SZ"))


class Find(Case):
    """When a check begins to fail. All that is done takes a while, by a clock of
    its own, and the machines live on meanwhile."""

    # In the second leg of an hour, and in the third of a day.
    AGE, IN_DAYS = 60 + 3600 + 1234.567, 60 + 2 * DAY + 13 * 3600 + 1234.567

    def play(self, still=False, lives=0.15, machines=None, **scenario):
        takes = {"start_takes": 1, "capture_takes": 1.7}
        super().play(still, lives=lives, machines={"*": takes, **(machines or {})}, **scenario)

    def find(
        self, *words, until="3h", every="1h", within="5m", program=("-c", INSIDE, LATER, str(HERE)), limits=later.LIMITS
    ):
        words = ("find", "web", "--until", until, "--every", every, "--ask", ASK, "--ask-within", within, *words)
        ran = self.later(*words, program=program, limits=limits)
        ran.answer = json.loads(ran.out) if ran.out.startswith("{") else None
        return ran

    def fails(self, ran, fault, wide=3):
        """That it is the answer for a check that fails from this age of the machine on."""
        self.assertEqual(ran.code, 1, ran)
        self.assertEqual(len(ran.rows), 1)
        answer = ran.answer
        self.assertEqual((answer["verdict"], answer["failed_of_3"]), ("failed", 3), ran)
        good, bad = answer["passed_at"], answer["failed_at"]
        self.assertLess(good["uptime_s"], fault, ran)
        self.assertLessEqual(fault, bad["uptime_s"], ran)
        self.assertLess(bad["uptime_s"] - good["uptime_s"], wide, ran)
        self.assertLess(answer["point"]["uptime_s"], good["uptime_s"], ran)
        # Of the tenths of a second, that they are given in, none is left out at either end.
        first, last = (later.span(end["ahead"]) for end in (good, bad))
        self.assertGreaterEqual(last - first, round((bad["uptime_s"] - good["uptime_s"]) * S), ran)
        self.assertIn(f"begins to fail between +{good['ahead']} and +{bad['ahead']}, in 3 of 3 tries:", ran.err)
        return answer

    def assertOnlyThePointLeft(self, answer):
        cluster = self.there()
        self.assertEqual([machine["name"] for machine in cluster["machines"].values()], ["web"])
        self.assertEqual([network["name"] for network in cluster["networks"].values()], ["lab"])
        [point] = cluster["points"].values()
        self.assertEqual((point["id"], point["name"]), (answer["point"]["id"], answer["point"]["name"]))
        self.assertEqual([disk["name"] for disk in cluster["disks"].values() if not disk["frozen"]], ["web-boot"])
        self.assertEqual(sum(disk["frozen"] for disk in cluster["disks"].values()), len(point["disks"]))
        return cluster["guests"][point["id"]]

    def test_a_fault_at_a_hidden_second(self):
        self.play(**fate(check=[{"from": self.IN_DAYS, "says": SILENT, "code": 1}]))
        answer = self.fails(self.find("--json", until="4d", every="1d"), self.IN_DAYS)
        self.assertEqual((answer["why"], answer["said"], answer["late_timers_ruled_out"]), (SILENT, SILENT, True))
        kept = self.assertOnlyThePointLeft(answer)
        # All dates are the machine's own.
        ahead = kept["date"] / S - kept["age"] / S
        for end in ("passed_at", "failed_at"):
            date = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ahead + answer[end]["uptime_s"]))
            self.assertLessEqual(abs(seconds_of(date) - seconds_of(answer[end]["date_inside"])), 1)
        self.assertLess(seconds_of(answer["passed_at"]["date_inside"]), ahead + self.IN_DAYS)
        self.assertLessEqual(ahead + self.IN_DAYS, seconds_of(answer["failed_at"]["date_inside"]) + 1)
        self.assertEqual(self.later("rm", "web").code, 0)
        self.assertNothingLeft()

    def test_a_fault_at_a_hidden_date(self):
        """All tries go on from a point that has its own time: else each would
        have the date of the host, which goes on meanwhile."""
        date = int(time.time() + 0.4 * 3600)
        self.play(**fate(check=[{"dated": date, "code": 1}]))
        ran = self.find("--json")
        self.assertEqual(ran.code, 1, ran)
        good, bad = (seconds_of(ran.answer[end]["date_inside"]) for end in ("passed_at", "failed_at"))
        self.assertTrue(good < date <= bad <= good + 4, ran)
        calls = [entry for entry in self.there()["log"] if entry["words"][1] in ("call", "capture")]
        self.assertEqual([entry["words"][1] for entry in calls[:3]], ["capture", "call", "capture"])
        self.assertEqual((calls[1]["asked"]["span_ns"], calls[1]["asked"]["stride_ns"]), (S, 0))
        self.assertTrue(ran.answer["late_timers_ruled_out"])

    def test_a_point_that_leaves_the_time_to_see_how_it_fails(self):
        """The last good point is well before the fault, however long a point
        takes, and a check that is slow to begin with fails in no copy for it."""
        slow = {"times": 4, "code": 1}
        for fault in (60 + 1234.5, 60 + 3600 + 77.7, 60 + 2 * 3600 + 3333.3):
            for keys in ({"capture_takes": 60}, {"check": [slow, {"from": fault, "code": 1}]}):
                with self.subTest(fault=fault, keys=keys):
                    self.cluster.unlink(missing_ok=True)
                    self.play(**fate(**{"check": [{"from": fault, "code": 1}], **keys}))
                    kept = self.assertOnlyThePointLeft(self.fails(self.find("--json"), fault))
                    # And not much farther than it has to be.
                    takes = keys.get("capture_takes", 1.7) + 5
                    self.assertTrue(10 < fault - kept["age"] / S < 2 * (10 + takes), kept)

    def test_no_copy_is_asked_later_than_its_row_says(self):
        """It lives on while a point of it is kept, which may take minutes."""
        for takes in (20, 200):
            with self.subTest(takes):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(check=[{"from": self.AGE, "code": 1}], capture_takes=takes))
                ran = self.find("--json")
                passed = self.fails(ran, self.AGE)["passed_at"]
                _, *rows = re.findall(r"(?m)^\+(\S+): reached in .*; date inside (\S+) (\S+);", ran.err)
                self.assertGreater(len(rows), 10, ran)
                for ahead, day, hour in rows:
                    later_on = seconds_of(f"{day}T{hour}Z") - seconds_of(passed["date_inside"])
                    self.assertAlmostEqual(later_on, (later.span(ahead) - later.span(passed["ahead"])) / S, delta=3)

    def test_a_check_that_takes_long(self):
        """The stretch is wider by what the check takes, and a copy has the time for one before the fault."""
        for takes in (1.5, 12):
            with self.subTest(takes):
                self.cluster.unlink(missing_ok=True)
                rules = [{"from": self.AGE, "code": 1, "takes": takes}, {"ask": ASK, "takes": takes}]
                self.play(**fate(check=rules))
                kept = self.assertOnlyThePointLeft(self.fails(self.find("--json"), self.AGE, wide=1.5 + takes))
                self.assertGreater(self.AGE - kept["age"] / S, 10 + takes)

    def test_a_check_that_hangs_from_the_fault_on(self):
        """It has failed when its time is over, and the stretch is as wide as that."""
        self.play(**fate(check=[{"from": self.AGE, "takes": 600}]))
        self.assertOnlyThePointLeft(self.fails(self.find("--json"), self.AGE, wide=300 + 3))

    def test_the_ends_are_not_nearer_than_what_was_seen(self):
        """A check looks at its machine a moment after it was begun, and it is
        known a moment later still that it failed. A fault may lie in between."""
        def told(fault):
            self.cluster.unlink(missing_ok=True)
            self.play(**fate(check=[{"from": fault, "code": 1}]))
            answer = self.fails(self.find("--json"), fault)
            return [answer[end]["uptime_s"] for end in ("passed_at", "failed_at")]

        good, bad = told(self.AGE)
        # The clocks go on by 0.15 s from a look to the check, and by as much to
        # the next look. These two lie between a check and its nearer look if
        # one of the ends is told by the wrong look.
        told(good - 0.09)
        told(bad + 0.09)

    def test_how_much_is_there_at_any_time(self):
        self.play(**fate(check=[{"from": self.AGE, "code": 1}]))
        self.fails(self.find("--json"), self.AGE)
        log = self.there()["log"]
        most = {key: max(entry[key] for entry in log) for key in ("machines", "running", "points", "disks", "networks")}
        # The machine itself, and one copy. The points are the last good one, the last before which no timer fired
        # late, and one until it is known whether it is good.
        self.assertEqual(most, {"machines": 2, "running": 2, "points": 3, "disks": 2, "networks": 2})
        # The last good point of the legs is there until the way from day 0 is gone, and then all come from one point.
        points = [entry["points"] for entry in log if entry["words"][:2] == ["machine", "create"]]
        self.assertEqual((points[:6], set(points[6:])), ([1, 1, 2, 2, 2, 2], {1}))

    def test_a_fault_that_goes_when_somebody_asks(self):
        """A service may fail only when nobody has come for long, and be well again once somebody has. No copy that was
        asked goes on, and no point is taken of one."""
        for alone, until, every in ((3600 + 1234.5, "3h", "1h"), (2 * DAY + 13 * 3600 + 1234.5, "4d", "1d")):
            with self.subTest(alone):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(check=[{"unasked": alone, "code": 1}]))
                ran = self.find("--json", until=until, every=every)
                self.assertEqual(ran.code, 1, ran)
                # The last that was asked is the first copy, on day 0.
                asked = self.assertOnlyThePointLeft(ran.answer)["asked"] / S
                self.assertAlmostEqual(asked, 61, delta=2)
                self.fails(ran, asked + alone)
                # One that was asked shortly before passes there, and that tells what kind of a fault it is.
                self.assertIs(ran.answer["only_when_nobody_asks"], True)
                self.assertRegex(ran.answer["why"], r"; a copy that was asked \d\d s before that passed there, so it")
        self.cluster.unlink()
        self.play(**fate(check=[{"from": self.AGE, "code": 1}]))
        ran = self.find("--json")
        self.assertIs(self.fails(ran, self.AGE)["only_when_nobody_asks"], False)
        self.assertNotIn("nobody asks", ran.answer["why"])

    def test_a_fault_that_goes_when_somebody_asks_and_slow_copies(self):
        """A copy that is well only at its second question has all be asked at their beginning. That hides such a fault,
        and so it is no 0 without a word."""
        quiet, once = {"unasked": 3600 + 1234.5, "code": 1, "says": "expired"}, {"times": 1, "code": 1}
        self.play(machines={"later-*": {"check": [quiet]}, "later-*-copy-4": {"check": [once, quiet]}})
        ran = self.find("--json")
        self.assertEqual((ran.code, ran.answer["verdict"]), (3, "unproven"), ran)
        self.assertRegex(ran.answer["why"], (
            r"^it failed at \+2h\S*s \(uptime 726\d s\): expired; and passed there in a copy that was asked at its"
            r" beginning\. Either"
        ))
        self.assertNothingLeft()
        self.cluster.unlink()
        self.play(machines={"later-*": {"check": [quiet]}, "later-*-copy-1": {"check": [once, quiet]}})
        ran = self.find("--json")
        self.assertEqual(ran.code, 0, ran)
        self.assertIn("; copies were slow to pass and so were asked at their beginning too: ", ran.answer["why"])

    def test_the_second_comparison_cannot_be_told(self):
        self.play(**fate(check=[{"from": self.AGE, "code": 1}]))
        self.find("--json")
        number = len(self.commands("machine", "create")) - 4
        self.cluster.unlink()
        fault = {"check": [{"from": self.AGE, "code": 1}]}
        self.play(machines={"later-*": fault, f"later-*-copy-{number}": {"start": "called off"}})
        ran = self.find("--json")
        self.assertEqual((ran.code, ran.answer["failed_of_3"]), (3, 3), ran)
        self.assertRegex(ran.answer["why"], (
            r"^whether a copy of the last good point is well at all cannot be told: the fork was not started"
        ))
        self.assertOnlyThePointLeft(ran.answer)

    def test_whether_it_shows_only_when_nobody_asks_cannot_be_told(self):
        """The stretch is known all the same, and nothing is said that nobody knows."""
        fault = fate(check=[{"unasked": 3600 + 1234.5, "code": 1}])
        self.play(**fault)
        self.find("--json", until="3h", every="1h")
        number = len(self.commands("machine", "create")) - 4
        busy = {"failure": "conflict", "reason": "the machine's processors are throttled"}
        away = {"failure": "unavailable", "reason": "no control node answers"}
        for refusal, words in ((busy, "refused: .*throttled"), (away, "no control node answers")):
            with self.subTest(refusal["reason"]):
                self.cluster.unlink()
                order = f"machine call later-*-copy-{number} *"
                self.play(commands=[{"words": order, "refuse": refusal}], **fault)
                ran = self.find("--json", until="3h", every="1h")
                self.fails(ran, self.assertOnlyThePointLeft(ran.answer)["asked"] / S + 3600 + 1234.5)
                self.assertIs(ran.answer["only_when_nobody_asks"], None)
                self.assertRegex(ran.answer["why"], (
                    rf"; whether it shows only when nobody asks for long cannot be told: [^;]*{words}"
                ))
                self.assertNotIn("a copy that was asked", ran.answer["why"])

    def test_steps_do_not_work(self):
        """The first copy goes a second only, which is no way for steps, and the second goes by them."""
        held = {"later-*-copy-2": {"trips": [{"times": 1, "end": "NO_PROGRESS"}]}}
        self.play(machines=held)
        ran = self.find("--json", until="3d", every="1d")
        self.assertEqual(ran.code, 3, ran)
        self.assertRegex(ran.answer["why"], "NO_PROGRESS: .*; --exactly goes from timer to timer, which is slower$")
        self.cluster.unlink()
        self.play(machines=held)
        ran = self.find("--json", "--exactly", until="3d", every="1d")
        self.assertNotIn("--exactly", ran.answer["why"])

    def test_copies_that_need_a_while_to_be_well(self):
        """What fails then does not fail for the time, and each copy is waited for once that is known."""
        fault, slow = {"from": self.AGE, "code": 1}, {"times": 2, "code": 1}
        self.play(machines={"later-*": {"check": [slow, fault]}, "later-*-copy-1": {"check": [fault]}})
        ran = self.find("--json")
        self.assertOnlyThePointLeft(self.fails(ran, self.AGE))
        self.assertIn("\nA copy passed the check only at try 3. So each is asked at its beginning too, until it passes:"
                      " a fault that asking puts right is not found.\n", ran.err)
        self.assertEqual(ran.err.count("A copy passed the check only at try"), 1, ran)

    def test_how_the_way_is_gone(self):
        self.play(**fate(check=[{"from": self.IN_DAYS, "code": 1}]))
        self.fails(self.find("--json", until="4d", every="1d"), self.IN_DAYS)
        asked = [entry["asked"] for entry in self.there()["log"] if "asked" in entry]
        spans = [(round(one["span_ns"] / S), one["stride_ns"] // S) for one in asked]
        # A leg goes by strides, then has what was late settle, and then to its check from a point.
        self.assertEqual(spans[0], (1, 0))
        for leg in range(3):
            by_strides, settling, last = spans[1 + 3 * leg : 4 + 3 * leg]
            # All but the first go from a point that was as long before the end of a leg.
            self.assertAlmostEqual(by_strides[0], DAY - 400 - 15 * (leg == 0), delta=5)
            self.assertEqual((by_strides[1], settling), (400, (400, 0)))
            self.assertTrue(5 <= last[0] <= 10 and last[1] == 0, last)
        # Halved by strides to two hours, and from there on all is exact.
        strides = [stride for _, stride in spans[10:]]
        self.assertEqual(strides[:8], [400, 0] * 4)
        self.assertEqual(set(strides[8:]), {0})
        # First all the way from day 0 to the last good end and on to the first bad one, with a point on the way to
        # each, and then from the last good point.
        orders, fault = [words[2] for words in self.commands("machine", "call")], self.IN_DAYS - 60
        self.assertEqual([orders.index(copy) for copy in orders[18:22]], [18, 18, 20, 20])
        exact = [span for span, _ in spans[18:]]
        self.assertTrue(fault - 2 * 3600 < sum(exact[:2]) < fault < sum(exact[:4]) < fault + 2 * 3600, exact)
        self.assertLess(sum(exact[4:]), 3 * 3600)
        # The last stretch is gone by two copies more to each of its ends, the first 3 s before it.
        self.assertEqual([orders.count(copy) for copy in orders[-4:]], [1] * 4)
        self.assertTrue(all(3 <= end - begin <= 6 for begin, end in zip(exact[-4::2], exact[-3::2])), exact)
        # Three legs and the first second, some 18 halvings, the repeats, and two that were asked at once.
        self.assertLess(len(self.commands("machine", "create")), 30)
        # And no point where the one that there is would do: each adds a layer.
        self.assertLess(len(self.commands("machine", "capture")), 18)

    def test_a_service_that_does_not_go_on(self):
        # It may end on a trip, or while the copy lives on before one.
        ended, again = (later.ENDED, later.STOPPED), ("the service was started again on the way",)
        for does, why in (("exits", ended), ("restarts", again)):
            with self.subTest(does):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(service=[{"at": self.AGE, "does": does}]))
                answer = self.fails(self.find("--json"), self.AGE)
                self.assertIn(answer["why"], why)
                self.assertOnlyThePointLeft(answer)

    def looped(self, every, fault, does):
        """A service that looks whether there is a fault by a timer of its own, and then does this, or turns ill."""
        keys = {"service": [{"at": fault, "does": does}]}
        if does == "turns ill":
            keys = {"check": [{"noticed": fault, "says": SILENT, "code": 1}]}
        self.cluster.unlink(missing_ok=True)
        self.play(machines={"web": {"loop": every}, "later-*": {"loop": every, **keys}})

    def noticed(self, does):
        """That it is told when it does so where no timer was late: after strides it is at another moment. In the first
        leg that is before, at the end of a stride, and in a later one its timer was late already in those before."""
        for every, fault, until, leg in (
            (30, 1655, "3h", "1h"), (300, 450, "3h", "1h"),
            (30, self.AGE, "3h", "1h"), (300, self.IN_DAYS - DAY, "2d", "1d"),
        ):
            with self.subTest(every=every, fault=fault):
                self.looped(every, fault, does)
                answer = self.fails(self.find("--json", until=until, every=leg), math.ceil(fault / every) * every)
                self.assertIs(answer["late_timers_ruled_out"], True)
                self.assertNotIn("late", answer["why"])
                self.assertOnlyThePointLeft(answer)

    def test_a_service_that_ends_when_it_notices(self):
        self.noticed("exits")

    def test_a_service_that_begins_again_when_it_notices(self):
        self.noticed("restarts")

    def test_a_service_that_turns_ill_when_it_notices(self):
        self.noticed("turns ill")

    def test_a_service_that_notices_far_ahead(self):
        """The timer was late in the legs before, and what is told holds for the way on from the last good point."""
        fault = self.IN_DAYS + 2 * DAY
        for every, does in ((30, "turns ill"), (300, "exits"), (300, "restarts")):
            with self.subTest(every=every, does=does):
                self.looped(every, fault, does)
                ran = self.find("--json", until="5d", every="1d")
                self.assertEqual(ran.code, 1, ran)
                ticked = self.assertOnlyThePointLeft(ran.answer)["ticked"] / S
                answer = self.fails(ran, ticked + math.ceil((fault - ticked) / every) * every)
                self.assertIs(answer["late_timers_ruled_out"], False)
                self.assertTrue(answer["why"].endswith(CAVEAT), ran)

    def test_a_service_that_begins_again_between_two_looks(self):
        """As it does here right after the first look from a time on: the look at
        a copy before it is captured, as a rule, and not at its check."""
        fault = 60 + 3600 + 1500
        self.play(**fate(check=[{"looks": True, "from": fault, "times": 1, "does": "restarts"}]))
        answer = self.fails(self.find("--json"), fault)
        self.assertEqual(answer["why"], "the service was started again on the way")

    def test_a_service_that_is_gone_for_a_second(self):
        """Until it begins again, init is the first process, which began long ago."""
        for age in (self.AGE, self.AGE + 777.3, self.AGE + 1111.8):
            with self.subTest(age):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(service=[{"at": age, "does": "restarts"}], again_takes=1))
                self.fails(self.find("--json"), age)

    def test_a_machine_that_virtax_has_as_running_for_long_after_its_end(self):
        """When it ended is told by when that was heard, and not by when virtax had it as stopped."""
        self.play(**fate(service=[{"at": self.AGE, "does": "exits"}], once_ended="ending"), lives=0.3)
        self.fails(self.find("--json"), self.AGE)

    def test_a_service_that_ends_where_vx_is_slow(self):
        """The last copies come to the stretch without a trip then, and that they passed right before it counts."""
        # The second ends between the last look at it and the order to skip.
        for at, until, every in ((414.455, "6m", "30s"), (60 + 6 * 3600, "6h", "12h")):
            with self.subTest(until):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(service=[{"at": at, "does": "exits"}]), lives=3)
                self.fails(self.find("--json", until=until, every=every), at, wide=31)

    def test_a_service_that_ends_as_it_is_captured(self):
        """That no point comes of it is no riddle, but a failure like any other."""
        fault = 60 + 2 * 3600 - 14
        self.play(**fate(service=[{"at": fault, "does": "exits"}], capture_takes=6))
        self.fails(self.find("--json"), fault)
        self.assertIn(["point", "wait"], [entry["words"][:2] for entry in self.there()["log"] if "failed" in entry])

    def test_nothing_is_found(self):
        ran = self.find("--json", until="2d12h", every="1d")
        self.assertEqual((ran.code, ran.answer["verdict"]), (0, "passed"), ran)
        passed = (
            "checked every 1d, all passed; timers on the way fired up to 400 s late, so what the service does by a"
            " timer of its own may still come before --until, and one that takes a late timer for a changed clock may not"
            " have got that far: --exactly leaves out both"
        )
        self.assertEqual((ran.answer["why"], ran.answer["late_timers_ruled_out"]), (passed, False))
        self.assertEqual((ran.answer["failed_at"], ran.answer["point"]), (None, None))
        self.assertAlmostEqual(ran.answer["passed_at"]["uptime_s"], 60 + 2.5 * DAY, delta=5)
        self.assertNothingLeft()
        # The last two hours are gone as `later fork` goes them.
        asked = [entry["asked"] for entry in self.there()["log"] if "asked" in entry]
        self.assertEqual([one["stride_ns"] // S for one in asked[-6:]], [400, 0, 0] * 2)
        self.assertEqual([one["span_ns"] / S for one in asked[-5::3]], [400, 2 * 3600])
        self.cluster.unlink()
        ran = self.find(until="2d12h", every="1d")
        self.assertEqual(ran.code, 0, ran)
        lines = ran.out.splitlines()
        rows = [line.split(":")[0] for line in lines if line.startswith("+")]
        self.assertEqual(rows, ["+1s", "+1d", "+2d", "+2d12h"])
        self.assertEqual(lines[-1], passed)
        self.assertIn(
            "\nEach leg goes in steps of 400 s (timers on the way fire late), and its last 6m40s exactly; the last leg"
            " its last 2h.\n",
            ran.out,
        )
        # Where no leg went by steps, nothing is said of them.
        for until, every, legs in (("1h", "1d", "1h"), ("20m", "400s", "6m40s")):
            with self.subTest(until):
                self.cluster.unlink()
                ran = self.find("--json", until=until, every=every)
                self.assertEqual((ran.code, ran.answer["why"]), (0, f"checked every {legs}, all passed"), ran)
                self.assertIs(ran.answer["late_timers_ruled_out"], True)
                self.assertNotIn("timers", ran.err)
        # And where the first was too short for a point, it is said all the same.
        self.cluster.unlink()
        self.play(**fate(check=[{"ask": ASK, "takes": 600}]))
        ran = self.find("--json", until="1h", every="20m", within="15m")
        self.assertEqual((ran.code, len(self.commands("machine", "capture"))), (0, 4), ran)
        self.assertIs(ran.answer["late_timers_ruled_out"], False)
        self.assertIn("; timers on the way fired up to 400 s late", ran.answer["why"])

    def test_legs_too_short_for_the_check(self):
        """A copy still answers when the next leg ends. So legs are as long as it needs, and rows say where it was."""
        self.play(**fate(check=[{"ask": ASK, "takes": 90}]))
        for until, last in (("10m", "10m"), ("1m30s", None)):
            with self.subTest(until):
                self.cluster.unlink(missing_ok=True)
                ran = self.find("--json", until=until, every="1m")
                self.assertEqual(ran.code, 0, ran)
                every = later.span(ran.answer["every"]) / S
                self.assertTrue(180 < every < 195, ran)
                self.assertEqual(ran.answer["until"], last or ran.answer["every"], ran)
                self.assertIn(f" take so long that legs are {ran.answer['every']} long, and not 1m.\n", ran.err)
                rows = [later.span(row) / S for row in re.findall(r"(?m)^\+(\S+): reached in", ran.err)]
                self.assertEqual(rows[1:], [*(every * leg for leg in range(1, len(rows) - 1)), rows[-1]], ran)
                asked = later.span(ran.answer["passed_at"]["ahead"]) / S
                self.assertTrue(rows[-1] <= asked <= rows[-1] + 2, ran)

    def test_what_only_late_timers_do(self):
        """It is looked at up to --until, as an exact way may come to it later, but no farther ahead than three days."""
        at_once = {"service": [{"at": 3 * 3600, "strode": 3 * 3600, "does": "exits"}]}
        much_later = {"check": [{"from": 20 * 3600, "strode": 3 * 3600, "code": 1}]}
        far = {"check": [{"strode": 3.3 * DAY, "code": 1}]}
        all_of_it, end_of_it = "its way", "the way on from the last good point"
        beyond = "; farther ahead nothing was gone exactly"
        for name, legs, keys, first, last, way, more in (
            ("at once", ("2d", "1d"), at_once, 3 * 3600, "2d", all_of_it, ""),
            ("much later", ("2d", "1d"), much_later, 20 * 3600, "2d", all_of_it, ""),
            # The last good point of the legs has it in it, and all that goes on from there fails.
            ("legs later", ("1d", "6h"), much_later, 20 * 3600, "1d", all_of_it, ""),
            ("with much left", ("4d", "1d12h"), at_once, 3 * 3600, "3d", all_of_it, beyond),
            ("and three days within a leg", ("4d", "2d"), at_once, 3 * 3600, "3d", all_of_it, beyond),
            ("far ahead", ("5d", "1d"), far, 3.3 * DAY, "4d", end_of_it, beyond),
        ):
            with self.subTest(name):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(**keys))
                ran = self.find("--json", until=legs[0], every=legs[1])
                self.assertEqual((ran.code, ran.answer["verdict"]), (3, "unproven"), ran)
                why = re.fullmatch(
                    r"only after timers that fired late, or only for a moment, as far as was seen: it failed at"
                    r" \+(\S+) \(uptime (\d+) s\), and when (.*) is gone exactly it passes up to"
                    r" \+(\S+) \(uptime (\d+) s\)(.*)",
                    ran.answer["why"],
                )
                self.assertTrue(why, ran)
                failed, there = int(why[2]), int(why[5])
                self.assertTrue(first <= failed <= first + 2 * 3600 + 5, ran)
                self.assertEqual((why[3], why[4], why[6]), (way, last, more), ran)
                self.assertAlmostEqual(there, 60 + later.span(last) / S, delta=5)
                self.assertAlmostEqual(failed, 60 + later.span(why[1]) / S, delta=5)
                self.assertIs(ran.answer["late_timers_ruled_out"], False)
                self.assertIn(f"later: {ran.answer['why']}\n", ran.err)
                self.assertNothingLeft()

    def test_a_fault_in_a_leg_after_what_late_timers_did(self):
        """The legs go on from where the exact copy passed, and all of them exactly: one that dies of a late timer would
        else always hide its fault, and one that looks once an hour finds it in the next leg."""
        late = {"strode": 60 + 3000, "from": 60 + 3000, "code": 1}
        for name, fault, legs, by_strides in (
            # A leg, and one with four halvings of a day.
            ("another one", 60 + 2 * 3600 + 600, ("3h", "1h"), 1),
            ("the same, noticed later", 24 * 3607, ("3d", "1d"), 5),
        ):
            with self.subTest(name):
                self.looped(3607, 60 + DAY - 3050, "turns ill")
                if by_strides == 1:
                    self.play(**fate(check=[{"from": fault, "code": 1}, late]))
                ran = self.find("--json", until=legs[0], every=legs[1])
                answer = self.fails(ran, fault)
                self.assertIs(answer["late_timers_ruled_out"], True)
                self.assertNotIn("timers", answer["why"])
                self.assertIn("The legs go on from there", ran.err)
                self.assertOnlyThePointLeft(answer)
                strides = [one["asked"]["stride_ns"] for one in self.there()["log"] if "asked" in one]
                self.assertEqual(strides.count(400 * S), by_strides)

    def test_a_fault_in_a_leg_that_goes_beyond_three_days(self):
        """The leg ends there then, and what comes in it before is found."""
        fault = 60 + 2.25 * DAY
        late = {"strode": 60 + 3000, "from": 60 + 3000, "code": 1}
        self.play(**fate(check=[{"from": fault, "code": 1}, late]))
        ran = self.find("--json", until="4d", every="2d")
        self.assertIs(self.fails(ran, fault)["late_timers_ruled_out"], True)
        self.assertIn("\n+3d: ", ran.err)
        self.assertNotIn("\n+4d: ", ran.err)

    def test_a_fault_in_a_leg_after_day_0_could_not_be_gone(self):
        """The copy that passed exactly from the last good point goes on all the same."""
        fault, legs = 160000, {"until": "2d", "every": "12h"}
        ill = {"check": [{"from": fault, "code": 1}, {"strode": 100000, "from": 100000, "code": 1}]}
        for ruled_out in (True, False):
            with self.subTest(ruled_out):
                self.cluster.unlink(missing_ok=True)
                self.play(machines={"later-*": ill, **({} if ruled_out else {first: {"start": "waits"}})})
                ran = self.find("--json", **legs)
                self.assertIs(self.fails(ran, fault)["late_timers_ruled_out"], ruled_out)
                self.assertIn("The legs go on from there", ran.err)
                self.assertEqual("That cannot be done" in ran.err, not ruled_out)
                first, _ = self.longest_exact()

    def test_what_cannot_be_told_after_what_late_timers_did(self):
        """What strides showed is said all the same."""
        late, broken = {"strode": 60 + 3000, "code": 1}, {"from": 60 + 2 * 3600, "end": "BROKEN", "why": "a bug"}
        self.play(**fate(check=[late], trips=[broken]))
        ran = self.find("--json")
        self.assertEqual(ran.code, 3, ran)
        self.assertRegex(ran.answer["why"], (
            r"^only after timers that fired late, .* it passes up to \+2h \(uptime \d+ s\); farther ahead it cannot be"
            r" told: the trip ended with BROKEN: a bug$"
        ))

    def test_a_check_so_long_that_a_leg_has_no_point(self):
        """The copy that passed went there by strides, though no new point says so."""
        late = {"strode": 1300, "takes": 600}
        self.play(**fate(check=[
            {**late, "from": 7300, "code": 1}, {**late, "ask": ASK}, {"from": 1700, "code": 1, "takes": 600},
            {"ask": ASK, "takes": 600},
        ]))
        answer = self.fails(self.find("--json", every="30m", within="15m"), 1700, wide=603)
        self.assertIs(answer["late_timers_ruled_out"], True)

    def test_a_check_that_takes_longer_than_before(self):
        """The last leg is gone by a new copy then, and exactly. What passed before it went by strides all the same."""
        late = {"strode": 1960, "ask": ASK, "takes": 600}
        self.play(**fate(check=[
            {**late, "from": 2300, "times": 1, "takes": 1500}, late, {"from": 2000, "code": 1, "takes": 600},
            {"ask": ASK, "takes": 600},
        ]))
        answer = self.fails(self.find("--json", until="1h", every="2m", within="30m"), 2000, wide=603)
        self.assertIs(answer["late_timers_ruled_out"], True)

    def test_a_check_so_long_that_it_is_far_from_its_point(self):
        """The way from a point to the check that shows it to be good is exact, however long: it is not gone again."""
        end = 60 + 4 * DAY
        late = {"strode": end - 500, "takes": 600}
        self.play(**fate(check=[
            {**late, "from": end + 9 * 3600, "code": 1}, {**late, "ask": ASK},
            {"from": end - 100, "code": 1, "takes": 600}, {"ask": ASK, "takes": 600},
        ]))
        self.fails(self.find("--json", until="5d", every="1d", within="15m"), end - 100, wide=603)

    def longest_exact(self):
        """The names of the copy that went all the way from day 0 exactly, and of the one after it."""
        log = self.there()["log"]
        orders = [entry for entry in log if "asked" in entry and not entry["asked"]["stride_ns"]]
        longest = max(orders, key=lambda entry: entry["asked"]["span_ns"])
        made = [entry for entry in log[: log.index(longest)] if entry["words"][:2] == ["machine", "create"]]
        return [f"later-*-copy-{len(made) + more}" for more in (0, 1)]

    def test_the_way_from_day_0_cannot_be_gone(self):
        """Then it goes on from the last good point of the legs, as it does far ahead."""
        fault = 60 + 1.2 * DAY
        ill, legs = {"check": [{"from": fault, "code": 1}]}, {"until": "2d", "every": "12h"}
        self.play(**fate(**ill))
        self.fails(self.find("--json", **legs), fault)
        first, second = self.longest_exact()
        slow = {"trips": [{"end": "OUT_OF_TIME", "why": "1800 s are over"}]}
        for name, keys, why in (
            ("it takes too long", slow, "the trip ended with OUT_OF_TIME: 1800 s are over"),
            ("the copy does not start", {"start": "waits"}, "the fork did not run within 90 s: "),
            ("no point of it is kept", {"capture": "fails"}, ""),
        ):
            with self.subTest(name):
                self.cluster.unlink()
                self.play(machines={"later-*": ill, first: keys})
                ran = self.find("--json", **legs)
                answer = self.fails(ran, fault)
                self.assertIs(answer["late_timers_ruled_out"], False)
                self.assertIn(f"\nThat cannot be done: {why}", ran.err)
                self.assertIn("The way on from the last good point is now gone exactly", ran.err)
                self.assertOnlyThePointLeft(answer)
        self.cluster.unlink()
        self.play(machines={"later-*": ill, first: slow, second: slow})
        ran = self.find("--json", **legs)
        self.assertEqual((ran.code, ran.answer["point"]), (3, None), ran)
        why = re.fullmatch(r"the trip ended with OUT_OF_TIME: 1800 s are over; after strides it begins to fail between"
                           r" \+(\S+) and \+(\S+)", ran.answer["why"])
        self.assertTrue(why, ran)
        good, bad = (60 + later.span(ahead) / S for ahead in why.groups())
        self.assertTrue(good < fault <= bad <= good + 2 * 3600 + 5, ran)
        self.assertNothingLeft()

    def test_what_late_timers_put_off(self):
        """As what comes with every so many ticks of a timer, of which strides leave out most."""
        fault = 5 * 3600
        self.play(**fate(check=[
            {"from": 60 + 20 * 3600, "code": 1}, {"strode": 3 * 3600, "code": 0}, {"from": fault, "code": 1},
        ]))
        answer = self.fails(self.find("--json", until="1d", every="6h"), fault)
        self.assertIs(answer["late_timers_ruled_out"], True)
        self.assertOnlyThePointLeft(answer)

    def test_what_fails_far_ahead(self):
        """All the way from day 0 is then too far for an exact way, and it is said what may be."""
        fault = self.IN_DAYS + DAY
        self.play(**fate(check=[{"from": fault, "says": SILENT, "code": 1}]))
        ran = self.find("--json", until="4d", every="1d")
        answer = self.fails(ran, fault)
        self.assertFalse(answer["late_timers_ruled_out"])
        self.assertEqual(answer["why"], SILENT + CAVEAT)
        self.assertTrue(ran.err.endswith(f"FAILED: {SILENT}{CAVEAT}\n"), ran)
        log = self.there()["log"]
        self.assertLess(max(one["asked"]["span_ns"] for one in log if "asked" in one), DAY * S)
        # The point from which it would go is let go of as soon as that is known.
        self.assertEqual([one["points"] for one in log if one["words"][:2] == ["machine", "create"]][-1], 1)
        # A leg that was gone exactly is not gone twice.
        fault = 60 + 4 * DAY + 100
        self.cluster.unlink()
        self.play(**fate(check=[{"from": fault, "code": 1}]))
        ran = self.find("--json", until="4d5m", every="1d")
        self.assertTrue(self.fails(ran, fault)["why"].endswith(CAVEAT), ran)
        self.assertNotIn("Strides told where to look", ran.err)

    def test_what_fails_but_once(self):
        """A chance failure is not blamed on timers alone, and not at all where none was late."""
        once = {"from": 60 + 2 * 900, "times": 1, "code": 1}
        self.play(machines={"later-*-copy-2": {"check": [once]}})
        ran = self.find("--json")
        self.assertEqual(ran.code, 3, ran)
        self.assertRegex(ran.answer["why"], (
            r"^only after timers that fired late, or only for a moment, as far as was seen: it failed at"
            r" \+1h[\d.]*s? \(uptime 366\d s\), and when its way is gone exactly it passes up to \+3h"
            r" \(uptime 1086\d s\)$"
        ))
        self.cluster.unlink()
        self.play(machines={"later-*-copy-7": {"check": [once]}})
        ran = self.find("--json", until="1h", every="5m")
        self.assertEqual((ran.code, ran.answer["failed_of_3"]), (3, 1), ran)
        self.assertNotIn("timers", ran.err)
        self.assertOnlyThePointLeft(ran.answer)

    def test_short_legs_are_exact(self):
        self.play(**fate(check=[{"from": 480.5, "code": 1}]))
        ran = self.find("--json", until="20m", every="5m")
        self.assertTrue(self.fails(ran, 480.5)["late_timers_ruled_out"])
        self.assertNotIn("timers", ran.err)
        self.assertEqual({one["asked"]["stride_ns"] for one in self.there()["log"] if "asked" in one}, {0})

    def test_all_the_way_exactly(self):
        """What keeps a time of its own when timers fire late is never seen to fail by strides."""
        fault = 60 + 2 * DAY + 5000
        for words, code in (((), 0), (("--exactly",), 1)):
            with self.subTest(words):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(check=[{"counted": fault, "code": 1}]))
                ran = self.find("--json", *words, until="4d", every="1d")
                if code:
                    self.assertIs(self.fails(ran, fault)["late_timers_ruled_out"], True)
                    self.assertNotIn("timers", ran.err)
                    self.assertEqual({one["asked"]["stride_ns"] for one in self.there()["log"] if "asked" in one}, {0})
                else:
                    self.assertEqual((ran.code, ran.answer["late_timers_ruled_out"]), (0, False), ran)
                    self.assertIn("timers on the way fired up to 400 s late", ran.answer["why"])

    def longest_exact_way(self):
        orders = [entry["asked"] for entry in self.there()["log"] if "asked" in entry]
        return max(order["span_ns"] for order in orders if not order["stride_ns"])

    def test_no_way_is_longer_than_it_may_be(self):
        """Gone exactly, a day of a service that wakes often takes twenty minutes. However long the legs are, up to
        three days are gone so from day 0, and farther ahead only what is near to where strides had it fail."""
        hours = 3600 * S
        for name, legs, days, ruled_out, most in (
            ("one long leg, and a fault near its end", ("20d", "20d"), 19.7, False, 3 * hours),
            ("one long leg, and a fault near its beginning", ("20d", "20d"), 1.7, True, 3 * 24 * hours),
            ("a long leg after a short way", ("4d", "2d"), 3.9, False, 3 * hours),
            ("one of many legs", ("12d", "1d"), 10.9, False, 3 * hours),
        ):
            with self.subTest(name):
                self.cluster.unlink(missing_ok=True)
                fault = 60 + days * DAY
                self.play(**fate(check=[{"from": fault, "code": 1}]))
                answer = self.fails(self.find("--json", until=legs[0], every=legs[1]), fault)
                self.assertIs(answer["late_timers_ruled_out"], ruled_out)
                self.assertLess(self.longest_exact_way(), most)
                self.assertOnlyThePointLeft(answer)

    def test_no_way_is_longer_where_only_strides_fail(self):
        for name, legs, days, last in (
            ("in one long leg", ("20d", "20d"), 1.7, "3d"),
            # From the last good point on it is three days as well.
            ("far ahead in one long leg", ("20d", "20d"), 9.7, None),
        ):
            with self.subTest(name):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(check=[{"strode": days * DAY, "from": days * DAY, "code": 1}]))
                ran = self.find("--json", until=legs[0], every=legs[1])
                self.assertEqual((ran.code, ran.answer["verdict"]), (3, "unproven"), ran)
                beyond = r"; farther ahead nothing was gone exactly, and by strides it failed at \+20d too$"
                self.assertRegex(ran.answer["why"], beyond)
                there = later.span(re.search(r"it passes up to \+(\S+) ", ran.answer["why"])[1])
                self.assertAlmostEqual(there / S / DAY, 3 if last else days + 3, delta=0.1)
                self.assertLess(self.longest_exact_way(), 3.1 * DAY * S)
                self.assertNothingLeft()

    def test_words_that_are_refused(self):
        for words, why in (
            (("--until", "3d"), "--ask"),
            (("--ask", ASK), "--until"),
            (("--until", "61d", "--ask", ASK), "'61d' is not a time ahead"),
            (("--until", "3d", "--every", "0s", "--ask", ASK), "'0s' is not a time ahead"),
            (("--until", "3d", "--until", "4d", "--ask", ASK), "--until is given twice"),
        ):
            with self.subTest(words):
                self.refused("find", "web", *words, why=why)

    def test_too_many_legs(self):
        words = ("find", "web", "--until", "41h", "--every", "1h", "--ask", ASK)
        self.refused(*words, why="give --every 1h1m30s or longer")
        self.assertFalse(self.cluster.exists())

    def test_farther_than_forty_days(self):
        """No more than so many legs are gone, and so they are longer than a day where nobody has said how long."""
        fault = 60 + 49.71 * DAY
        self.play(**fate(check=[{"from": fault, "code": 1}]))
        words = ("find", "web", "--until", "50d", "--ask", ASK, "--ask-within", "5m", "--json")
        ran = self.later(*words, program=("-c", INSIDE, LATER, str(HERE)), limits=later.LIMITS)
        ran.answer = json.loads(ran.out)
        self.assertEqual(self.fails(ran, fault)["every"], "1d6h")
        self.refused(*words, "--every", "1d", why="give --every 1d6h or longer")

    def test_as_many_legs_as_may_be(self):
        """With a fault right at the end, and a machine that has layers already: virtax takes 64 in all."""
        # So it is too when strides mislead in the first leg, and all others are gone exactly.
        late = [{"strode": 1000, "from": 3600, "code": 1}]
        for legs, late in ((("40h", "1h"), []), (("40h", "1h"), late), (("40d", "1d"), [])):
            with self.subTest(legs=legs, late=late):
                self.cluster.unlink(missing_ok=True)
                fault = 60 + later.span(legs[0]) / S - 20
                self.play(originals=[{"layers": 9}], **fate(check=[{"from": fault, "code": 1}, *late]))
                self.fails(self.find("--json", until=legs[0], every=legs[1]), fault)

    def test_no_room_for_another_point(self):
        self.play(originals=[{"layers": 62}])
        ran = self.find("--json")
        self.assertEqual((ran.code, ran.answer["verdict"]), (3, "unproven"), ran)
        self.assertIn("has 64 layers, as many as a region may have", ran.answer["why"])
        self.assertNothingLeft()

    def last_copies(self, **keys):
        """The names of the two copies that go to the end of the last stretch again. Before each goes one that passes."""
        self.play(**fate(**keys))
        self.fails(self.find("--json"), self.AGE)
        names = [words[words.index("--name") + 1] for words in self.commands("machine", "create")]
        self.cluster.unlink()
        return [re.sub(r"^later-\w+", "later-*", name) for name in names[-3::2]]

    def test_what_does_not_fail_each_time(self):
        keys = {"check": [{"from": self.AGE, "code": 1}]}
        last = self.last_copies(**keys)
        for well in (last[:1], last):
            with self.subTest(well):
                self.cluster.unlink(missing_ok=True)
                self.play(machines={"later-*": keys, **{name: {"check": []} for name in well}})
                ran = self.find("--json")
                self.assertEqual((ran.code, ran.answer["verdict"]), (3, "unproven"), ran)
                self.assertEqual(ran.answer["failed_of_3"], 3 - len(well))
                self.assertIn(f"in {3 - len(well)} of 3 tries", ran.err)
                self.assertOnlyThePointLeft(ran.answer)

    def test_what_fails_at_another_time_each_time(self):
        """One that ends or begins again before the stretch does not show that it fails in it."""
        keys = {"check": [{"from": self.AGE, "code": 1}]}
        _, last = self.last_copies(**keys)
        for does in ("exits", "restarts"):
            with self.subTest(does):
                self.cluster.unlink(missing_ok=True)
                self.play(machines={"later-*": keys, last: {"service": [{"at": self.AGE - 7, "does": does}]}})
                ran = self.find("--json")
                self.assertEqual((ran.code, ran.answer["failed_of_3"]), (3, 2), ran)
                self.assertRegex(ran.answer["why"], (
                    r"^it failed in 2 of 3 tries, and so nothing is concluded: one failed"
                    r" at \+1h20m2\S+s already, before the stretch$"
                ))

    def test_a_service_that_ends_while_it_is_asked(self):
        """In a last copy whose check takes longer than all before. That one began before the stretch says nothing: it is
        known when the service ended."""
        for does in ("exits", "restarts"):
            keys = {"service": [{"at": self.AGE, "does": does}]}
            slow = {"check": [{"ask": ASK, "takes": 5}]}
            for copy in self.last_copies(**keys):
                with self.subTest(does=does, copy=copy):
                    self.cluster.unlink(missing_ok=True)
                    self.play(machines={"later-*": keys, copy: slow})
                    self.assertOnlyThePointLeft(self.fails(self.find("--json"), self.AGE))

    def test_what_passed_once_by_mistake(self):
        """Then all halving goes on behind the fault. Each of the last copies has to pass right before the stretch."""
        for takes in (0, 40):
            with self.subTest(takes):
                ill = {"from": self.AGE, "code": 1, "takes": takes}
                well = {"ask": ASK, "takes": takes}
                self.cluster.unlink(missing_ok=True)
                self.play(machines={
                    "later-*": {"check": [ill, well]},
                    "later-*-copy-7": {"check": [well | {"from": self.AGE, "times": 1}, ill, well]},
                })
                ran = self.find("--json", until="2h")
                self.assertEqual((ran.code, ran.answer["failed_of_3"]), (3, 1), ran)
                self.assertGreater(ran.answer["passed_at"]["uptime_s"], self.AGE + 5)
                self.assertRegex(ran.answer["why"], (
                    r"^it failed in 1 of 3 tries, and so nothing is concluded: one failed"
                    r" at \+1h[23]\S+s already, before the stretch$"
                ))

    def test_a_try_of_the_search_cannot_be_told(self):
        """The two ends that there are then are as right as nearer ones, and are gone twice more like them."""
        keys, broken = {"check": [{"from": self.AGE, "code": 1}]}, {"trips": [{"end": "BROKEN", "why": "a bug"}]}
        self.play(**fate(**keys))
        self.find("--json")
        # Five come after the last of the search.
        number = len(self.commands("machine", "create")) - 7
        self.cluster.unlink()
        self.play(machines={"later-*": keys, f"later-*-copy-{number}": broken})
        ran = self.find("--json")
        self.assertRegex(ran.err, r"\n\+1h2\S+: UNPROVEN: the trip ended with BROKEN: a bug\nThe last stretch twice more")
        self.assertOnlyThePointLeft(self.fails(ran, self.AGE, wide=600))
        self.assertIn("; it could not be told more closely: the trip ended with BROKEN: a bug", ran.answer["why"])
        # When the last tries cannot be told either, the ends and the last good point are there all the same.
        self.cluster.unlink()
        self.play(machines={"later-*": keys, **{f"later-*-copy-{number + more}": broken for more in (0, 2, 3)}})
        ran = self.find("--json")
        self.assertEqual((ran.code, ran.answer["failed_of_3"]), (3, 1), ran)
        self.assertIn("nothing is concluded: the trip ended with BROKEN: a bug", ran.answer["why"])
        self.assertTrue(ran.answer["passed_at"]["uptime_s"] < self.AGE <= ran.answer["failed_at"]["uptime_s"], ran)
        self.assertOnlyThePointLeft(ran.answer)

    def test_one_of_the_last_cannot_be_told(self):
        """What the others showed is kept all the same, with the last good point."""
        keys = {"check": [{"from": self.AGE, "code": 1}]}
        for copy in self.last_copies(**keys):
            with self.subTest(copy):
                self.cluster.unlink(missing_ok=True)
                self.play(machines={"later-*": keys, copy: {"start": "waits"}})
                ran = self.find("--json")
                self.assertEqual((ran.code, ran.answer["failed_of_3"]), (3, 2), ran)
                why = "it failed in 2 of 3 tries, and so nothing is concluded: the fork did not run"
                self.assertIn(why, ran.answer["why"])
                self.assertTrue(ran.answer["passed_at"]["uptime_s"] < self.AGE <= ran.answer["failed_at"]["uptime_s"])
                self.assertOnlyThePointLeft(ran.answer)

    def test_what_is_not_removed_at_once(self):
        away = {"refuse": {"failure": "unavailable", "reason": "no control node answers"}}
        fault = fate(check=[{"from": self.AGE, "code": 1}])
        for words in ("machine stop *", "point remove *"):
            with self.subTest(words):
                self.cluster.unlink(missing_ok=True)
                self.play(commands=[{"words": words, "times": 1, **away}], **fault)
                self.assertOnlyThePointLeft(self.fails(self.find("--json"), self.AGE))
        # So it is too when nothing comes of the find, which ends at its first try here.
        ill = fate(check=[{"from": 61, "code": 1}])
        for words, before in (("network list *", 1), ("machine stop *", 0), ("disk remove *", 0)):
            with self.subTest(words, ends=3):
                self.cluster.unlink()
                rules = [{"words": words, "times": before}] * bool(before) + [{"words": words, "times": 1, **away}]
                self.play(commands=rules, **ill)
                ran = self.find("--json")
                self.assertEqual(ran.code, 3, ran)
                self.assertIn("unavailable", [entry.get("failed") for entry in self.there()["log"]])
                self.assertNotIn("what is left", ran.err)
                self.assertNothingLeft()
        # What stays for good ends the find at its next try, for copies would pile up; after the last it does not matter.
        for before, ends in ((0, (3, "unproven")), (3, (0, "passed"))):
            with self.subTest(before):
                self.cluster.unlink()
                rules = [{"words": "machine remove *", "times": before}] * bool(before)
                self.play(commands=[*rules, {"words": "machine remove *", **away}])
                ran = self.find("--json")
                self.assertEqual((ran.code, ran.answer["verdict"]), ends, ran)
                self.assertRegex(ran.err, r"the machine later-\S+ \(mch_\w+\) stays: no control node answers\n")
                self.assertIn("\n`later rm web` removes what is left.\n", ran.err)

    def test_a_list_that_is_refused_after_the_last_try(self):
        """What was found is told all the same, and the last good point stays."""
        fault, words = fate(check=[{"from": self.AGE, "code": 1}]), "machine list --label later.run=*"
        self.play(**fault)
        self.fails(self.find("--json"), self.AGE)
        lists = [said for said in self.commands("machine", "list", "--label") if said[3].startswith("later.run=")]
        away = {"refuse": {"failure": "unavailable", "reason": "no control node answers"}}
        for times in (1, 2):
            with self.subTest(times):
                self.cluster.unlink()
                rules = [{"words": words, "times": len(lists) - 1}, {"words": words, "times": times, **away}]
                self.play(commands=rules, **fault)
                ran = self.find("--json")
                answer = self.fails(ran, self.AGE)
                log = self.there()["log"]
                refused = [number for number, entry in enumerate(log) if entry.get("failed") == "unavailable"]
                self.assertEqual(len(refused), times)
                # After the last try, that is.
                self.assertNotIn("exec", [entry["words"][1] for entry in log[refused[0] :]])
                if times == 1:
                    self.assertOnlyThePointLeft(answer)
                    continue
                self.assertIn(answer["point"]["id"], self.there()["points"])
                self.assertIn("it is not known what is left: no control node answers\n", ran.err)
                self.assertIn("\n`later rm web` removes what is left.\n", ran.err)

    def test_what_is_refused_before_anything_is_known(self):
        """There is an answer in JSON each time that it cannot be told."""
        away = {"failure": "unavailable", "reason": "no control node answers"}
        for words in ("host-service list*", "machine get *"):
            with self.subTest(words):
                self.cluster.unlink(missing_ok=True)
                self.play(commands=[{"words": words, "refuse": away}])
                ran = self.find("--json")
                self.assertEqual((ran.code, ran.answer and ran.answer["verdict"]), (3, "unproven"), ran)
                self.assertIn(ran.answer["why"], ran.err)
                self.assertEqual((ran.answer["point"], ran.answer["late_timers_ruled_out"]), (None, None))

    def test_a_pool_that_gets_full(self):
        """virtax keeps 8 of its 16 GiB, and a point with its copy may take 1.5."""
        self.play(pool={"used": 6.6})
        ran = self.find("--json")
        self.assertEqual((ran.code, ran.answer), (2, None), ran)
        self.assertIn("virtax's pool has 1.4 GiB for what machines write, and a point of web", ran.err)
        self.assertEqual(self.commands("machine", "capture"), [])
        # Each point stays in it, as if virtax gave nothing back so soon.
        self.play(pool={"used": 5.6, "point": 0.4})
        ran = self.find("--json", until="9h")
        self.assertEqual((ran.code, ran.answer["verdict"]), (3, "unproven"), ran)
        self.assertIn("virtax's pool has 1.2 GiB for what machines write, and a point of web", ran.answer["why"])
        self.assertIn("+1h: ", ran.err)
        self.assertEqual(len(self.commands("machine", "capture")), 3)
        self.assertNothingLeft()

    def test_what_proves_nothing(self):
        for name, keys, why in (
            ("reboots", {"service": [{"at": self.AGE, "does": "reboots"}]}, "the machine restarted itself"),
            ("breaks", {"trips": [{**AFTER, "end": "BROKEN"}]}, "the trip ended with BROKEN"),
            ("loses its date", {"trips": [{**AFTER, "date": -DAY}]}, "the date inside did not keep"),
            ("does not answer", {"check": [{**AFTER, "code": None}]}, "the check has no answer"),
        ):
            with self.subTest(name):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(**keys))
                ran = self.find("--json")
                self.assertEqual((ran.code, ran.answer["verdict"]), (3, "unproven"), ran)
                self.assertIn(why, ran.answer["why"])
                self.assertNothingLeft()

    def test_what_a_copy_does_by_being_one(self):
        """A check that fails before anything is skipped does not fail for the time."""
        fault = {"from": self.AGE, "code": 1}
        for keys, why in (
            ({"check": [{"code": 1}]}, "the check fails right after the copying already: and yet the machine that this"
                                       " is a copy of passed after it was captured"),
            ({"start_off": DAY}, "the date inside did not keep"),
            ({"start": "restarts"}, "the service started again right after the copying already: and yet the machine"
                                    " that this is a copy of passed after it was captured"),
        ):
            with self.subTest(why):
                self.cluster.unlink(missing_ok=True)
                self.play(machines={"later-*": {"check": [fault]}, "later-*-copy-[2-9]": keys})
                ran = self.find("--json")
                self.assertEqual((ran.code, ran.answer["verdict"]), (3, "unproven"), ran)
                self.assertIn(why, ran.answer["why"])
                self.assertNothingLeft()

    def test_what_may_have_come_while_it_was_copied(self):
        """The first copy has the host's date, as its machine has."""
        slow = {"web": {"capture_takes": 60}, "later-*": {"start_takes": 60}}
        for keys, why in (
            ({"check": [{"dated": int(time.time()) + 64, "code": 1}]}, "the check fails"),
            ({"check": [{"times": 1, "does": "restarts"}]}, "the service started again"),
        ):
            with self.subTest(why):
                self.cluster.unlink(missing_ok=True)
                self.play(machines=slow | {"later-*-copy-1": keys})
                ran = self.find("--json")
                told = re.fullmatch(rf"{why} on day 0 already: that comes from being a copy, or from the (\d+) s since"
                                    " it was captured", ran.answer["why"])
                self.assertTrue(told, ran)
                self.assertTrue(120 <= int(told[1]) <= 130, ran)

    def test_what_fails_before_there_is_a_good_point(self):
        """It was well on day 0, some seconds before."""
        self.play(**fate(check=[{"from": 68, "says": SILENT, "code": 1}], capture_takes=4), lives=0.3)
        ran = self.find("--json")
        self.assertEqual((ran.code, ran.answer["point"]), (3, None), ran)
        self.assertRegex(
            ran.answer["why"], rf"^it fails already by \+[78][\d.]*s, before any point is known to be good: {SILENT}$"
        )
        self.assertNothingLeft()
        # That may be minutes after, when a point takes so long.
        self.cluster.unlink()
        self.play(**fate(service=[{"at": 160, "does": "exits"}], capture_takes=120))
        self.assertRegex(self.find("--json").answer["why"], r"^it fails already by \+1m3\d")

    def test_a_fault_in_the_first_seconds(self):
        """The last copies cannot begin before their point, and no time is told before day 0."""
        self.play(**fate(check=[{"from": 64, "code": 1}], start_takes=0.3, capture_takes=0.3))
        ran = self.find("--json")
        self.fails(ran, 64)
        self.assertNotIn("+-", ran.err)

    def test_a_machine_with_connections_to_others(self):
        web = {"connections": ["10.64.0.2:41000 10.64.0.9:5432"]}
        self.play(machines={"web": web, "later-*": web | {"check": [{"from": self.AGE, "code": 1}]}})
        ran = self.find("--json")
        self.assertEqual((ran.code, ran.answer["verdict"]), (3, "unproven"), ran)
        self.assertIn("had lost its connections to other machines", ran.answer["why"])
        self.assertEqual(ran.answer["connections_lost"], 1)
        self.assertNothingLeft()

    def test_connections_that_have_timed_out_in_a_later_point(self):
        """What was lost on day 0 may be why a later copy fails, that has nothing of it any more."""
        web, ill = {"connections": ["10.64.0.2:41000 10.64.0.9:5432"]}, {"check": [{"from": self.AGE, "code": 1}]}
        self.play(machines={"web": web, "later-*": ill, "later-*-copy-1": ill | web})
        ran = self.find("--json")
        self.assertEqual((ran.code, ran.answer["connections_lost"]), (3, 1), ran)
        self.assertIn("had lost its connections to other machines", ran.answer["why"])
        self.assertNothingLeft()

    def test_what_is_refused(self):
        for keys, why in (({"patched": False}, "not on the patched vmm"), ({"lacks": ["sh"]}, "has no sh")):
            with self.subTest(why):
                self.cluster.unlink(missing_ok=True)
                self.play(**fate(**keys))
                ran = self.find("--json")
                self.assertEqual((ran.code, ran.out), (2, ""), ran)
                self.assertIn(why, ran.err)
                self.assertNothingLeft()

    def test_what_a_person_reads(self):
        fault = {"from": self.AGE, "says": SILENT, "code": 1}
        self.play(originals=[{"blocks": {"data": "/data"}}], **fate(check=[fault]))
        ran = self.find()
        self.assertEqual((ran.code, ran.err), (1, ""), ran)
        self.assertRegex(ran.out, r"(?m)^\+1h: reached in \d+ s; date inside [-\d: ]+; passed$")
        self.assertRegex(ran.out, rf"(?m)^\+2h: reached in \d+ s; date inside [-\d: ]+; FAILED: {SILENT}$")
        self.assertRegex(ran.out, r"The check begins to fail between \+1h20m\S+s and \+1h20m\S+s, in 3 of 3 tries")
        good, bad = (float(uptime) for uptime in re.findall(r"uptime (\S+) s, date inside", ran.out))
        self.assertTrue(good < self.AGE <= bad < good + 3, ran)
        self.assertIn("the fault itself may be older", ran.out)
        self.assertIn("What passed again by the end of a leg was not seen", ran.out)
        self.assertRegex(ran.out, (
            r"\nStrides told where to look\. The way from day 0 to there is now gone exactly, from timer to timer,"
            r" which takes minutes for each day of it:\n\+1h[\d.]*s?: .*; passed\n\+2h[\d.]*s?: .*; FAILED: "
        ))
        again = r"\n\+1h20m.*; passed\n\+1h20m.*; FAILED: .*"
        stretch = r"The last stretch twice more, each time from 3 s before it:"
        self.assertRegex(ran.out, rf"\n{stretch}{again}{again}\nThe check begins to fail between")
        self.assertNotIn("fired up to 400 s late", ran.out)
        self.assertNotIn("there is no fault", ran.out)
        self.assertIn("`later rm web` removes it", ran.out)
        # The way to make a machine from the point is one that vx takes.
        named = {}
        for line in ran.out.splitlines():
            if line.startswith("  vx "):
                command, _, names = line.partition("  #")
                words = [named.get(word, word) for word in re.split(r"([ =:])", command.strip())]
                vx = [sys.executable, str(HERE / "fake_vx.py"), *"".join(words).split()[1:], "--json"]
                made = subprocess.run(vx, env=os.environ | self.named(), capture_output=True)
                self.assertEqual(made.returncode, 0, made)
                named[names.strip()] = json.loads(made.stdout)["id"]
        cluster = self.there()
        [own] = [machine for machine in cluster["machines"].values() if machine["name"] != "web"]
        self.assertEqual([device["name"] for device in own["shape"]["devices"]], ["boot", "data", "main"])

    def test_called_off_half_way(self):
        """As programs, for it is they that the signal ends."""
        self.play(**fate(trips=[{"says": 100, "every": 1}]))
        program = ("-c", SIGNALLED, "machine call", "SIGINT", LATER)
        ran = self.find("--json", program=program, limits=None)
        self.assertEqual((ran.code, ran.out), (3, ""), ran)
        self.assertTrue(ran.err.endswith("later: called off before it was done\n"), ran)
        self.assertRegex(ran.err, r"the machine later-\w{8}-copy-1 \(mch_\w+\) is left\n")
        self.assertRegex(ran.err, r"the point later-\S+ \(pnt_\w+\) is left\n")
        self.assertIn("`later rm web` removes what is left.", ran.err)
        self.assertEqual(self.later("rm", "web").code, 0)
        self.assertNothingLeft()


# Runs later, and has it get a signal once a command that begins with the
# first argument is at work.
SIGNALLED = """
import json, os, runpy, signal, sys, threading, time
_, begun, name, *sys.argv = sys.argv
def send():
    while True:
        time.sleep(0.2)
        try:
            with open(os.environ["LATER_FAKE_CLUSTER"], encoding="utf-8") as file:
                log = json.load(file)["log"]
        except (OSError, ValueError):
            continue
        if any(" ".join(entry["words"]).startswith(begun) for entry in log):
            return signal.raise_signal(getattr(signal, name))
threading.Thread(target=send, daemon=True).start()
runpy.run_path(sys.argv[0], run_name="__main__")
"""


class CalledOff(Case):
    """A signal ends the run, and what is left is named."""

    def called_off(self, begun, *words, name="SIGINT"):
        ran = self.later(*words, program=("-c", SIGNALLED, begun, name, LATER))
        self.assertEqual(ran.code, 3, ran)
        self.assertTrue(ran.err.endswith("later: called off before it was done\n"), ran)
        return ran

    def test_on_the_way(self):
        self.play(**fate(trips=[{"says": 600, "every": 1}]))
        ran = self.called_off("machine call", "fork", "web", "--to", "1h,2h", "--ask", ASK)
        self.assertRegex(ran.err, r"the machine later-\w{8}-1h \(mch_\w+\) is left\n")
        self.assertNamed(ran.err, 4)
        self.assertNotIn("+1h", ran.out)
        # The second fork had not begun, and does not.
        self.assertEqual(len(self.there()["machines"]), 2)

    def test_before_there_is_a_fork(self):
        """The point's id may not be known yet: it is found by its label."""
        self.play(commands=[{"words": "machine capture *", "linger": 600}])
        ran = self.called_off("machine capture", "fork", "web", "--to", "1h", name="SIGTERM")
        self.assertRegex(ran.err, r"^the point later-\w{8}-point \(pnt_\w+\) is left\n`later rm web`")

    def test_whoever_reads_gets_the_same_ctrl_c(self):
        """As with `| tee log`: what is left is told where it can still be read."""
        self.play(**fate(trips=[{"says": 600, "every": 1}]))
        program = ("-c", SIGNALLED, "machine call", "SIGINT", LATER)
        running = self.start("fork", "web", "--to", "1h", program=program)
        running.stdout.readline()
        running.stdout.close()
        err = running.stderr.read().decode()
        self.assertEqual(running.wait(PATIENCE), 3)
        self.assertNamed(err, 4)

    def test_while_it_is_tidied_up(self):
        """The reason why it came to nothing is told all the same."""
        self.play(**fate(patched=False, stop_takes=600))
        ran = self.later("fork", "web", "--to", "1h", program=("-c", SIGNALLED, "machine stop", "SIGINT", LATER))
        self.assertEqual(ran.code, 3, ran)
        self.assertEqual(ran.err.splitlines()[-3:], [
            "later: the machine is not on the patched vmm, which alone can skip its time",
            "it is not known what is left: called off before it was done",
            "`later rm web` removes what is left.",
        ])

    def test_a_signal_that_was_ignored_before_stays_so(self):
        """nohup has a run outlive its terminal so."""
        self.play(**fate(trips=[{"says": 5, "every": 1}]))
        ignored = "import signal; signal.signal(signal.SIGINT, signal.SIG_IGN)\n" + SIGNALLED
        ran = self.later("fork", "web", "--to", "1h", program=("-c", ignored, "machine call", "SIGINT", LATER))
        self.assertEqual(ran.code, 0, ran)

    def test_while_the_check_is_asked(self):
        """A check that the signal ended is no check that failed."""
        self.play(**fate(check=[{**AFTER, "takes": 600}]), commands=[{"words": f"machine exec * {ASK}", "times": 1}])
        ran = self.called_off("machine call", "fork", "web", "--to", "1h", "--ask", ASK, "--json")
        self.assertEqual(ran.out, "")

    def test_a_skip(self):
        self.assertEqual(self.fork(ask=None).code, 0)
        name = next(one["name"] for one in self.there()["machines"].values() if one["name"] != "web")
        cluster = self.there()
        cluster["log"] = []
        self.cluster.write_text(json.dumps(cluster), encoding="utf-8")
        self.play(**fate(trips=[{"says": 600, "every": 1}]))
        self.assertEqual(self.called_off("machine call", "skip", name, "--for", "1h").out, "")

    @unittest.skipUnless(os.name == "posix", "Windows sends a group of programs no signals")
    def test_a_ctrl_c_goes_to_the_whole_group(self):
        """vx must not get it: it would pass it on to the check, which would seem to fail."""
        self.play(**fate(check=[{**AFTER, "takes": 600}]))
        for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with self.subTest(number):
                self.cluster.unlink(missing_ok=True)
                running = self.start("fork", "web", "--to", "1h", "--ask", ASK, "--ask-within", "10m", "--json")
                until = time.monotonic() + 120
                while not (self.cluster.exists() and self.commands("machine", "call")) and time.monotonic() < until:
                    time.sleep(0.2)
                time.sleep(2)
                os.killpg(running.pid, number)
                out, err = running.communicate(timeout=60)
                self.assertEqual((running.returncode, out), (3, b""), err)
                self.assertIn(b"`later rm web`", err)
                self.assertNotIn(running.pid, {entry["session"] for entry in self.there()["log"]})


# Many at a time.


class Recorder:
    """Keeps what a test tells its result, to be told again in turn."""

    failfast = False

    def __init__(self):
        self.told = []

    def __getattr__(self, name):
        return lambda *given: self.told.append((name, given))


class Together(unittest.TestSuite):
    def run(self, result, debug=False):
        def ran(test):
            recorder = Recorder()
            test.run(recorder)
            return recorder.told

        with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as pool:
            for told in pool.map(ran, self):
                for name, given in told:
                    getattr(result, name)(*given)
        return result


def load_tests(loader, tests, pattern):
    return Together(test for suite in tests for test in suite)


if __name__ == "__main__":
    unittest.main()
