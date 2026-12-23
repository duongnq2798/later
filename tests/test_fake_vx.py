#!/usr/bin/env python3
"""Tests of the fake vx: that it says what the real one said (samples.jsonl),
keeps virtax's rules, writes the protocol's bytes (wire.json), and does what a
scenario tells it to."""
import base64
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
import fake_vx  # noqa: E402

S = 1_000_000_000
DAY = 86400
ID = re.compile(r"(?:mch|dsk|pnt|net)_[0-9a-f]{20}")
TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{9}Z")
SKIP = ("later", "/later.Later/Skip")


def message(said):
    """The fields of a message by number: a number, or the bytes of what is longer."""
    at, fields = 0, []

    def number():
        nonlocal at
        value = shift = 0
        while True:
            byte = said[at]
            value |= (byte & 127) << shift
            at, shift = at + 1, shift + 7
            if byte < 128:
                return value

    while at < len(said):
        key = number()
        value = number()
        if key & 7 == 2:
            at, value = at + value, said[at : at + value]
        fields.append((key >> 3, value))
    return fields


def skipping(said):
    """A Skipping, with the default where a field or a part of an entry is missing."""
    names = fake_vx.SKIPPING
    read = dict.fromkeys(names, 0) | {"why": "", "stayed": {}, "figures": {}}
    for number, value in message(said):
        name = names[number - 1]
        if name in ("stayed", "figures"):
            entry = dict(message(value))
            read[name][entry.get(1, b"").decode()] = entry.get(2, 0)
        else:
            read[name] = value.decode() if name == "why" else value
    return read


class Ran:
    def __init__(self, code, out, err):
        self.code, self.out, self.err = code, out.decode(), err.decode()
        self.lines = [json.loads(line) for line in self.out.splitlines()] if self.out[:2] == '{"' else []

    @property
    def failure(self):
        return json.loads(self.err.splitlines()[-1])

    @property
    def answer(self):
        return json.loads(self.out)

    def side(self, name):
        return b"".join(base64.b64decode(line[name]) for line in self.lines if name in line).decode()

    @property
    def trip(self):
        return [skipping(base64.b64decode(line["bytes"])) for line in self.lines]


class Fake(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cluster = Path(folder.name, "cluster.json")
        self.scenario = Path(folder.name, "scenario.json")
        named = {"LATER_FAKE_CLUSTER": str(self.cluster), "LATER_FAKE_SCENARIO": str(self.scenario)}
        environment = mock.patch.dict(os.environ, named)
        environment.start()
        self.addCleanup(environment.stop)
        self.play()

    def play(self, **scenario):
        self.scenario.write_text(json.dumps(scenario), encoding="utf-8")

    def vx(self, *words, said=b"", json_too=True):
        """Runs the fake here: a process of its own takes far longer to start."""
        words = list(words)
        if json_too:
            words.insert(words.index("--") if "--" in words else len(words), "--json")
        streams = {name: io.TextIOWrapper(io.BytesIO()) for name in ("stdin", "stdout", "stderr")}
        streams["stdin"].buffer.write(said)
        streams["stdin"].buffer.seek(0)
        with mock.patch.multiple(sys, **streams):
            code = fake_vx.main(words)
        return Ran(code, streams["stdout"].buffer.getvalue(), streams["stderr"].buffer.getvalue())

    def start(self, *words):
        """Starts the fake as `later` does, as a program."""
        words = list(words)
        words.insert(words.index("--") if "--" in words else len(words), "--json")
        pipes = dict.fromkeys(("stdin", "stdout", "stderr"), subprocess.PIPE)
        program = [sys.executable, str(HERE / "fake_vx.py"), *words]
        running = subprocess.Popen(program, **pipes)
        self.addCleanup(running.__exit__, None, None, None)
        self.addCleanup(running.kill)
        return running

    def did(self, *words, **more):
        ran = self.vx(*words, **more)
        self.assertEqual(ran.code, 0, ran.err)
        return ran.answer

    def refused(self, code, *words, **more):
        ran = self.vx(*words, **more)
        self.assertEqual((ran.code, ran.out), (code, ""), ran.err)
        return ran.failure

    def all(self):
        return json.loads(self.cluster.read_text(encoding="utf-8"))

    def web(self):
        return self.did("machine", "list", "--name", "web")["machines"][0]

    def fork(self, name="later-1", of=None, *more):
        """A copy of a machine, made as `later` makes one."""
        point = self.did("machine", "capture", of or self.web()["id"], "--name", "p")
        self.did("point", "wait", point["id"])
        return self.made(point, name, *more)

    def made(self, point, name, *more):
        copied = {disk["name"]: self.did("disk", "copy", disk["disk"])["id"] for disk in point["disks"]}
        network = self.did("network", "create", "--name", f"{name}-net")["id"]
        words = ["machine", "create", copied["boot"], "--point", point["id"], "--name", name, *more]
        for device in point["shape"]["devices"]:
            if device["kind"] == "net":
                words += ["--net", f"{device['name']}={network}", "--egress", f"{device['name']}=none"]
            elif device["name"] != "boot":
                words += ["--block", f"{device['name']}={copied[device['name']]}:{device['mountAt']}"]
        return self.did(*words, "--wait")["id"]

    def ask(self, machine, *words, within=None):
        limit = () if within is None else ("--timeout", within)
        return self.vx("machine", "exec", *limit, machine, "--", *(words or ("sh", "-c", "check")))

    def look(self, machine):
        script = "cat /proc/sys/kernel/random/boot_id /proc/uptime /proc/1/stat; date +%s; hostname"
        boot, uptime, stat, date, name = self.ask(machine, "sh", "-c", script).side("output").splitlines()
        start = int(stat.rpartition(")")[2].split()[19])
        return {"boot": boot, "uptime": float(uptime.split()[0]), "start": start, "date": int(date), "name": name}

    def skip(self, machine, span=0, stride=0, within=60, **more):
        asked = {"span_ns": int(span * S), "stride_ns": int(stride * S), "within_ms": within * 1000, **more}
        return self.vx("machine", "call", machine, *SKIP, said=fake_vx.encode(fake_vx.REQUEST, asked))

    def travels(self, machine, span):
        """Starts a trip in a program of its own."""
        running = self.start("machine", "call", machine, *SKIP)
        running.stdin.write(fake_vx.encode(fake_vx.REQUEST, {"span_ns": span * S}))
        running.stdin.close()
        running.stdin = None
        return running

    def last(self, *asked, **more):
        ran = self.skip(*asked, **more)
        self.assertEqual(ran.code, 0, ran.err)
        word = ran.trip[-1]
        return fake_vx.ENDS[word["end"] - 1], word["why"], word["gone_ns"] / S


class Samples(Fake):
    """What the real vx was asked, asked of the fake: the same exit code, the same
    words on both sides, and the same JSON but for new ids and times."""

    def samples(self, run):
        with open(HERE / "samples.jsonl", encoding="utf-8") as file:
            next(file)
            entries = [json.loads(line) for line in file]
        return {entry["name"]: entry for entry in entries if entry["run"] == run}

    def seed(self, networks, disks, machines):
        things = {"networks": networks, "disks": disks, "points": [], "machines": machines}
        cluster = {name: {thing["id"]: thing for thing in some} for name, some in things.items()}
        cluster |= {"guests": {}, "used": {}, "due": [], "log": []}
        for machine in machines:
            cluster["guests"][machine["id"]] = fake_vx.booted(time.time_ns(), int(2.61 * S))
        self.cluster.write_text(json.dumps(cluster), encoding="utf-8")
        # What was there keeps its id. The fake gives what it makes an id of its own.
        self.ids = {id: id for id in ID.findall(json.dumps(cluster))}

    def alike(self, real, fake, where):
        if isinstance(real, dict):
            self.assertEqual(sorted(real), sorted(fake), where)
            for key in real:
                self.alike(real[key], fake[key], f"{where}.{key}")
        elif isinstance(real, list):
            self.assertEqual(len(real), len(fake), where)
            for number, (one, other) in enumerate(zip(real, fake)):
                self.alike(one, other, f"{where}[{number}]")
        elif isinstance(real, str) and ID.fullmatch(real):
            self.assertEqual(self.ids.setdefault(real, fake), fake, where)
        elif isinstance(real, str) and TIME.fullmatch(real):
            self.assertRegex(fake, TIME, where)
        else:
            self.assertEqual((type(real), real), (type(fake), fake), where)

    def replay(self, entry):
        def ours(text):
            return ID.sub(lambda id: self.ids.get(id[0], id[0]), text)

        words = [ours(word) for word in entry["words"]]
        end = words.index("--") if "--" in words else len(words)
        words = [word for at, word in enumerate(words) if at > end or word != "--json"]
        ran = self.vx(*words)
        self.assertEqual(ran.code, entry["exit"], ran.err)
        if entry["out"].startswith("{\n"):
            for out in (entry["out"], ran.out):
                self.assertEqual(out, json.dumps(json.loads(out), indent=2, sort_keys=True, ensure_ascii=False) + "\n")
            self.alike(json.loads(entry["out"]), ran.answer, entry["name"])
        else:
            self.assertEqual(ran.out, entry["out"])
        # The ids of what was just made are known only now.
        self.assertEqual(ran.err, ours(entry["err"]))

    def test_the_first_run(self):
        samples = self.samples(1)
        given = {name: json.loads(entry["out"]) for name, entry in samples.items() if entry["out"][:2] == "{\n"}
        web = given["machine-get"]
        boot = given["copy-boot"] | {"id": web["shape"]["devices"][0]["disk"], "name": "web-boot", "labels": {}}
        self.seed(given["network-list"]["networks"], [boot, given["disk-wait"]], [web])
        for name, entry in samples.items():
            if name != "exec-facts":
                with self.subTest(name):
                    self.replay(entry)

    def test_the_pool(self):
        """As vx 0.1.17 said it on 23 December 2026, on a runner of GitHub's with one worker."""
        real = (
            '{"reserve":8589934592,"volumes":[{"by":[{"handed":17179869184,"node":"worker-0","used":335544320}],'
            '"handed":17179869184,"size":17179869184,"used":335544320,"volume":"local"}]}'
        )
        self.play(pool={"used": 0.3125})
        self.assertEqual(self.vx("cluster", "pool").answer, json.loads(real))

    def test_the_second_run(self):
        samples = self.samples(2)
        given = {name: json.loads(entry["out"]) for name, entry in samples.items() if entry["out"][:2] == "{\n"}
        paused, hibernated = given["get-paused"], given["get-hibernated"]
        disks = [disk for disk in given["disk-list"]["disks"] if not disk["frozen"]]
        network = {"id": paused["shape"]["devices"][1]["network"], "name": "lab", "labels": {}, "tags": []}
        self.seed([network], disks[:2], [paused | {"phase": "running", "wanted": "running"}, given["get-ended"]])
        self.play(machines={"web": {"lacks": ["nothing-of-this-name"], "check": [
            {"ask": "echo said*", "says": "said\n", "errors": "wrong\n"},
            {"ask": "exit 3", "code": 3},
            {"ask": "echo before*", "says": "before\n", "takes": 30},
            {"ask": "kill -9*", "signal": "kill"},
        ]}})
        for name, entry in samples.items():
            # The commands that led there are not among those that later runs.
            cluster = self.all()
            if name in ("get-paused", "get-hibernated"):
                cluster["machines"][paused["id"]] = {"get-paused": paused, "get-hibernated": hibernated}[name]
            if name == "disk-list":
                cluster["disks"][disks[2]["id"]] = disks[2]
            self.cluster.write_text(json.dumps(cluster), encoding="utf-8")
            if name == "point-list-of":
                self.vx("point", "wait", self.ids["pnt_5231c1b60923e6885bd1"])
            with self.subTest(name):
                self.replay(entry)

    def test_what_a_machine_shows_of_itself_is_laid_out_as_it_was(self):
        real = self.samples(1)["exec-facts"]["out"].splitlines()
        script = "cat /proc/sys/kernel/random/boot_id /proc/uptime /proc/1/stat && date +%s\nhostname;"
        script += " cat /proc/net/tcp /proc/net/tcp6"
        fake = self.ask(self.web()["id"], "sh", "-c", script).side("output").splitlines()
        self.assertRegex(real[0] + fake[0], r"^([0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}){2}$")
        self.assertRegex(real[1] + " " + fake[1], r"^(\d+\.\d\d ?){4}$")
        self.assertEqual(real[2], fake[2].split()[21])
        self.assertEqual(len(fake[2].split()), 52)
        self.assertRegex(real[3] + " " + fake[3], r"^\d{10} \d{10}$")
        self.assertEqual(real[4], fake[4])
        self.assertEqual(real[5:7], fake[5:7])
        # But for the number of the socket and its place in memory.
        listens, ours = real[7].split(), fake[7].split()
        self.assertEqual(listens[:9] + listens[10:11] + listens[12:], ours[:9] + ours[10:11] + ours[12:])
        self.assertEqual(real[7].index("0A"), fake[7].index("0A"))


class Bytes(Fake):
    def wire(self, name):
        with open(HERE / "wire.json", encoding="utf-8") as file:
            return json.load(file)[name]

    def test_the_messages_have_the_bytes_that_googles_library_gives_them(self):
        for name, fields in (("SkipRequest", fake_vx.REQUEST), ("Skipping", fake_vx.SKIPPING)):
            for case in self.wire(name):
                with self.subTest(case["name"]):
                    # Of one case the bytes are the vmm's, which says less of a nought.
                    terse = "as the vmm writes them" in case["name"]
                    self.assertEqual(fake_vx.encode(fields, case["fields"], terse).hex(), case["hex"])

    def test_an_order_is_read(self):
        for case in self.wire("SkipRequest"):
            with self.subTest(case["name"]):
                nothing = dict.fromkeys(fake_vx.REQUEST, 0)
                self.assertEqual(fake_vx.order(bytes.fromhex(case["hex"])), nothing | case["fields"])

    def test_the_reader_of_these_tests_reads_the_answers(self):
        for case in self.wire("Skipping"):
            with self.subTest(case["name"]):
                read = skipping(bytes.fromhex(case["hex"]))
                self.assertEqual({name: value for name, value in read.items() if value}, case["fields"])

    def test_the_vmm_leaves_a_nought_out_of_a_map(self):
        entry = fake_vx.encode(fake_vx.SKIPPING, {"stayed": {"disk": 0}}, terse=True)
        self.assertEqual(entry.hex(), "3a06" + "0a04" + b"disk".hex())
        said = self.vx("machine", "call", self.web()["id"], *SKIP)
        fields = message(base64.b64decode(said.lines[0]["bytes"]))
        figures = [dict(message(value)) for number, value in fields if number == 8]
        self.assertEqual([sorted(figure) for figure in figures], [[1]] * 11)
        self.assertEqual(sorted(said.trip[0]["figures"]), sorted(fake_vx.FIGURES))


class Rules(Fake):
    """What cluster/src/apply.rs decides."""

    def test_labels_and_tags_are_taken_over_and_names_are_not(self):
        self.play(originals=[{"labels": {"team": "red"}, "tags": ["prod"]}])
        web = self.web()
        point = self.did("machine", "capture", web["id"])
        self.assertEqual((point["name"], point["labels"], point["tags"]), ("", {"team": "red"}, ["prod"]))
        self.did("point", "wait", point["id"])
        frozen = self.did("disk", "get", point["disks"][0]["disk"])
        self.assertEqual((frozen["name"], frozen["labels"], frozen["frozen"]), ("", {}, True))
        own = self.did("machine", "capture", web["id"], "--label", "later.of=x", "--tag", "later", "--tag", "later")
        self.assertEqual((own["labels"], own["tags"]), ({"later.of": "x"}, ["later"]))
        fork = self.did("machine", "get", self.made(point, "later-1"))
        self.assertEqual((fork["labels"], fork["tags"]), ({"team": "red"}, ["prod"]))

    def test_what_a_machine_is_called_can_be_changed(self):
        self.play(originals=[{"labels": {"team": "red", "of": "x"}, "tags": ["prod"]}])
        web = self.web()["id"]
        changed = self.did("machine", "update", web, "--label", "a=b", "--label", "c=d")
        self.assertEqual((changed["name"], changed["labels"], changed["tags"]), ("web", {"a": "b", "c": "d"}, ["prod"]))
        self.assertEqual(self.did("machine", "update", web, "--name", "", "--tag", "x")["name"], "")
        kept = self.did("machine", "get", web)
        self.assertEqual((kept["name"], kept["labels"], kept["tags"]), ("", {"a": "b", "c": "d"}, ["x"]))
        self.assertEqual(self.refused(3, "machine", "update", "mch_0", "--name", "x")["reason"], "no such machine")

    def test_things_are_found_by_name_label_and_tag(self):
        self.did("network", "create", "--name", "a", "--label", "run=1", "--label", "of=x", "--tag", "later")
        self.did("network", "create", "--name", "b", "--label=run=2", "--tag", "later")

        def names(*words):
            return [network["name"] for network in self.did("network", "list", *words)["networks"]]

        self.assertEqual(names(), ["lab", "a", "b"])
        self.assertEqual(names("--tag", "later"), ["a", "b"])
        self.assertEqual(names("--label", "run=1", "--label", "of=x"), ["a"])
        self.assertEqual(names("--label", "run=2", "--label", "of=x"), [])
        self.assertEqual(names("--name", "b"), ["b"])
        web = self.web()
        fork = self.fork()
        lab = web["shape"]["devices"][1]["network"]
        for words, found in (
            (("--phase", "running"), [web["id"], fork]),
            (("--network", lab), [web["id"]]),
            (("--disk", web["shape"]["devices"][0]["disk"]), [web["id"]]),
            (("--kind", "efi"), []),
        ):
            self.assertEqual([one["id"] for one in self.did("machine", "list", *words)["machines"]], found)
        self.assertEqual(len(self.did("disk", "list", "--frozen")["disks"]), 1)
        self.assertEqual(len(self.did("disk", "list", "--unused")["disks"]), 1)
        self.assertEqual(self.did("point", "list", "--machine", fork), {"points": []})

    def test_a_machine_is_stopped_before_it_is_removed(self):
        self.play(machines={"later-1": {"stop_takes": 3}})
        fork = self.fork()
        self.assertEqual(self.refused(4, "machine", "remove", fork)["phase"], "running")
        self.assertEqual(self.did("machine", "stop", fork), {"gently": 10, "machine": fork, "wanted": "stopped"})
        on_its_way = self.refused(4, "machine", "remove", fork)
        self.assertEqual((on_its_way["phase"], on_its_way["toward"]), ("running", "stopped"))
        self.assertEqual(self.did("machine", "stop", fork, "--force", "--wait"), {"machine": fork, "phase": "stopped"})
        self.assertNotIn("on", self.did("machine", "get", fork))
        self.did("machine", "remove", fork)
        self.assertEqual(self.refused(3, "machine", "stop", fork)["reason"], "no such machine")

    def test_a_removed_machine_leaves_its_disks_unless_told(self):
        self.play(originals=[{"blocks": {"data": "/data"}}])
        for more, gone in (((), 0), (("--disks", "boot"), 1), (("--disks", "all"), 2)):
            fork = self.fork()
            devices = self.did("machine", "get", fork)["shape"]["devices"]
            disks = [device["disk"] for device in devices if device["kind"] == "block"]
            self.did("machine", "stop", fork, "--force", "--wait")
            removed = self.did("machine", "remove", fork, *more)
            self.assertEqual((removed["disks"], removed["left"]), (disks[:gone], disks[gone:]))
            for disk in disks[gone:]:
                self.did("disk", "remove", disk)

    def test_a_points_disks_go_with_it_and_not_before(self):
        self.play(machines={"web": {"capture_takes": 3}})
        point = self.did("machine", "capture", self.web()["id"])
        frozen = point["disks"][0]["disk"]
        self.assertEqual(self.refused(4, "disk", "copy", frozen)["reason"], "it is still being made")
        self.did("point", "wait", point["id"])
        self.assertEqual(self.refused(4, "disk", "remove", frozen)["reason"], "a point still has the disk")
        self.assertEqual(self.did("point", "remove", point["id"]), {"removed": point["id"]})
        self.assertEqual(self.refused(3, "disk", "get", frozen)["reason"], "no such disk")
        self.assertEqual(self.refused(3, "point", "remove", point["id"])["point"], point["id"])

    def test_a_machine_from_a_point_has_the_points_devices_and_no_other(self):
        web = self.web()
        point = self.did("machine", "capture", web["id"])
        self.did("point", "wait", point["id"])
        frozen, used = point["disks"][0]["disk"], web["shape"]["devices"][0]["disk"]
        boot, spare = (self.did("disk", "copy", frozen)["id"] for _ in range(2))
        network = self.did("network", "create")["id"]
        lab = ("--net", f"main={network}")
        apart = "the devices do not line up with the point the machine is to start from"
        for words, code, reason, detail in (
            ((boot,), 4, apart, ("device", "main")),
            ((boot, *lab, "--block", f"x={spare}"), 4, apart, ("device", "x")),
            ((boot, *lab, "--block", f"x={boot}"), 4, "a machine has the disk as a block", ("disk", boot)),
            ((boot, *lab, *lab), 2, "two devices of a machine have the same name", ("name", "main")),
            ((boot, *lab, "--egress", "other=none"), 2, "--egress names a net that no --net gives", ("net", "other")),
            ((frozen, *lab), 4, "a frozen disk can be copied, and no machine can have it as a block", ("disk", frozen)),
            ((used, *lab), 4, "a machine has the disk as a block", ("machine", web["id"])),
            ((boot, "--net", "main=net_0"), 3, "no such network", ("network", "net_0")),
            (("dsk_0", *lab), 3, "no such disk", ("disk", "dsk_0")),
        ):
            with self.subTest(reason):
                failure = self.refused(code, "machine", "create", words[0], "--point", point["id"], *words[1:])
                self.assertEqual((failure["reason"], failure.get(detail[0])), (reason, detail[1]))
        fork = self.did("machine", "create", boot, "--point", point["id"], *lab)
        self.assertEqual((fork["phase"], fork["wanted"], fork["from"]), ("stopped", "running", point["id"]))
        self.assertEqual([fork["shape"]["devices"][1][key] for key in ("address", "egress")], ["10.64.0.3", True])

    def test_words_that_vx_cannot_read(self):
        for words, reason in (
            (("machine", "get"), "the following required arguments were not provided: <MACHINE>"),
            (("machine", "get", "a", "b"), "unexpected argument 'b' found"),
            (("machine", "get", "a", "--wait"), "unexpected argument '--wait' found"),
            (("machine", "fly"), "'fly' is not one of the commands of vx machine"),
            (("machine", "list", "--label", "x"), "invalid value 'x' for '--label <LABEL>': 'x' is not key=value"),
            (("machine", "list", "--name"), "a value is required for '--name <NAME>' but none was supplied"),
            (("machine", "exec", "a", "--timeout", "1.5", "--", "true"),
             "invalid value '1.5' for '--timeout <TIMEOUT>': '1.5' is not a span of time, such as 30s, 10m or 1h30m"),
        ):
            with self.subTest(words):
                self.assertEqual(self.refused(2, *words)["reason"], reason)
        self.assertEqual(self.vx("machine", "exec", self.web()["id"]).code, 125)
        self.assertEqual(self.vx("machine", "list", "--", "--json", json_too=False).code, 2)


class Machines(Fake):
    """What is seen of a machine from the inside, and how it answers the check."""

    def test_a_copy_goes_on_where_the_machine_was_captured(self):
        self.play(originals=[{"age": 3600}])
        web = self.look(self.web()["id"])
        fork = self.look(self.fork())
        self.assertEqual((fork["boot"], fork["start"], fork["name"]), (web["boot"], web["start"], "later-1"))
        self.assertGreaterEqual(fork["uptime"], web["uptime"])
        self.assertLess(abs(fork["date"] - time.time()), 30)
        self.play(machines={"later-2": {"start_off": -DAY}})
        self.assertLess(abs(self.look(self.fork("later-2"))["date"] + DAY - time.time()), 60)

    def test_the_first_process_may_have_spaces_in_its_name(self):
        self.play(machines={"web": {"process": "npm start"}})
        said = self.ask(self.web()["id"], "cat", "/proc/1/stat").side("output")
        self.assertTrue(said.startswith("1 (npm start) S 0 "))
        self.assertNotEqual(said.split()[21], "47")
        self.assertEqual(said.rpartition(")")[2].split()[19], "47")

    def test_connections_are_listed_as_linux_lists_them(self):
        self.play(machines={"web": {"connections": [
            "10.64.0.2:41000 10.64.0.9:5432",
            "10.64.0.2:41001 10.64.0.9:5432 06",
            "[::ffff:10.64.0.2]:8080 [::ffff:127.0.0.1]:51000",
        ]}})
        web = self.web()["id"]
        four = self.ask(web, "cat", "/proc/net/tcp").side("output").splitlines()
        self.assertEqual([line.split()[1:4] for line in four[1:]],
                         [["0200400A:A028", "0900400A:1538", "01"], ["0200400A:A029", "0900400A:1538", "06"]])
        six = self.ask(web, "cat", "/proc/net/tcp6").side("output").splitlines()
        self.assertEqual([line.split()[1:4] for line in six[1:]], [
            ["00000000000000000000000000000000:1F90", "00000000000000000000000000000000:0000", "0A"],
            ["0000000000000000FFFF00000200400A:1F90", "0000000000000000FFFF00000100007F:C738", "01"],
        ])

    def test_machines_live_a_little_at_each_command(self):
        """With it a test knows the clocks, and that they do not stand still."""
        self.play(still=True, lives=0.25, machines={"web": {"service": [{"at": 61, "does": "exits"}]}})
        web = self.web()["id"]
        self.assertEqual([self.look(web)["uptime"] for _ in range(2)], [60.5, 60.75])
        self.assertEqual(self.did("machine", "get", web)["phase"], "stopped")

    def test_init_is_the_first_process_until_the_service_is_there_again(self):
        again = {"service": [{"at": 100, "does": "restarts"}], "again_takes": 1}
        self.play(still=True, machines={"later-1": again, "later-2": {"start": "restarts"}})
        fork = self.fork()
        for span, name, start in ((40.5, "init", 2), (0.5, "node", 10100)):
            self.last(fork, span)
            self.assertIn(f"1 ({name}) S", self.ask(fork, "cat", "/proc/1/stat").side("output"))
            self.assertEqual(self.look(fork)["start"], start)
        self.assertEqual(self.look(self.fork("later-2"))["start"], 6000)

    def test_a_check_that_fails_from_a_date_on(self):
        self.play(still=True)
        fork = self.fork()
        date = self.look(fork)["date"] + DAY
        self.play(still=True, machines={"later-*": {"check": [{"dated": date, "code": 1}]}})
        for span, code in ((DAY - 1, 0), (1, 1)):
            self.assertEqual(self.last(fork, span)[0], "THERE")
            self.assertEqual(self.ask(fork).code, code)

    def test_what_the_little_shell_knows(self):
        web = self.web()["id"]
        ran = self.ask(web, "sh", "-c", "echo a  'b c'\ncat /proc/none 2>/dev/null; cat /proc/no && true; frob /proc/1")
        self.assertEqual((ran.code, ran.side("output")), (127, "a b c\n"))
        self.assertIn("cat: can't open '/proc/no': No such file or directory", ran.side("errors"))
        self.assertIn("not something that the fake vx knows", ran.side("errors"))

    def test_the_check_answers_by_age_and_by_how_often_it_was_asked(self):
        self.play(still=True, originals=[{"age": 100}], machines={"*": {"check": [
            {"times": 2, "code": 1, "errors": "not yet\n"},
            {"from": 20 * DAY, "code": 7, "says": "silent\n"},
            {"says": "ok\n"},
        ]}})
        fork = self.fork()
        self.assertEqual([self.ask(fork).code for _ in range(3)], [1, 1, 0])
        self.assertEqual(self.ask(self.web()["id"]).side("errors"), "not yet\n")
        self.assertEqual(self.last(fork, 20 * DAY - 101)[0], "THERE")
        self.assertEqual(self.ask(fork).side("output"), "ok\n")
        self.assertEqual(self.last(fork, 1)[0], "THERE")
        self.assertEqual((self.ask(fork).code, self.ask(fork).side("output")), (7, "silent\n"))

    def test_the_words_of_the_check_arrive_whole(self):
        script = "echo \"it's\" 'two\nlines' \\ $x ; exit 0"
        asked = self.start("machine", "exec", self.web()["id"], "--", "sh", "-c", script)
        self.assertEqual(asked.communicate(), (b'{"exited":{"code":0}}\n', b""))
        self.assertEqual(self.all()["log"][-1]["words"][-1], script)

    def test_ten_megabytes_of_output(self):
        self.play(machines={"web": {"check": [{"size": 10_000_000, "says": "the end é\n"}]}})
        ran = self.ask(self.web()["id"])
        output = ran.side("output")
        self.assertEqual((len(output.encode()), output[-10:]), (10_000_000, "the end é\n"))
        self.assertEqual(ran.lines[-1], {"exited": {"code": 0}})

    def test_how_a_check_may_end(self):
        self.play(machines={"web": {"lacks": ["sh"], "check": [
            {"ask": "slow", "says": "at it\n", "takes": 20},
            {"ask": "unsaid", "code": None},
            {"ask": "killed", "signal": "kill"},
        ]}})
        web = self.web()["id"]
        began = time.monotonic()
        late = self.ask(web, "slow", within="1s")
        self.assertGreater(time.monotonic() - began, 1)
        self.assertEqual((late.code, late.side("output")), (137, "at it\n"))
        self.assertEqual(late.lines[-1], {"exited": {"signal": "kill"}})
        unsaid = self.ask(web, "unsaid")
        self.assertEqual((unsaid.code, unsaid.out), (0, '{"exited":{}}\n'))
        self.assertEqual(self.ask(web, "killed").code, 137)
        no_shell = self.ask(web)
        self.assertEqual((no_shell.code, no_shell.side("errors")),
                         (127, "cannot run sh -c check: No such file or directory (os error 2)\n"))

    def test_init_may_not_begin_a_command(self):
        full = "Cannot allocate memory (os error 12)"
        self.play(machines={"web": {"check": [{"unbegun": full, "times": 1}, {"looks": True, "unbegun": full}]}})
        web = self.web()["id"]
        for script in ("true", "cat /proc/uptime"):
            ran = self.ask(web, "sh", "-c", script)
            self.assertEqual((ran.code, ran.side("output")), (127, ""))
            self.assertEqual(ran.side("errors"), f"cannot run sh -c {script}: {full}\n")
        self.assertEqual(self.ask(web).code, 0)

    def test_a_sh_that_warns_does_so_first(self):
        self.play(machines={"web": {"warns": "sh: warning\n"}})
        web = self.web()["id"]
        ran = self.ask(web, "sh", "-c", "cat /proc/uptime")
        self.assertEqual([list(line) for line in ran.lines], [["errors"], ["output"], ["exited"]])
        self.assertEqual(ran.side("errors"), "sh: warning\n")
        self.assertEqual(self.ask(web, "cat", "/proc/uptime").side("errors"), "")

    def test_what_happens_while_it_is_looked_at(self):
        """The look is answered all the same, and a rule for looks is for no other command."""
        self.play(still=True, machines={"web": {"check": [{"looks": True, "does": "restarts"}]}})
        web = self.web()["id"]
        self.ask(web)
        self.assertEqual([self.look(web)["start"] for _ in range(2)], [47, 6000])

    def test_a_service_that_dies_while_it_is_asked(self):
        self.play(machines={"*": {"check": [{"does": "exits", "signal": "kill"}]}})
        web = self.web()["id"]
        self.assertEqual(self.ask(web).code, 137)
        gone = self.ask(web)
        self.assertEqual((gone.code, gone.failure["phase"]), (125, "stopped"))

    def test_a_machine_that_ended_is_not_stopped_at_once(self):
        for ended, code, reason in (
            ("ending", 4, "the machine is ending: it ended itself, and its disks are being let go"),
            ("missing", 3, "no such machine"),
        ):
            with self.subTest(ended):
                self.cluster.unlink(missing_ok=True)
                self.play(machines={"web": {"once_ended": ended, "check": [{"does": "exits"}]}})
                web = self.web()["id"]
                self.assertEqual(self.ask(web).code, 0)
                gone = self.ask(web)
                self.assertEqual((gone.code, gone.failure["reason"], "phase" in gone.failure), (125, reason, False))
                self.assertEqual(self.skip(web).code, code)
                phases = [self.did("machine", "get", web)["phase"] for _ in range(3)]
                self.assertEqual(phases, ["running", "running", "stopped"])
                self.assertEqual(self.ask(web).failure["phase"], "stopped")

    def test_a_machine_that_ended_can_be_stopped(self):
        self.play(machines={"web": {"once_ended": "ending", "check": [{"does": "exits"}]}})
        web = self.web()["id"]
        self.ask(web)
        self.did("machine", "stop", web, "--force", "--wait")
        self.assertEqual(self.did("machine", "get", web)["phase"], "stopped")

    def test_a_service_that_dies_by_its_own_clock_takes_the_check_with_it(self):
        self.play(originals=[{"age": 0}], machines={"web": {
            "check": [{"takes": 4.5}], "service": [{"at": 4, "does": "restarts"}],
        }})
        web = self.web()["id"]
        self.assertEqual(self.ask(web).code, 137)
        after = self.look(web)
        self.assertEqual(after["start"], 400)

    def test_a_machine_that_hangs_does_not_answer(self):
        self.play(machines={"web": {"check": [{"hangs": True}]}})
        running = self.start("machine", "exec", "--timeout", "1s", self.web()["id"], "--", "true")
        with self.assertRaises(subprocess.TimeoutExpired):
            running.communicate(timeout=8)
        running.kill()
        self.assertEqual(running.communicate(), (b"", b""))

    @unittest.skipUnless(os.name == "posix", "Windows sends a program no signals")
    def test_a_signal_goes_to_the_command(self):
        self.play(machines={"web": {"check": [{"says": "begun\n", "takes": 60}]}})
        running = self.start("machine", "exec", self.web()["id"], "--", "true")
        running.stdout.readline()
        time.sleep(0.5)
        running.terminate()
        self.assertEqual((running.communicate()[0], running.returncode), (b'{"exited":{"signal":"term"}}\n', 143))


class Copies(Fake):
    """How points are kept and copies start, or do not."""

    def test_a_point_that_waits_says_so_on_the_machine(self):
        self.play(machines={"web": {"capture": "waits"}})
        web = self.web()["id"]
        point = self.did("machine", "capture", web)["id"]
        self.assertEqual(self.web()["waiting"], "the pool is full")
        self.assertNotIn("waiting", self.did("point", "get", point))
        self.did("point", "remove", point)
        self.assertNotIn("waiting", self.web())

    def test_a_machine_whose_memory_has_as_many_layers_as_it_may(self):
        """A point adds one, and a copy goes on with those of its point."""
        self.play(originals=[{"layers": 62}])
        fork = self.fork()
        self.did("point", "wait", self.did("machine", "capture", fork)["id"])
        point = self.did("machine", "capture", fork)["id"]
        time.sleep(0.2)
        waiting = self.did("machine", "get", fork)["waiting"]
        self.assertIn(f"its capture as point {point} has not gone through yet, and is tried again: ", waiting)
        self.assertIn("has 64 layers, as many as a region may have", waiting)
        self.assertFalse(self.did("point", "get", point)["ready"])

    def test_a_point_that_fails(self):
        self.play(machines={"web": {"capture": "fails"}})
        point = self.did("machine", "capture", self.web()["id"])
        ran = self.vx("point", "wait", point["id"])
        why = "its machine stopped before the point's state was kept"
        reason = "the point could not be kept, and never becomes ready"
        self.assertEqual(ran.code, 4)
        self.assertEqual(ran.failure, {"failure": "conflict", "point": point["id"], "reason": reason, "why": why})
        self.assertEqual(self.did("point", "get", point["id"])["failed"], why)
        failure = self.refused(4, "disk", "copy", point["disks"][0]["disk"])
        self.assertEqual(failure["why"], f"its point {point['id']} failed: {why}")

    def test_a_machine_that_ends_while_it_is_captured(self):
        self.play(machines={"web": {"capture": "ends"}})
        web = self.web()["id"]
        point = self.did("machine", "capture", web)["id"]
        failure = self.refused(4, "point", "wait", point)
        self.assertEqual(failure["why"], "its machine stopped before the point's state was kept")
        self.assertEqual(self.did("machine", "get", web)["phase"], "stopped")

    def test_a_machine_that_stops_too_early_takes_its_point_with_it(self):
        self.play(machines={"web": {"capture_takes": 3, "stop_takes": 0}})
        web = self.web()["id"]
        point = self.did("machine", "capture", web)["id"]
        self.did("machine", "stop", web, "--force", "--wait")
        time.sleep(3)
        kept = self.did("point", "get", point)
        self.assertFalse(kept["ready"])
        self.assertEqual(kept["failed"], "its machine stopped before the point's state was kept")

    def test_a_copy_may_not_start(self):
        for start, phase, more in (
            ("waits", ("stopped", "running"), {"waiting": "no worker has room for it"}),
            ("hangs", ("stopped", "running"), {"on": "worker-0"}),
            ("ends", ("stopped", "stopped"), {}),
        ):
            with self.subTest(start):
                self.play(machines={"later-*": {"start": start, "start_takes": 0}})
                point = self.did("machine", "capture", self.web()["id"])
                self.did("point", "wait", point["id"])
                disk = self.did("disk", "copy", point["disks"][0]["disk"])["id"]
                words = ["--net", f"main={self.did('network', 'create')['id']}", "--name", "later-1"]
                fork = self.did("machine", "create", disk, "--point", point["id"], *words)["id"]
                seen = self.did("machine", "get", fork)
                self.assertEqual((seen["phase"], seen["wanted"]), phase)
                self.assertEqual({key: seen[key] for key in ("on", "waiting", "calledOff") if key in seen}, more)
                self.did("machine", "stop", fork, "--force", "--wait")
                self.did("machine", "remove", fork)

    def test_a_copy_that_is_called_off(self):
        self.play(machines={"later-*": {"start": "called off"}})
        with self.assertRaisesRegex(AssertionError, "the operation was called off"):
            self.fork()
        off = self.did("machine", "list", "--name", "later-1")["machines"][0]
        self.assertEqual((off["wanted"], off["calledOff"]["doing"]), ("stopped", "start"))
        self.assertRegex(off["calledOff"]["why"], r"^its point pnt_\w+ failed: the pool is full$")

    def test_a_machine_that_the_user_made_of_a_copy_is_one_too(self):
        fork = self.fork("later-1", None, "--label", "later.name=later-1")
        self.last(fork, 5 * DAY)
        own = self.did("machine", "get", self.fork("prod", fork))
        self.assertEqual(own["labels"], {"later.name": "later-1"})
        self.assertGreater(self.look(own["id"])["date"], time.time() + 5 * DAY - 60)
        self.assertEqual(self.skip(own["id"], 1).trip[-1]["ahead_ns"], (5 * DAY + 1) * S)


class Trips(Fake):
    def test_a_trip_takes_a_copy_ahead_and_leaves_the_machine(self):
        self.play(still=True)
        fork = self.fork()
        before, web = self.look(fork), self.look(self.web()["id"])
        ran = self.skip(fork, 25 * DAY, 400)
        there = ran.trip[-1]
        self.assertEqual([word["end"] for word in ran.trip], [2, 3])
        self.assertEqual((there["gone_ns"], there["ahead_ns"], there["hops"]), (25 * DAY * S, 25 * DAY * S, 5400))
        after = self.look(fork)
        self.assertEqual((after["uptime"] - before["uptime"], after["date"] - before["date"]), (25 * DAY, 25 * DAY))
        self.assertEqual((after["boot"], after["start"]), (before["boot"], before["start"]))
        self.assertEqual(self.look(self.web()["id"]), web)
        self.assertEqual(self.skip(fork).trip[0], self.skip(fork).trip[0] | {"end": 1, "ahead_ns": 25 * DAY * S})

    def test_what_is_refused(self):
        web, fork = self.web()["id"], self.fork()
        for code, reason, asked in (
            (4, "this machine is not a copy of another: skipping cannot be undone, so it is refused", (web, 10)),
            (2, "a machine is skipped at most 40 days at a time", (fork, 41 * DAY)),
            (2, "a stride is at most 400 s: the machine's own clock does not bear a longer one", (fork, DAY, 401)),
        ):
            ran = self.skip(*asked)
            self.assertEqual((ran.code, ran.out, ran.failure["reason"]), (code, "", reason))
        self.assertEqual(self.last(web, 10, own_risk=True)[0], "THERE")
        self.assertEqual(self.skip(fork, 1, fault=6).code, 4)
        self.did("machine", "stop", fork, "--force", "--wait")
        self.assertEqual(self.skip(fork, 10).failure["phase"], "stopped")

    def test_a_vmm_that_is_not_patched(self):
        self.play(machines={"*": {"patched": False}})
        ran = self.skip(self.fork(), 10)
        self.assertEqual(ran.code, 3)
        self.assertEqual(ran.failure, {"failure": "missing", "reason": "the machine has no such guest service"})

    def test_a_service_that_exits_on_the_way_ends_the_trip(self):
        dies = [{"at": 2.25 * DAY, "does": "exits"}]
        self.play(still=True, originals=[{"age": 0}], machines={"later-*": {"service": dies}})
        fork = self.fork()
        self.assertEqual(self.last(fork, 2 * DAY)[0], "THERE")
        self.assertEqual(self.last(fork, 2 * DAY), ("OFF", "the machine powered itself off", DAY / 4))
        self.assertEqual(self.did("machine", "get", fork)["phase"], "stopped")
        self.assertEqual(self.ask(fork).code, 125)

    def test_a_service_that_restarts_and_a_machine_that_does(self):
        self.play(still=True, originals=[{"age": 0}], machines={
            "later-1": {"service": [{"at": 100, "does": "restarts"}, {"at": 200, "does": "restarts"}]},
            "later-2": {"service": [{"at": 100, "does": "reboots"}]},
        })
        one, two = self.fork("later-1"), self.fork("later-2")
        before = self.look(two)
        self.assertEqual(self.last(one, 1000), ("THERE", "", 1000))
        self.assertEqual(self.look(one)["start"], 20000)
        self.assertEqual(self.last(two, 1000), ("STOPPED", "the machine restarted itself", 100))
        after = self.look(two)
        self.assertNotEqual(after["boot"], before["boot"])
        self.assertLess(after["uptime"], 60)
        self.assertLess(abs(after["date"] - time.time()), 60)
        self.assertEqual(self.skip(two, 10).code, 4)

    def test_harm_done_by_a_stride_shows_later_and_in_copies_too(self):
        silent = [{"from": 20 * 3600, "strode": 3 * 3600, "code": 1}]
        self.play(still=True, originals=[{"age": 0}], machines={"later-*": {"check": silent}})
        strided, exact = self.fork("later-1"), self.fork("later-2")
        self.last(strided, 4 * 3600, 400)
        self.last(exact, 4 * 3600)
        self.assertEqual([self.ask(strided).code, self.ask(exact).code], [0, 0])
        copy = self.fork("later-3", strided)
        for machine, code in ((copy, 1), (exact, 0)):
            self.last(machine, 16 * 3600)
            self.assertEqual(self.ask(machine).code, code)

    def test_a_service_that_notices_by_a_timer_of_its_own(self):
        """It is due every 300 s, and goes off at the end of the stride that passes it: all after it are moved."""
        ends = {"loop": 300, "service": [{"at": 1300, "does": "exits"}]}
        again = {"loop": 300, "service": [{"at": 1300, "does": "restarts"}], "check": [{"noticed": 1300, "code": 1}]}
        self.play(still=True, originals=[{"age": 0}], machines={"later-*-ends": ends, "later-*-again": again})
        for ways, noticed in (([(9000, 0)], 1500), ([(9000, 400)], 1600), ([(400, 400), (9000, 0)], 1300)):
            with self.subTest(ways):
                fork = self.fork(f"later-{len(ways)}-ends")
                *_, (end, _, gone) = [self.last(fork, *way) for way in ways]
                self.assertEqual((end, gone), ("OFF", noticed - sum(span for span, _ in ways[:-1])))
        fork = self.fork("later-1-again")
        for span, start, code in ((1499, 47, 0), (1, 150000, 1), (299, 150000, 1), (1, 180000, 1)):
            self.assertEqual(self.last(fork, span)[0], "THERE")
            self.assertEqual((self.look(fork)["start"], self.ask(fork).code), (start, code))

    def test_a_trip_ends_as_the_scenario_says(self):
        self.play(still=True, machines={"later-*": {"trips": [
            {"times": 1, "end": "NO_TIMER"},
            {"times": 1, "end": "NO_PROGRESS", "gets": 7},
            {"times": 1, "end": "OUT_OF_TIME"},
            {"times": 1, "end": "STOPPED"},
            {"times": 1, "end": 12, "why": "new"},
            {"times": 1, "last": {"gone_ns": None}},
            {"times": 1, "end": "OFF", "does": None},
            {"times": 1, "end": "OFF", "does_after": 3},
        ]}})
        fork = self.fork()
        self.assertEqual(self.last(fork, 100)[0::2], ("NO_TIMER", 50))
        self.assertEqual(self.last(fork, 100)[0::2], ("NO_PROGRESS", 7))
        self.assertEqual(self.last(fork, 100)[:2], ("OUT_OF_TIME", "it took longer than 60 s"))
        self.assertEqual(self.last(fork, 100)[:2], ("STOPPED", "the machine is being captured or stopped"))
        new = self.skip(fork, 100).trip[-1]
        self.assertEqual((new["end"], new["why"]), (12, "new"))
        self.assertEqual(self.last(fork, 100), ("THERE", "", 0))
        self.assertEqual(self.last(fork, 100)[0], "OFF")
        self.assertEqual(self.did("machine", "get", fork)["phase"], "running")
        self.assertEqual(self.last(fork, 100)[0], "OFF")
        self.assertEqual(self.did("machine", "get", fork)["phase"], "running")
        time.sleep(3)
        self.assertEqual(self.did("machine", "get", fork)["phase"], "stopped")

    def test_a_trip_whose_last_word_is_missing(self):
        self.play(machines={"later-*": {"trips": [
            {"times": 1, "end": "none", "says": 3},
            {"end": "broken", "does": "exits"},
        ]}})
        fork = self.fork()
        ran = self.skip(fork, 100)
        self.assertEqual((ran.code, [word["end"] for word in ran.trip]), (0, [2, 2, 2]))
        ran = self.skip(fork, 100)
        self.assertEqual((ran.code, len(ran.trip)), (7, 1))
        reason = "the machine's worker, or init in the machine, does not answer"
        self.assertEqual(ran.failure, {"failure": "unavailable", "machine": fork, "reason": reason})
        self.assertEqual(self.did("machine", "get", fork)["phase"], "stopped")

    def test_clocks_that_are_off_after_a_trip(self):
        self.play(still=True, machines={"later-*": {"trips": [{"date": -DAY, "uptime": -10}]}})
        fork = self.fork()
        before = self.look(fork)
        self.last(fork, DAY)
        after = self.look(fork)
        self.assertEqual((after["date"] - before["date"], after["uptime"] - before["uptime"]), (0, DAY - 10))

    def test_a_trip_that_is_under_way(self):
        self.play(machines={"later-*": {"trips": [{"times": 1, "says": 2, "end": "silent"}]}})
        fork = self.fork()
        running = self.travels(fork, 90)
        said = [skipping(base64.b64decode(json.loads(running.stdout.readline())["bytes"])) for _ in range(2)]
        self.assertEqual([word["end"] for word in said], [2, 2])
        self.assertEqual(self.skip(fork).trip[0]["end"], 2)
        self.assertEqual(self.skip(fork, 1).failure["reason"], "this machine is being skipped already")
        # Without its caller there is no trip any more, and the machine stays where it got.
        running.kill()
        self.assertEqual(running.communicate()[0], b"")
        self.assertEqual(self.last(fork, 1)[0], "THERE")

    def test_a_vx_that_dies_on_the_way(self):
        self.play(still=True, machines={"later-*": {"trips": [{"end": "killed", "gets": 10}]}})
        fork = self.fork()
        before = self.look(fork)
        running = self.travels(fork, 90)
        out, err = running.communicate()
        self.assertEqual((running.returncode, out.count(b"\n"), err), (137, 1, b""))
        self.assertEqual(self.look(fork)["uptime"], before["uptime"] + 10)

    def test_a_capture_ends_a_trip(self):
        self.play(machines={"later-*": {"trips": [{"times": 1, "says": 20, "every": 1}]}})
        fork = self.fork()
        running = self.travels(fork, 90)
        running.stdout.readline()
        self.did("machine", "capture", fork)
        said = running.communicate(timeout=30)[0].splitlines()
        last = skipping(base64.b64decode(json.loads(said[-1])["bytes"]))
        self.assertEqual((last["end"], last["why"]), (7, "the machine is being captured or stopped"))


class Scenarios(Fake):
    def test_the_machines_there_are_at_first(self):
        self.play(originals=[
            {"name": "twin", "blocks": {"data": "/data"}, "nets": ["main", "other"], "labels": {"a": "b"}},
            {"name": "twin", "architecture": "arm64"},
            {"name": "efi", "kind": "efi", "phase": "hibernated", "nets": []},
        ])
        first, second = self.did("machine", "list", "--name", "twin")["machines"]
        self.assertEqual([device["name"] for device in first["shape"]["devices"]], ["boot", "data", "main", "other"])
        self.assertEqual((first["labels"], second["needs"]["architecture"]), ({"a": "b"}, "arm64"))
        efi = self.did("machine", "list", "--phase", "hibernated")["machines"][0]
        self.assertEqual((efi["shape"]["kind"], "inside" in efi, "on" in efi), ("efi", False, False))

    def test_rules_for_commands(self):
        full = {"failure": "exhausted", "reason": "no worker has room for the machine"}
        self.play(commands=[
            {"words": "machine create * later-2*", "refuse": full},
            {"words": "machine get web", "times": 1, "cut": 9},
            {"words": "machine get web", "times": 1, "without": "id"},
            {"words": "machine get web", "times": 1, "exit": 137, "cut": 0},
            {"words": "network list*", "delay": 0.3, "linger": 0.3},
            {"words": "machine exec *", "refuse": {"failure": "unavailable", "reason": "lost"}},
        ])
        web = self.web()["id"]
        self.assertEqual(self.vx("machine", "get", web).out, '{\n  "id":')
        self.assertNotIn("id", self.did("machine", "get", web))
        killed = self.vx("machine", "get", web)
        self.assertEqual((killed.code, killed.out, killed.err), (137, "", ""))
        self.assertEqual(self.did("machine", "get", web)["id"], web)
        began = time.monotonic()
        self.did("network", "list")
        self.assertGreater(time.monotonic() - began, 0.6)
        self.assertEqual(self.ask(web).code, 125)
        self.fork("later-1")
        with self.assertRaisesRegex(AssertionError, "no worker has room for the machine"):
            self.fork("later-2")
        self.assertEqual(self.all()["log"][-1]["failed"], "exhausted")

    def test_the_log_counts_what_there_is(self):
        fork = self.fork()
        self.did("machine", "stop", fork, "--force", "--wait")
        self.did("machine", "remove", fork, "--disks", "all")
        log = self.all()["log"]
        self.assertEqual([entry["words"][1] for entry in log[-4:]], ["create", "create", "stop", "remove"])
        self.assertEqual([entry["machines"] for entry in log[-4:]], [1, 2, 2, 1])
        last = log[-1]
        self.assertEqual(last["words"][:2], ["machine", "remove"])
        self.assertEqual({key: last[key] for key in last if key not in ("words", "session")},
                         {"machines": 1, "running": 1, "points": 1, "disks": 1, "networks": 2})

    def test_the_log_has_what_was_asked_of_a_trip(self):
        self.last(self.fork(), 1000, 400)
        asked = self.all()["log"][-1]["asked"]
        self.assertEqual((asked["span_ns"], asked["stride_ns"], asked["within_ms"]), (1000 * S, 400 * S, 60000))

    def test_nodes_and_host_services(self):
        self.play(node={"cpus": 64}, hostServices=["proxy"])
        self.assertEqual(self.did("node", "list")["members"][0]["cpus"], 64)
        service = self.did("host-service", "list")["hostServices"][0]
        self.assertEqual(sorted(service), ["args", "at", "command", "image", "name", "variables"])

    def test_a_slip_in_a_scenario_is_told(self):
        for scenario in (
            {"machine": {}},
            {"commands": [{"words": "*", "wait": 1}]},
            {"machines": {"*": {"check": [{"exit": 1}]}}},
            {"machines": {"*": {"start": "wait"}}},
            {"machines": {"*": {"service": [{"at": 1, "does": "dies"}]}}},
        ):
            self.play(**scenario)
            with self.subTest(scenario), self.assertRaisesRegex(SystemExit, "the fake vx: "):
                self.vx("machine", "list")

    def test_many_at_once_as_programs(self):
        """Whatever the number of commands at a time, none undoes another's work, and
        lines end the same on every system."""
        running = [self.start("network", "create", "--name", f"é{number}") for number in range(8)]
        for one in running:
            out, err = one.communicate()
            self.assertEqual((one.returncode, err), (0, b""))
            self.assertNotIn(b"\r", out)
            self.assertTrue(out.endswith(b"}\n"))
        names = [network["name"] for network in self.did("network", "list")["networks"]]
        self.assertEqual(sorted(names), ["lab"] + [f"é{number}" for number in range(8)])


if __name__ == "__main__":
    unittest.main()
