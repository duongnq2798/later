#!/usr/bin/env python3
"""A `vx` 0.1.17 without a cluster, for the tests of `later`.

It knows the commands that `later` runs, and answers with the words, the JSON
and the exit codes of the real one: as in samples.jsonl, or where there is no
sample, as in virtax's source, whose file and line a comment then names. What it
does not know it refuses as vx refuses what vx does not know. It speaks --json
alone.

  LATER_FAKE_CLUSTER   The file that holds the cluster. The first command makes
                       it. Each command has it for itself while it uses it.
  LATER_FAKE_SCENARIO  A JSON file that says how things go, read anew by every
                       command. Without it, all goes well.

THE CLUSTER is one JSON object. networks, disks, points and machines hold, by id,
what vx prints of them. log has an entry for each command that vx could read, in
the order they began: its words, the session that this vx was in, which is 0 on
Windows, the kind of failure when the cluster refused it as `failed`, and how many
machines, running, points, disks and networks there were when it was done; a
point's own frozen disks do not count. An order to skip is there too, as `asked`.

THE SCENARIO is one JSON object, and each of its keys may be left out. Times are
in seconds, and may be fractions. An age is a machine's uptime.

  originals     the machines there are at first, one named web unless given:
                  {"name": "web", "age": 60, "phase": "running", "labels": {},
                   "tags": [], "blocks": {"data": "/data"}, "nets": ["main"],
                   "architecture": "x86-64", "kind": "oci", "layers": 1}
                blocks are the disks besides boot, and where they are mounted.
                layers are those of its memory: a point adds one, and of a
                machine that has 64 none is ever ready.
  still         true: machines' clocks go on by trips alone, so that no answer
                hangs on how fast the tests run
  lives         how long each command takes at the least; with still, machines
                live as long at each besides
  node          what is different of the worker in `node list`: {"cpus": 1}
  pool          the storage pool, in GiB: {"size": 16, "used": 0.5, "point": 0}.
                Each capture takes `point` more of it for good.
  hostServices  the names of the host services there are
  commands      rules for vx itself
  machines      {"web": {...}, "later-*-9d": {...}}: how things go for the
                machines whose name fits. A machine takes the keys of every
                pattern that fits it, and of the same key the last.

Of a list of rules the first that fits holds. One that says "times": 2 fits
twice, for each machine, and then no more: the cluster remembers it by its place
in the list. A pattern has * for any words, ? for a letter and [ab] for one of
these.

A rule of `commands`:
  words         a pattern for the words but --json: "machine create * later-*".
                A name fits where the words have an id.
  delay         waits this long, and then begins
  refuse        does nothing, and fails: {"failure": "exhausted", "reason": "…"}
  linger        waits this long when it is done, before its first word
  cut           prints only so many bytes
  without       leaves this key out of all that it prints
  exit          ends with this code, whatever came of it

Of a machine:
  patched       false: its vmm does not know of `later`
  lacks         programs that its image does not have: ["sh"]
  warns         what its sh prints to its errors before it does anything
  process       what its first process is called, node unless given
  listens       ["[::]:8080"] unless given
  connections   ["10.64.0.2:41000 10.64.0.9:5432"], each its own end and the
                other, and the state when that is not 01
  start         as a copy it "runs"; or "waits" for room, "hangs", "ends" at
                once, is "called off", or its service "restarts" at once
  start_off     as a copy, how far its date is off when it starts
  capture       a point of it is "kept"; or "waits" for room, "fails", or the
                machine "ends" before it is kept
  start_takes, stop_takes, capture_takes    0.1 unless given
  again_takes   how long a service that restarts is gone, 0 unless given. For so
                long the first process is init, as on virtax for a second.
  service       what its service does by the machine's own clock:
                  [{"at": AGE, "does": "exits"}]
                exits: virtax stops the machine. restarts: in the same machine.
                reboots: the whole machine, which is then no copy any more.
                "strode" as below may stand here too.
  loop          30: the service has a timer that goes off after 30 s and is then
                set anew, and does what `service` says only when that goes off:
                at AGE or later, and each time from then on. When a stride passes
                it, it goes off late, at the stride's end, and all that come
                after it are moved by that.
  once_ended    when it ended itself it is "stopped" at once; or "ending" or
                "missing" to all who want something in it, until `machine get`
                has said twice more that it runs
  tells         {"code": 7} or {"signal": "KILL"}: `machine get` says how the
                service ended by itself, as from virtax 0.1.21 on
  check         rules for what a command that is run in it answers
  trips         rules for how it is skipped

A rule of `check`:
  ask           only for commands that fit this pattern
  from          only from this age on
  dated         only from this date on, by the machine's own, since 1970
  strode        only when a stride took the machine, or one that it is a copy
                of, past this age
  counted       only from this age on by a clock of the service's own, which
                leaves out all that was gone by strides
  noticed       only when the timer of `loop` went off at this age or later
  unasked       only when no check has been asked for longer than this, neither
                in the machine nor in one that it is a copy of
  says, errors  its output
  size          so many bytes of output, of which `says` is the end
  code          0 unless given; null: vx does not say how it ended
  signal        "kill", in place of a code
  takes         how long it runs; --timeout kills it
  hangs         true: the machine never answers, --timeout or not
  does          what this has the service do, as in `service`
  unbegun       init cannot begin the command, and this is why
  looks         true: the rule is for the commands by which `later` looks at the
                machine, and for no other. What it does not say goes as ever.

A rule of `trips`:
  from, strode  as above
  gets          how far the machine gets: all the way when the end is THERE, and
                half of it otherwise
  says          how many messages come before the last word, 1 unless given
  every         how long between two of them, 0 unless given
  end           THERE unless given; any End of later.proto, or a number. Or
                "none": vx ends well, without a last word. "broken": the stream
                breaks. "silent": nothing more comes. "killed": vx dies.
  why           the reason, the vmm's own unless given
  last          what is different of the last word: {"gone_ns": null}
  does          what comes of the service at the end: "exits" when the end is
                OFF or BROKEN, and else null
  does_after    how long after the end, 0 unless given
  date, uptime  how far these clocks are off when it is over: {"date": -86400}

IN A MACHINE a command that names a file of /proc, or begins with `date` or
`hostname`, is taken for `later` looking at the machine, and is answered from
what the machine is. It may be sh -c or not, and use cat, echo, true, hostname
and date +%s, one after another by ; or && or on lines of their own, each with
2>/dev/null. Any other command is the user's, and `check` answers it.
"""
import base64
import contextlib
import fnmatch
import json
import os
import re
import shlex
import signal
import sys
import time

try:
    import msvcrt
except ImportError:
    msvcrt = None
    import fcntl

S = 1_000_000_000
THINGS = ("networks", "disks", "points", "machines")
# How long what hangs is left hanging, so that nothing is left behind by a test
# that forgets it.
FOREVER = 600
# cli/src/failure.rs:9
EXITS = {"invalid": 2, "missing": 3, "conflict": 4, "exhausted": 5, "forbidden": 6, "unavailable": 7}
# cli/src/inside.rs:28
EXEC_FAILED, INTERRUPTED = 125, 130
# worker/bin/src/work.rs:330
MOST_LAYERS = 64
SIGNALS = {"hup": 1, "int": 2, "quit": 3, "kill": 9, "term": 15}


def wait(seconds):
    # On a busy host even a sleep of nothing takes long.
    if seconds:
        time.sleep(seconds)


class Failure(Exception):
    def __init__(self, failure, reason, **details):
        super().__init__(reason)
        self.code = EXITS[failure]
        self.said = {"failure": failure, "reason": reason, **details}


# The messages of worker/vmm/proto/later/later.proto, each field at its number.

REQUEST = ["span_ns", "stride_ns", "within_ms", "fault", "own_risk"]
SKIPPING = ["end", "why", "ahead_ns", "gone_ns", "real_ns", "hops", "stayed", "figures"]
ENDS = ["IDLE", "GOING", "THERE", "OUT_OF_TIME", "NO_PROGRESS", "NO_TIMER", "STOPPED", "OFF", "BROKEN"]


def varint(number):
    out = bytearray()
    while number > 127:
        out.append(number & 127 | 128)
        number >>= 7
    return bytes(out) + bytes([number])


def field(number, value):
    if isinstance(value, str):
        value = value.encode()
    if isinstance(value, bytes):
        return varint(number << 3 | 2) + varint(len(value)) + value
    return varint(number << 3) + varint(value)


def encode(names, message, terse=False):
    """The bytes of a message. What is 0, false or empty is left out; in an
    entry of a map Google's library says it all the same, and prost, which the
    vmm is built with, does not: that is `terse`."""
    out = b""
    for number, name in enumerate(names, 1):
        value = message.get(name)
        if isinstance(value, dict):
            for key, count in sorted(value.items()):
                out += field(number, field(1, key) + (b"" if terse and not count else field(2, count)))
        elif value:
            out += field(number, value)
    return out


def order(said):
    """The SkipRequest in these bytes, whose fields are all numbers."""
    numbers, at = [], 0
    while at < len(said):
        number = shift = 0
        while True:
            if at == len(said):
                wrong = "failed to decode Protobuf message: invalid varint"
                raise Failure("invalid", f"the order to skip cannot be read: {wrong}")
            byte = said[at]
            number |= (byte & 127) << shift
            at, shift = at + 1, shift + 7
            if byte < 128:
                break
        numbers.append(number)
    read = dict.fromkeys(REQUEST, 0)
    for key, value in zip(numbers[::2], numbers[1::2]):
        if key & 7 == 0 and 0 < key >> 3 <= len(REQUEST):
            read[REQUEST[(key >> 3) - 1]] = value
    return read


# What a machine is, inside.


def booted(now, age=0):
    """The state of a machine that has been up for `age` ns: what it says of
    itself, and what its vmm knows of its time."""
    word = os.urandom(16).hex()
    return {
        "boot": f"{word[:8]}-{word[8:12]}-4{word[13:16]}-a{word[17:20]}-{word[20:]}",
        "start": 47,  # when its first process began, in hundredths of a second
        "age": age,
        "date": now,
        "at": now,  # the host's time when age and date were these
        "ahead": 0,
        "strode": [],  # from which age to which it went by strides
        "ticked": 0,  # at which age the timer of its loop went off last
        "asked": 0,  # at which age a check was asked last
        "layers": 1,
        "copy": False,
    }


def holds(rule, guest, asked=""):
    """Whether a rule of the scenario fits a machine as it is, and what it is asked."""
    age = guest["age"]
    if "counted" in rule and guest["age"] - sum(b - a for a, b in guest["strode"]) < rule["counted"] * S:
        return False
    if "strode" in rule and not any(a < rule["strode"] * S <= b for a, b in guest["strode"]):
        return False
    if rule.get("dated", 0) * S > guest["date"] or rule.get("noticed", 0) * S > guest["ticked"]:
        return False
    if "unasked" in rule and age - guest["asked"] <= rule["unasked"] * S:
        return False
    return rule.get("from", 0) * S <= age and fnmatch.fnmatchcase(asked, rule.get("ask", "*"))


def socket(end):
    """10.0.0.1:80 or [::1]:80 as /proc/net has it: in words of four bytes, the
    last of each first."""
    import ipaddress

    address, _, port = end.rpartition(":")
    packed = ipaddress.ip_address(address.strip("[]")).packed
    words = [packed[at : at + 4][::-1].hex().upper() for at in range(0, len(packed), 4)]
    return f"{''.join(words)}:{int(port):04X}"


def sockets(how, six):
    """/proc/net/tcp, or tcp6."""
    if six:
        lines = ["  sl  local_address                         remote_address                        st"]
    else:
        lines = ["  sl  local_address rem_address   st"]
    lines[0] += " tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode"
    known = [f"{own} {'[::]' if own.startswith('[') else '0.0.0.0'}:0 0A" for own in how.get("listens", ["[::]:8080"])]
    for one in known + how.get("connections", []):
        own, other, state = (one.split() + ["01"])[:3]
        if own.startswith("[") == six:
            lines.append(
                f"{len(lines) - 1:4}: {socket(own)} {socket(other)} {state} 00000000:00000000 00:00000000"
                f" 00000000     0        0 {521 + len(lines)} 1 0000000000000000 100 0 0 10 0"
            )
    return "".join(line + "\n" if six else f"{line:<149}\n" for line in lines)


def looked_at(script, machine, guest, how):
    """What a machine shows of itself: output, errors and exit code."""
    age = guest["age"] / S
    first, start = how.get("process", "node"), guest["start"]
    if start * S // 100 > guest["age"]:  # guest/init/src/machine.rs:1082, 669
        first, start = "init", 2
    # proc_pid_stat(5): the name may have spaces, and the start is the 22nd.
    stat = f"1 ({first}) S 0 1 1 0 -1 4194560 2467 0 11 0 35 8 0 0 20 0 11 0 {start}"
    files = {
        "/proc/sys/kernel/random/boot_id": guest["boot"] + "\n",
        "/proc/uptime": f"{age:.2f} {age * 0.97:.2f}\n",
        "/proc/1/stat": stat + " 280928256 8923 18446744073709551615" + " 0" * 27 + "\n",
        "/proc/net/tcp": sockets(how, six=False),
        "/proc/net/tcp6": sockets(how, six=True),
    }
    output, errors, code = "", "", 0
    for line in re.split(r"\s*(?:;|&&|\n)\s*", script.strip().rstrip(";")):
        words = shlex.split(line)
        quiet = "2>/dev/null" in words
        program, *rest = [word for word in words if word != "2>/dev/null"] or ["true"]
        wrong, code = "", 0
        if program == "cat":
            for name in rest:
                output += files.get(name, "")
                if name not in files:
                    wrong += f"cat: can't open '{name}': No such file or directory\n"
                    code = 1
        elif program == "echo":
            output += " ".join(rest) + "\n"
        elif program == "hostname":
            output += machine["name"] + "\n"
        elif [program, *rest] == ["date", "+%s"]:
            output += f"{guest['date'] // S}\n"
        elif program != "true":
            wrong, code = f"sh: {line}: not something that the fake vx knows\n", 127
        errors += "" if quiet else wrong
    return output, errors, code


# The cluster.


def taken(file):
    """Takes the system's own lock on `file`, unless another has it. It is let go
    when the file is closed, by a kill as well."""
    try:
        if msvcrt:
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def time_word(now):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(now // S)) + f".{now % S:09d}Z"


def fresh(what):
    """control/bin/src/api.rs:181"""
    prefix = {"network": "net", "disk": "dsk", "point": "pnt", "machine": "mch"}[what]
    return f"{prefix}_{os.urandom(10).hex()}"


class Cluster:
    """The cluster's file, which is this command's alone from `with` on, and
    written when that ends. It must not be held while something is waited for."""

    def __init__(self, path, scenario, words):
        self.path, self.scenario, self.words = path, scenario, words
        self.entry = None

    def read(self):
        """What the last command wrote, when no other has the file, or nothing."""
        self.lock = open(self.path + ".lock", "ab")
        while not taken(self.lock):
            time.sleep(0.002)
        if not os.path.exists(self.path):
            return None
        with open(self.path, encoding="utf-8") as file:
            return json.load(file)

    def write(self, all):
        with open(self.path + ".new", "w", encoding="utf-8", newline="\n") as file:
            file.write(json.dumps(all, ensure_ascii=False))
        # Windows refuses it while someone reads the file.
        for _ in range(500):
            with contextlib.suppress(PermissionError):
                return os.replace(self.path + ".new", self.path)
            time.sleep(0.01)
        raise TimeoutError(f"{self.path} is held open by another program")

    def __enter__(self):
        self.all = self.read()
        self.now, new = time.time_ns(), self.all is None
        if new:
            self.all = {name: {} for name in (*THINGS, "guests", "used")} | {"due": [], "log": []}
        self.networks, self.disks, self.points, self.machines = (self.all[things] for things in THINGS)
        # Of a machine as it is now, and of a point as its machine was then.
        self.guests = self.all["guests"]
        for original in self.scenario.get("originals", [{}]) if new else []:
            self.begin(**original)
        lives = 0
        if self.entry is None:
            lives = int(self.scenario.get("lives", 0) * S)
            self.entry = len(self.all["log"])
            session = os.getsid(0) if hasattr(os, "getsid") else 0
            self.all["log"].append({"words": self.words, "session": session})
        self.settle(lives)
        return self

    def __exit__(self, _kind, error, _trace):
        with self.lock:
            entry = self.all["log"][self.entry]
            if isinstance(error, Failure):
                entry["failed"] = error.said["failure"]
            elif error:
                return
            entry.update(
                machines=len(self.machines),
                running=sum(machine["phase"] == "running" for machine in self.machines.values()),
                points=len(self.points),
                disks=sum(not disk["frozen"] for disk in self.disks.values()),
                networks=len(self.networks),
            )
            self.write(self.all)

    def begin(self, name="web", age=60, phase="running", labels=None, tags=(), blocks=None, nets=("main",),
              architecture="x86-64", kind="oci", layers=1):
        """Adds a machine as `vx machine create` would have made it from an image."""
        env, image = {"NODE_VERSION": "10.8.0"}, "docker.io/library/node:10.8.0-alpine"
        network = next(iter(self.networks), None)
        if not network:
            network = self.add("network", {"name": "lab", "labels": {}, "tags": []})["id"]
        devices, size = [], {"cpus": 1, "memory": 256 << 20}
        for block, where in {"boot": None, **(blocks or {})}.items():
            disk = {"name": f"{name}-{block}", "labels": {}, "tags": [], "ready": True, "frozen": False}
            if block == "boot":
                says = {"args": ["node"], "command": [], "env": env, "image": image}
                disk |= {"size": 10 << 30, "says": says, "architecture": architecture}
            else:
                disk["size"] = 1 << 30
            devices.append({"kind": "block", "name": block, "disk": self.add("disk", disk)["id"]})
            if where:
                devices[-1]["mountAt"] = where
        machine = self.add("machine", {
            "name": name, "labels": labels or {}, "tags": list(tags), "phase": phase, "wanted": phase,
            "needs": {"architecture": architecture}, "shape": {"kind": kind, **size, "most": size, "devices": devices},
        })
        for net in nets:
            device = {"kind": "net", "name": net, "network": network, "address": self.address()}
            devices.append({**device, "egress": True, "names": []})
        if kind == "oci":
            inside = {"args": ["node", "/app/server.js"], "command": [], "env": env}
            machine["inside"] = {**inside, "envFrom": [], "files": [], "services": []}
        if phase in ("running", "paused"):
            machine["on"] = "worker-0"
        self.guests[machine["id"]] = booted(self.now, int(age * S)) | {"layers": layers}

    def add(self, what, thing):
        """Gives a new thing its id, unless it has one, and the time it was made."""
        thing.setdefault("id", fresh(what))
        thing["made"] = time_word(self.now)
        self.all[what + "s"][thing["id"]] = thing
        return thing

    def find(self, what, id):
        """cluster/src/apply.rs:1069"""
        if id not in self.all[what + "s"]:
            raise Failure("missing", f"no such {what}", **{what: id})
        return self.all[what + "s"][id]

    def address(self):
        """The lowest that no net has (cluster/src/apply.rs:2721)."""
        had = {device.get("address") for machine in self.machines.values() for device in machine["shape"]["devices"]}
        return next(word for word in (f"10.64.{n >> 8}.{n & 255}" for n in range(2, 65536)) if word not in had)

    def user(self, disk):
        """The machine that has the disk as a block."""
        for machine in self.machines.values():
            if any(device.get("disk") == disk for device in machine["shape"]["devices"]):
                return machine
        return None

    # The scenario.

    def how(self, id):
        said = {}
        for pattern, keys in self.scenario.get("machines", {}).items():
            if fnmatch.fnmatchcase(self.machines[id]["name"], pattern):
                said |= keys
        return said

    def first(self, rules, whose, fits):
        """The first rule that fits and is not used up, or else one that says nothing."""
        for number, rule in enumerate(rules):
            key = f"{whose} {number}"
            used = self.all["used"].get(key, 0)
            if used < rule.get("times", used + 1) and fits(rule):
                self.all["used"][key] = used + 1
                return rule
        return {}

    def rule(self):
        """The scenario's rule for this command."""
        named = {id: thing["name"] for things in THINGS for id, thing in self.all[things].items()}
        plain, by_name = " ".join(self.words), " ".join(named.get(word, word) for word in self.words)

        def fits(rule):
            return fnmatch.fnmatchcase(plain, rule["words"]) or fnmatch.fnmatchcase(by_name, rule["words"])

        return self.first(self.scenario["commands"], "command", fits)

    # What happens by itself.

    def soon(self, after, what, id):
        """Has `what`, a method below, happen to the thing in `after` seconds."""
        self.all["due"].append([self.now + int(after * S), what, id])

    def settle(self, lives):
        """Does what was due by now, and has the running machines' clocks go on:
        those that are still, by `lives` ns."""
        due = [one for one in self.all["due"] if one[0] <= self.now]
        self.all["due"] = [one for one in self.all["due"] if one[0] > self.now]
        for _, what, id in sorted(due, key=lambda one: one[0]):
            if any(id in self.all[things] for things in THINGS):
                getattr(self, what)(id)
        for id in self.machines:
            if self.alive(id):
                self.live(id, lives if self.scenario.get("still") else self.now - self.guests[id]["at"])
                self.guests[id]["at"] = self.now

    def alive(self, id):
        return self.machines[id]["phase"] == "running" and "ended" not in self.guests[id]

    def live(self, id, by, trip=False, strides=0):
        """Lets a machine's clocks go on by `by` ns, by `strides` ns at a time or
        else exactly, and its service do what it does on the way. Says how far
        they went, and what ended it if it ended."""
        went, how = 0, self.how(id)
        loop, step = int(how.get("loop", 0) * S), strides or 1
        while True:
            guest = self.guests[id]
            age, until = guest["age"], guest["age"] + by - went
            # From which age on `service` is looked at: with a loop only when its timer goes off, and then all of it.
            since, due = until if loop else age, max(age, guest["ticked"] + loop)
            if loop and due <= until:
                until = guest["ticked"] = min(until, age + -(-(due - age) // step) * step)
                since = 0
            if strides:
                guest["strode"].append([age, until])
            events = [
                (until if loop else int(event["at"] * S), event["does"])
                for event in how.get("service", [])
                if since < int(event["at"] * S) <= until and holds(event, guest)
            ]
            at, does = min(events, default=(until, None))
            guest["age"], guest["date"] = at, guest["date"] + at - age
            guest["ahead"] += at - age if trip else 0
            went += at - age
            if does:
                getattr(self, does)(id)
                if does != "restarts":
                    return went, does
            elif went == by:
                return went, None

    def exits(self, id):
        if tells := self.how(id).get("tells"):
            # By this alone virtax wants it stopped (cluster/src/apply.rs, Reported::Ended).
            self.machines[id] |= {"ended": tells, "wanted": "stopped"}
        if self.how(id).get("once_ended", "stopped") == "stopped":
            self.stopped(id)
        else:
            self.guests[id]["ended"] = 2

    def stopped(self, id):
        self.guests[id].pop("ended", None)
        self.machines[id] |= {"phase": "stopped", "wanted": "stopped"}
        self.machines[id].pop("on", None)
        for point in self.points.values():
            if point["of"] == id and not point["ready"]:
                self.fails(point["id"])

    def restarts(self, id):
        gone = int(self.how(id).get("again_takes", 0) * S)
        self.guests[id]["start"] = (self.guests[id]["age"] + gone) * 100 // S

    def reboots(self, id):
        self.guests[id] = booted(self.now)

    def runs(self, id):
        """A machine that was made from a point starts."""
        machine = self.machines[id]
        if machine["wanted"] != "running":
            return
        point = self.points.get(machine["from"], {"ready": True})
        if "failed" in point:
            self.called_off(id, point["failed"])
        elif not point["ready"]:
            self.soon(0.02, "runs", id)
        else:
            guest = self.guests[id]
            # One that was never skipped is given the host's time.
            off = int(self.how(id).get("start_off", 0) * S)
            guest |= {"at": self.now, "date": (guest["date"] if guest["ahead"] else self.now) + off}
            machine["phase"] = "running"
            del machine["from"]
            if does := {"ends": self.exits, "restarts": self.restarts}.get(self.how(id).get("start")):
                does(id)

    def called_off(self, id, why="the pool is full"):
        """cluster/src/apply.rs:5008"""
        machine = self.machines[id]
        why = f"its point {machine.pop('from')} failed: {why}"
        self.stopped(id)
        machine["calledOff"] = {"doing": "start", "why": why}

    def ready(self, id):
        if id in self.disks:
            self.disks[id]["ready"] = True
            return
        point = self.points[id]
        for thing in [point] + [self.disks[disk["disk"]] for disk in point["disks"]]:
            thing["ready"] = "failed" not in point

    def fails(self, id):
        """cluster/src/apply.rs:4920"""
        point = self.points[id]
        point["failed"] = "its machine stopped before the point's state was kept"
        for disk in point["disks"]:
            self.disks[disk["disk"]]["failed"] = f"its point {id} failed: {point['failed']}"


# The commands.

COMMANDS = {}


def command(name, /, *places, **options):
    """A command of vx: the arguments it must have, and its options. Of an option
    is said how its value is read, in a list when it may be given many times;
    None is one without a value."""

    def known(run):
        COMMANDS[name] = run, places, {f"--{option}": reads for option, reads in options.items()}
        return run

    return known


def parse(words, places, options):
    """Reads the words after a command's name as vx does, which reads them with
    clap: an option may stand anywhere before --, its value after = or next."""
    said = {name[2:]: [] if isinstance(reads, list) else None for name, reads in options.items()}
    words, loose, given = list(words), [], set()
    while words:
        word = words.pop(0)
        if word == "--":
            loose += words
            break
        if len(word) < 2 or word[0] != "-":
            loose.append(word)
            continue
        name, equals, value = word.partition("=")
        if name not in options:
            raise Failure("invalid", f"unexpected argument '{name}' found")
        reads, many = options[name], isinstance(options[name], list)
        shown = name if reads is None else f"{name} <{name[2:].upper()}>"
        if name in given and not many:
            raise Failure("invalid", f"the argument '{shown}' cannot be used multiple times")
        given.add(name)
        if reads is None:
            said[name[2:]] = True
            continue
        if not equals:
            if not words or words[0].startswith("--"):
                raise Failure("invalid", f"a value is required for '{shown}' but none was supplied")
            value = words.pop(0)
        try:
            value = (reads[0] if many else reads)(value)
        except ValueError as wrong:
            raise Failure("invalid", f"invalid value '{value}' for '{shown}': {wrong}") from None
        said[name[2:]] = said[name[2:]] + [value] if many else value
    if places and places[-1] == "WORDS":
        places = places[:-1]
        said["words"], loose = loose[len(places) :], loose[: len(places)]
    if len(loose) < len(places):
        lacks = " ".join(f"<{place}>" for place in places[len(loose) :])
        raise Failure("invalid", f"the following required arguments were not provided: {lacks}")
    if len(loose) > len(places):
        raise Failure("invalid", f"unexpected argument '{loose[len(places)]}' found")
    return said | {place.lower(): word for place, word in zip(places, loose)}


def pair(word):
    key, equals, value = word.partition("=")
    if not key or not equals:
        raise ValueError(f"'{word}' is not key=value")
    return key, value


def span(word):
    """cli/src/words.rs:271"""
    if word.isdecimal():
        return int(word)
    if not re.fullmatch(r"(\d+[smhd])+", word):
        raise ValueError(f"'{word}' is not a span of time, such as 30s, 10m or 1h30m")
    return sum(int(n) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[unit] for n, unit in re.findall(r"(\d+)(.)", word))


def block(word):
    """cli/src/words.rs:469"""
    found = re.fullmatch(r"([^=]+)=([^:]+)(?::(.+))?", word)
    if not found:
        raise ValueError(f"'{word}' is not a block, written NAME=DISK or NAME=DISK:PATH")
    return found.groups()


def net(word):
    """cli/src/words.rs:487, without the address"""
    name, _, network = word.partition("=")
    if not name or not network or ":" in network:
        raise ValueError(f"'{word}' is not a net, written NAME=NETWORK or NAME=NETWORK:ADDRESS")
    return name, network


def egress(word):
    """cli/src/words.rs:453, without the rules"""
    net, _, said = word.partition("=")
    if not net or said not in ("all", "none"):
        raise ValueError(f"'{word}' is not what a net may send out, written NET=all, NET=none or NET=RULE")
    return net, said == "all"


DESCRIBE = {"name": str, "label": [pair], "tag": [str]}


def described(said, source=None):
    """A new thing's name, labels and tags. Labels and tags are its source's when
    none is given, and the name never is (cluster/src/apply.rs:354, 389)."""
    source = source or {"labels": {}, "tags": []}
    return {
        "name": said["name"] or "",
        "labels": dict(said["label"]) or dict(source["labels"]),
        "tags": list(dict.fromkeys(said["tag"])) or list(source["tags"]),
    }


def matching(things, said):
    """cluster/src/apply.rs:367"""
    return [
        thing
        for thing in things.values()
        if said["name"] in (None, thing["name"])
        and all(thing["labels"].get(key) == value for key, value in said["label"])
        and all(tag in thing["tags"] for tag in said["tag"])
    ]


def devices(machine, kind):
    return [device for device in machine["shape"]["devices"] if device["kind"] == kind]


def wrong_phase(**phases):
    return Failure("conflict", "the machine cannot do this in the phase it is in", **phases)


def settled(machine):
    """cluster/src/apply.rs:3388"""
    if machine["phase"] != machine["wanted"]:
        raise wrong_phase(phase=machine["phase"], toward=machine["wanted"])


@command("network create", **DESCRIBE)
def network_create(cluster, said, out):
    with cluster:
        return cluster.add("network", described(said))


@command("network list", **DESCRIBE)
def network_list(cluster, said, out):
    with cluster:
        return {"networks": matching(cluster.networks, said)}


@command("network remove", "ID")
def network_remove(cluster, said, out):
    with cluster:
        network = cluster.find("network", said["id"])["id"]
        if any(net["network"] == network for machine in cluster.machines.values() for net in devices(machine, "net")):
            raise Failure("conflict", "machines still have nets on the network", network=network)
        del cluster.networks[network]
        return {"removed": network}


def whole(disk):
    """Refuses a disk that is not ready, or never will be (cluster/src/apply.rs:2433, 2544)."""
    if "failed" in disk:
        reason = "the disk could not be made, and never becomes ready"
        raise Failure("conflict", reason, disk=disk["id"], why=disk["failed"])
    if not disk["ready"]:
        raise Failure("conflict", "it is still being made", disk=disk["id"])


def in_use(disk, machine):
    return Failure("conflict", "a machine has the disk as a block", disk=disk, machine=machine)


@command("disk copy", "ID", **DESCRIBE)
def disk_copy(cluster, said, out):
    with cluster:
        source = cluster.find("disk", said["id"])
        whole(source)
        # A disk that a worker writes to is let go of first.
        user = cluster.user(source["id"])
        copy = {key: source[key] for key in ("size", "says", "architecture") if key in source}
        copy |= {**described(said, source), "frozen": False, "ready": not (user and "on" in user)}
        copy = cluster.add("disk", copy)
        if not copy["ready"]:
            cluster.soon(0.1, "ready", copy["id"])
        return copy


@command("disk get", "ID")
def disk_get(cluster, said, out):
    with cluster:
        return cluster.find("disk", said["id"])


@command("disk list", **DESCRIBE, frozen=None, unused=None)
def disk_list(cluster, said, out):
    with cluster:
        found = matching(cluster.disks, said)
        found = [disk for disk in found if disk["frozen"] or not said["frozen"]]
        return {"disks": [disk for disk in found if not said["unused"] or not cluster.user(disk["id"])]}


@command("disk wait", "ID")
def disk_wait(cluster, said, out):
    with cluster:
        cluster.find("disk", said["id"])
    out.status(f"Waiting for the disk {said['id']}…")
    while True:
        with cluster:
            disk = cluster.find("disk", said["id"])
            if "failed" in disk:
                raise Failure("conflict", "the disk could not be made", disk=disk["id"], why=disk["failed"])
            if disk["ready"]:
                return disk
        time.sleep(0.02)


def remove_disk(cluster, id):
    """cluster/src/apply.rs:2496"""
    cluster.find("disk", id)
    if user := cluster.user(id):
        raise in_use(id, user["id"])
    for point in cluster.points.values():
        if any(disk["disk"] == id for disk in point["disks"]):
            raise Failure("conflict", "a point still has the disk", disk=id, point=point["id"])
    del cluster.disks[id]


@command("disk remove", "ID")
def disk_remove(cluster, said, out):
    with cluster:
        remove_disk(cluster, said["id"])
        return {"removed": said["id"]}


@command("point get", "ID")
def point_get(cluster, said, out):
    with cluster:
        return cluster.find("point", said["id"])


@command("point list", **DESCRIBE, machine=str)
def point_list(cluster, said, out):
    with cluster:
        return {"points": [point for point in matching(cluster.points, said) if said["machine"] in (None, point["of"])]}


@command("point wait", "ID")
def point_wait(cluster, said, out):
    with cluster:
        cluster.find("point", said["id"])
    out.status(f"Waiting for the point {said['id']}…")
    while True:
        with cluster:
            point = cluster.find("point", said["id"])
            if "failed" in point:
                reason = "the point could not be kept, and never becomes ready"
                raise Failure("conflict", reason, point=point["id"], why=point["failed"])
            if point["ready"]:
                return point
        time.sleep(0.02)


@command("point remove", "ID")
def point_remove(cluster, said, out):
    """Its own frozen disks go with it (cluster/src/apply.rs:4219)."""
    with cluster:
        point = cluster.find("point", said["id"])
        for disk in point["disks"]:
            del cluster.disks[disk["disk"]]
        del cluster.points[point["id"]], cluster.guests[point["id"]]
        if point["of"] in cluster.machines:
            cluster.machines[point["of"]].pop("waiting", None)
        return {"removed": point["id"]}


@command("machine get", "MACHINE")
def machine_get(cluster, said, out):
    with cluster:
        machine = cluster.find("machine", said["machine"])
        guest = cluster.guests[machine["id"]]
        if "ended" in guest:
            guest["ended"] -= 1
            if guest["ended"] < 0:
                cluster.stopped(machine["id"])
        return machine


@command("machine list", **DESCRIBE, on=str, phase=str, kind=str, network=str, disk=str)
def machine_list(cluster, said, out):
    def fits(machine):
        return (
            said["on"] in (None, machine.get("on"))
            and said["phase"] in (None, machine["phase"])
            and said["kind"] in (None, machine["shape"]["kind"])
            and (not said["network"] or any(net["network"] == said["network"] for net in devices(machine, "net")))
            and (not said["disk"] or any(one["disk"] == said["disk"] for one in devices(machine, "block")))
        )

    with cluster:
        return {"machines": [machine for machine in matching(cluster.machines, said) if fits(machine)]}


@command("machine update", "MACHINE", **DESCRIBE)
def machine_update(cluster, said, out):
    """What is given takes the place of what there was, all labels at once
    (cluster/src/apply.rs:354, 1058)."""
    given = {"name": said["name"], "labels": dict(said["label"]), "tags": list(dict.fromkeys(said["tag"]))}
    with cluster:
        machine = cluster.find("machine", said["machine"])
        machine |= {key: value for key, value in given.items() if value or value == ""}
        return machine


@command("machine capture", "MACHINE", **DESCRIBE)
def machine_capture(cluster, said, out):
    """cluster/src/apply.rs:4103"""
    with cluster:
        machine = cluster.find("machine", said["machine"])
        settled(machine)
        if machine["phase"] == "stopped":
            raise wrong_phase(phase="stopped")
        guest, how = cluster.guests[machine["id"]], cluster.how(machine["id"])
        # Init readies the machine, and no trip may be under way then.
        guest["called_off"] = True
        # What hibernation kept is there already.
        ready = machine["phase"] == "hibernated"
        disks = []
        for device in devices(machine, "block"):
            source = cluster.disks[device["disk"]]
            frozen = {key: source[key] for key in ("size", "says", "architecture") if key in source}
            frozen |= {"name": "", "labels": {}, "tags": [], "frozen": True, "ready": ready}
            disks.append({"name": device["name"], "disk": cluster.add("disk", frozen)["id"]})
        point = {**described(said, machine), "of": machine["id"], "disks": disks, "ready": ready}
        point |= {key: machine[key] for key in ("shape", "inside", "needs") if key in machine}
        id = cluster.add("point", point)["id"]
        full = guest["layers"] >= MOST_LAYERS
        guest["layers"] += 1
        cluster.guests[id] = json.loads(json.dumps(guest))
        if full:  # worker/bin/src/work.rs:335, 11376
            guest["layers"] -= 1
            machine["waiting"] = (
                f"its capture as point {id} has not gone through yet, and is tried again: its memory on this worker has"
                f" {MOST_LAYERS} layers, as many as a region may have, and cannot be frozen once more"
            )
        elif how.get("capture") == "waits":
            machine["waiting"] = "the pool is full"
        elif how.get("capture") == "ends":
            cluster.soon(how.get("capture_takes", 0.1), "exits", machine["id"])
        elif not ready:
            cluster.soon(how.get("capture_takes", 0.1), "fails" if how.get("capture") == "fails" else "ready", id)
        return point


@command("machine create", "DISK", **DESCRIBE, point=str, block=[block], net=[net], egress=[egress], wait=None)
def machine_create(cluster, said, out):
    """A machine from a point, which is the only kind that `later` makes
    (cluster/src/apply.rs:2991, 3128)."""
    if not said["point"]:
        raise Failure("invalid", "the fake vx makes a machine from a point alone")
    names = [name for name, _ in said["net"]]
    for name, _ in said["egress"]:
        if name not in names:
            raise Failure("invalid", "--egress names a net that no --net gives", net=name)
    with cluster:
        point = cluster.find("point", said["point"])
        if "failed" in point:
            reason = "the point could not be kept, and never becomes ready"
            raise Failure("conflict", reason, point=point["id"], why=point["failed"])
        blocks = [("boot", said["disk"], None), *said["block"]]
        had = set()
        for name in [name for name, _, _ in blocks] + names:
            if name in had:
                raise Failure("invalid", "two devices of a machine have the same name", name=name)
            had.add(name)
        machine = {
            "id": fresh("machine"), **described(said, point),
            "phase": "stopped", "wanted": "running", "from": point["id"],
            "shape": {**point["shape"], "devices": []},
            **{key: point[key] for key in ("inside", "needs") if key in point},
        }
        given = machine["shape"]["devices"]
        for name, disk, where in blocks:
            usable(cluster, disk, machine)
            given.append({"kind": "block", "name": name, "disk": disk} | ({"mountAt": where} if where else {}))
        for name, network in said["net"]:
            cluster.find("network", network)
            open_to = dict(said["egress"]).get(name, True)
            given.append({"kind": "net", "name": name, "network": network, "egress": open_to, "names": []})
        lines_up(point["shape"]["devices"], given)
        id = cluster.add("machine", machine)["id"]
        for device in devices(machine, "net"):
            device["address"] = cluster.address()
        guest = cluster.guests[id] = json.loads(json.dumps(cluster.guests[point["id"]]))
        # The vmm takes a machine for a copy by these two.
        given = {one["name"]: one["address"] for one in devices(machine, "net")}
        guest["copy"] = guest["ahead"] > 0 or any(one["address"] != given[one["name"]] for one in devices(point, "net"))
        how = cluster.how(id)
        if how.get("start") == "waits":
            machine["waiting"] = "no worker has room for it"  # cluster/src/apply.rs:3363
        else:
            machine["on"] = "worker-0"
        if how.get("start") not in ("waits", "hangs"):
            cluster.soon(how.get("start_takes", 0.1), "called_off" if how.get("start") == "called off" else "runs", id)
        if not said["wait"]:
            return machine
    out.status(f"Creating machine {id}")
    # As the real one, it never sees a machine that ran and stopped in between.
    return wait_for(cluster, id, "running")


def usable(cluster, disk, machine):
    """cluster/src/apply.rs:2544"""
    whole(cluster.find("disk", disk))
    if cluster.disks[disk]["frozen"]:
        raise Failure("conflict", "a frozen disk can be copied, and no machine can have it as a block", disk=disk)
    if user := cluster.user(disk):
        raise in_use(disk, user["id"])
    if any(device["disk"] == disk for device in devices(machine, "block")):
        raise in_use(disk, machine["id"])


def lines_up(theirs, ours):
    """cluster/src/apply.rs:3087"""
    theirs, ours = ([(device["name"], device["kind"]) for device in some] for some in (theirs, ours))
    for one, others in [(one, ours) for one in theirs] + [(one, theirs) for one in ours]:
        if one not in others:
            reason = "the devices do not line up with the point the machine is to start from"
            raise Failure("conflict", reason, device=one[0])


def wait_for(cluster, id, phase):
    """cli/src/arrive.rs:276"""
    while True:
        with cluster:
            machine = cluster.find("machine", id)
            if phase == "running" and "calledOff" in machine:
                raise Failure("conflict", "the operation was called off", machine=id, **machine["calledOff"])
            if machine["phase"] == phase:
                return machine
        time.sleep(0.02)


@command("machine stop", "MACHINE", force=None, grace=span, wait=None)
def machine_stop(cluster, said, out):
    id = said["machine"]
    with cluster:
        machine = cluster.find("machine", id)
        if machine["phase"] == "stopped":
            for key in ("on", "waiting"):
                machine.pop(key, None)
        elif machine["wanted"] != "stopped":
            cluster.guests[id]["called_off"] = True
            cluster.soon(cluster.how(id).get("stop_takes", 0.1), "stopped", id)
        machine["wanted"] = "stopped"
        if not said["wait"]:
            answer = {"machine": id, "wanted": "stopped"}
            return answer if said["force"] else answer | {"gently": 10 if said["grace"] is None else said["grace"]}
    out.status(f"Stopping machine {id}")
    wait_for(cluster, id, "stopped")
    return {"machine": id, "phase": "stopped"}


def too(word):
    if word not in ("boot", "all"):
        raise ValueError("possible values: boot, all")
    return word


@command("machine remove", "MACHINE", disks=too)
def machine_remove(cluster, said, out):
    """Its disks stay unless they are asked for, one after another
    (cluster/src/apply.rs:3263, sdk/rust/src/machines.rs:1512)."""
    with cluster:
        machine = cluster.find("machine", said["machine"])
        settled(machine)
        if machine["wanted"] not in ("stopped", "hibernated"):
            raise wrong_phase(phase=machine["wanted"])
        left = [device["disk"] for device in devices(machine, "block")]
        del cluster.machines[machine["id"]], cluster.guests[machine["id"]]
        going = {None: 0, "boot": 1, "all": len(left)}[said["disks"]]
        for disk in left[:going]:
            remove_disk(cluster, disk)
        return {"removed": machine["id"], "disks": left[:going], "left": left[going:]}


@command("host-service list")
def host_service_list(cluster, said, out):
    """cluster/proto/virtax/cluster/services.proto:7"""
    service = {"at": "169.254.1.1:80", "image": "docker.io/library/proxy:1", "command": [], "args": [], "variables": {}}
    with cluster:
        return {"hostServices": [{"name": name, **service} for name in cluster.scenario.get("hostServices", [])]}


@command("node list")
def node_list(cluster, said, out):
    with cluster:
        given = sum(machine["shape"]["memory"] for machine in cluster.machines.values() if "on" in machine)
    node = {"applies": {"from": 5, "to": 9}, "build": "9765f1adf02b3a3f", "cpus": 2, "memoryTotal": 8316989440}
    member = {**node, "health": "alive", "membership": "serving"}
    worker = {
        **member, "name": "worker-0", "kind": "worker", "at": "10.255.255.249", "has": {"architecture": "x86-64"},
        "placement": "included", "overcommit": 2.0, "memoryGiven": given, "memoryInUse": 1636896768,
        "memoryReclaimable": 2451156992, "pool": 17179869184, "poolFree": 16710107136,
        **cluster.scenario.get("node", {}),
    }
    control = {**node, "name": "ctl-0", "kind": "control", "at": "10.255.255.251", "architecture": "x86-64"}
    ingress = {**member, "name": "ingress-0", "kind": "ingress", "at": "10.255.255.250", "architecture": "x86-64"}
    return {"leader": "ctl-0", "controls": [control], "members": [worker, ingress]}


@command("cluster pool")
def cluster_pool(cluster, said, out):
    """control/bin/src/cluster/pool.rs:75"""
    with cluster:
        captures = sum(entry["words"][:2] == ["machine", "capture"] for entry in cluster.all["log"])
    pool = {"size": 16, "used": 0.5, "point": 0} | cluster.scenario.get("pool", {})
    size, used = (int(one * 2**30) for one in (pool["size"], pool["used"] + captures * pool["point"]))
    volume = {"by": [{"handed": size, "node": "worker-0", "used": used}], "handed": size, "size": size, "used": used}
    return {"reserve": min(64 << 30, size // 2), "volumes": [volume | {"volume": "local"}]}


# Inside a machine.


def reached(cluster, id):
    """The machine, if something in it can be reached (control/bin/src/reach.rs:322)."""
    machine = cluster.find("machine", id)
    if machine["phase"] != "running":
        raise wrong_phase(phase=machine["phase"])
    if not cluster.alive(id):
        # First its vmm says so, and then its worker knows of no vmm of it any more.
        if cluster.how(id)["once_ended"] == "missing":
            raise Failure("missing", "no such machine", machine=id)  # worker/bin/src/reach.rs:60
        reason = "the machine is ending: it ended itself, and its disks are being let go"
        raise Failure("conflict", reason)  # worker/vmm/src/orders.rs:214
    return machine


class Passed(Exception):
    """vx was sent a signal, and passes it on to the command."""


def pass_on(number, _frame):
    raise Passed(signal.Signals(number).name[3:].lower())


@command("machine exec", "MACHINE", "WORDS", **{"timeout": span, "no-terminal": None})
def machine_exec(cluster, said, out):
    words = said["words"]
    if not words:
        raise Failure("invalid", "give the command to run")
    script = words[2] if words[:2] == ["sh", "-c"] and len(words) > 2 else shlex.join(words)
    with cluster:
        machine = reached(cluster, said["machine"])
        id, how = machine["id"], cluster.how(machine["id"])
        guest = cluster.guests[id]
        looks = "/proc/" in script or script.split()[:1] in (["date"], ["hostname"])

        def fits(rule):
            return rule.get("looks", False) == looks and holds(rule, guest, script)

        answer = cluster.first(how.get("check", []), f"{id} check", fits)
        if looks:
            answer = dict(zip(("says", "errors", "code"), looked_at(script, machine, guest, how))) | answer
        else:
            guest["asked"] = guest["age"]
        if words[0] in how.get("lacks", []):
            answer = {"unbegun": "No such file or directory (os error 2)"}
        if answer.get("does"):
            getattr(cluster, answer["does"])(id)
        was = cluster.guests[id]["boot"], cluster.guests[id]["start"]
    if "unbegun" in answer:  # guest/init/src/exec.rs:483
        answer = {"errors": f"cannot run {' '.join(words)}: {answer['unbegun']}\n", "code": 127}
    elif "warns" in how and words[0] == "sh":
        out.item({"errors": base64.b64encode(how["warns"].encode()).decode()})
    output = answer.get("says", "").encode()
    output = b"x" * (answer.get("size", 0) - len(output)) + output
    for at in range(0, len(output), 64000):
        out.item({"output": base64.b64encode(output[at : at + 64000]).decode()})
    if answer.get("errors"):
        out.item({"errors": base64.b64encode(answer["errors"].encode()).decode()})
    if "signal" in answer:
        exited = {"signal": answer["signal"]}
    else:
        exited = {} if answer.get("code", 0) is None else {"code": answer.get("code", 0)}
    # Signals go to the command (cli/src/inside.rs:127), and one in a machine
    # that hangs does not hear them.
    numbers = [getattr(signal, name) for name in ("SIGINT", "SIGTERM", "SIGHUP") if hasattr(signal, name)]
    before = [signal.signal(number, signal.SIG_IGN if answer.get("hangs") else pass_on) for number in numbers]
    takes, limit = answer.get("takes", 0), said["timeout"]
    try:
        if answer.get("hangs"):
            time.sleep(FOREVER)
        wait(takes if limit is None else min(takes, limit))
        if limit is not None and takes > limit:
            exited = {"signal": "kill"}
    except Passed as passed:
        exited = {"signal": str(passed)}
    finally:
        for number, handler in zip(numbers, before):
            signal.signal(number, handler)
    if takes:
        # The command ends with the service, whose processes it is among.
        with cluster:
            there = id in cluster.machines and cluster.alive(id)
            if not there or was != (cluster.guests[id]["boot"], cluster.guests[id]["start"]):
                exited = {"signal": "kill"}
    out.item({"exited": exited})
    return 128 + SIGNALS[exited["signal"]] if "signal" in exited else exited.get("code", 0) & 255


# worker/vmm/src/vm/skip/mod.rs, and worker/vmm/src/orders.rs for how a machine ends
WHY = {
    "OFF": "the machine powered itself off",
    "STOPPED": "the machine is being captured or stopped",
    "BROKEN": "its clocks were moved in part",
    "NO_PROGRESS": "something in this machine wakes it all the time: a timer was less than 10 ms away at each of"
    " 9713 looks. It can only be skipped from timer to timer",
    "NO_TIMER": "every processor sleeps and no timer is set: nothing in this machine would ever wake it",
}
FIGURES = ["tsc_khz", "looks", "late", "clock_untied", "clock_tries_most", "clock_off_ns_most", "hop_held_ns_p50",
           "hop_held_ns_p99", "hop_held_ns_p100", "hop_farthest_ns", "hops_disk_owed"]


@command("machine call", "MACHINE", "SERVICE", "METHOD")
def machine_call(cluster, said, out):
    # vx hands on what it is given until its input ends.
    request = sys.stdin.buffer.read()
    with cluster:
        id = reached(cluster, said["machine"])["id"]
        guest = cluster.guests[id]
        if said["service"] != "later" or not cluster.how(id).get("patched", True):
            raise Failure("missing", "the machine has no such guest service")
    if said["method"] != "/later.Later/Skip":
        raise Failure("unavailable", "later knows /later.Later/Skip alone")
    asked = order(request)
    with cluster:
        cluster.all["log"][cluster.entry]["asked"] = asked
    bounded(asked)
    # Held for as long as the machine is on a trip, however the trip ends.
    with open(f"{cluster.path}.{id}.trip", "ab") as going:
        alone = taken(going)
        if not asked["span_ns"]:
            last = told("IDLE" if alone else "GOING", ahead_ns=guest["ahead"])
        elif not guest["copy"] and not asked["own_risk"]:
            reason = "this machine is not a copy of another: skipping cannot be undone, so it is refused"
            raise Failure("conflict", reason)
        elif not alone:
            raise Failure("conflict", "this machine is being skipped already")
        else:
            last = travel(cluster, id, asked, out)
    # Another trip may begin before the last word is said.
    if last:
        out.item(last)
    return 0


def bounded(asked):
    """worker/vmm/src/orders/later.rs, worker/vmm/src/vm/skip/mod.rs"""
    if asked["span_ns"] > 40 * 86400 * S:
        raise Failure("invalid", "a machine is skipped at most 40 days at a time")
    if asked["stride_ns"] > 400 * S:
        raise Failure("invalid", "a stride is at most 400 s: the machine's own clock does not bear a longer one")
    if asked["fault"]:
        raise Failure("conflict", "this host does not allow a trip to have a fault")
    if 0 < asked["stride_ns"] < S // 100:
        reason = "a stride is from 10 ms to 400 s: the machine's own clock does not bear a longer one"
        raise Failure("conflict", reason)


def told(end, **more):
    """One message of a trip, as vx prints it."""
    number = ENDS.index(end) + 1 if isinstance(end, str) else end
    figures = dict.fromkeys(FIGURES, 0)
    if more.get("hops"):
        figures |= {"tsc_khz": 2445424, "looks": more["hops"] + 3, "hop_held_ns_p50": 4100, "hop_held_ns_p100": 31000}
    message = {"end": number, "stayed": {}, "figures": figures, **more}
    return {"bytes": base64.b64encode(encode(SKIPPING, message, terse=True)).decode()}


def travel(cluster, id, asked, out):
    """Takes a machine on its trip, and returns the last word, if there is one."""
    began, within = time.monotonic_ns(), asked["within_ms"] or 30 * 60 * 1000
    whole_way, stride = asked["span_ns"], asked["stride_ns"]
    with cluster:
        guest = cluster.guests[id]
        guest.pop("called_off", None)
        before = guest["ahead"]
        rule = cluster.first(cluster.how(id).get("trips", []), f"{id} trip", lambda rule: holds(rule, guest))
    end, why, says = rule.get("end", "THERE"), rule.get("why"), rule.get("says", 1)
    gets = int(rule["gets"] * S) if "gets" in rule else whole_way if end == "THERE" else whole_way // 2
    does = rule.get("does", "exits" if end in ("OFF", "BROKEN") else None)
    late = f"it took longer than {within // 1000} s"
    gone = 0

    def word(end, why="", **more):
        hops = -(-gone // stride) if stride else gone // S + 1
        far = {"ahead_ns": before + gone, "gone_ns": gone, "real_ns": time.monotonic_ns() - began, "hops": hops}
        return told(end, why=why, **far | more)

    for part in range(1, says + 2):
        wait(rule.get("every", 0) if part > 1 else 0)
        with cluster:
            off = cluster.guests.get(id, {"called_off": True}).get("called_off")
            # Its own clock may have come there between two messages as well.
            ended = None if off or cluster.alive(id) else "exits"
            if not off and not ended:
                went, ended = cluster.live(id, gets * part // (says + 1) - gone, trip=True, strides=stride)
                gone += went
            if part > says and not off and not ended:
                cluster.guests[id]["date"] += int(rule.get("date", 0) * S)
                cluster.guests[id]["age"] += int(rule.get("uptime", 0) * S)
                if does and rule.get("does_after"):
                    cluster.soon(rule["does_after"], does, id)
                elif does:
                    getattr(cluster, does)(id)
        if off:
            return word("STOPPED", WHY["STOPPED"])
        if ended == "exits":
            return word("OFF", WHY["OFF"])
        if ended == "reboots":
            return word("STOPPED", "the machine restarted itself")
        if time.monotonic_ns() - began > within * 1_000_000:
            return word("OUT_OF_TIME", late)
        if part <= says:
            out.item(word("GOING"))
    if end == "none":
        return None
    if end == "silent":
        time.sleep(FOREVER)
    if end == "killed":
        os._exit(137)
    if end == "broken":
        reason = "the machine's worker, or init in the machine, does not answer"  # control/bin/src/reach.rs:126
        raise Failure("unavailable", reason, machine=id)
    if why is None:
        why = late if end == "OUT_OF_TIME" else WHY.get(end, "")
    return word(end, why, **rule.get("last", {}))


# vx.


class Out:
    """What vx prints, as far as the scenario's rule for the command lets it."""

    def __init__(self):
        self.rule, self.printed = {}, 0

    def write(self, text):
        if not self.printed:
            wait(self.rule.get("linger", 0))
        words = text.encode()
        sys.stdout.buffer.write(words[: max(0, self.rule.get("cut", sys.maxsize) - self.printed)])
        sys.stdout.buffer.flush()
        self.printed += len(words)

    def less(self, value):
        if isinstance(value, dict):
            return {key: self.less(one) for key, one in value.items() if key != self.rule.get("without")}
        return [self.less(one) for one in value] if isinstance(value, list) else value

    # cli/src/out.rs: an answer is laid out, and one of many is a line.

    def answer(self, value):
        self.write(json.dumps(self.less(value), indent=2, sort_keys=True, ensure_ascii=False) + "\n")

    def item(self, value):
        self.write(compact(self.less(value)) + "\n")

    def status(self, text):
        say(f"│ {text}")


def compact(value):
    return json.dumps(value, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def say(line):
    sys.stderr.buffer.write((line + "\n").encode())
    sys.stderr.buffer.flush()


def run(cluster, words, out):
    group, name = (words + ["", ""])[:2]
    if f"{group} {name}" not in COMMANDS:
        groups = {known.split()[0] for known in COMMANDS}
        path, word = (f"vx {group}", name) if group in groups else ("vx", group)
        raise Failure("invalid", f"'{word}' is not one of the commands of {path}", nearest=[])
    does, places, options = COMMANDS[f"{group} {name}"]
    said = parse(words[2:], places, options)
    wait(cluster.scenario.get("lives", 0))
    if "commands" in cluster.scenario:
        with cluster:
            out.rule = cluster.rule()
    wait(out.rule.get("delay", 0))
    try:
        if "refuse" in out.rule:
            with cluster:
                raise Failure(**out.rule["refuse"])
        answer = does(cluster, said, out)
    except Failure as failure:
        if name == "exec":
            failure.code = EXEC_FAILED  # cli/src/inside.rs:174
        raise
    if isinstance(answer, int):
        return answer
    out.answer(answer)
    return 0


KEYS = {
    "scenario": "originals still lives node pool hostServices commands machines",
    "pool": "size used point",
    "commands": "words times delay refuse linger cut without exit",
    "machines": "patched lacks warns process listens connections start start_off capture start_takes stop_takes"
    " capture_takes again_takes service loop once_ended tells check trips",
    "service": "at does strode",
    "check": "ask from dated strode counted noticed unasked times says errors size code signal takes hangs does unbegun looks",
    "trips": "from strode times gets says every end why last does does_after date uptime",
}
WORDS = {
    "start": ("runs", "waits", "hangs", "ends", "called off", "restarts"),
    "capture": ("kept", "waits", "fails", "ends"),
    "once_ended": ("stopped", "ending", "missing"),
    "does": ("exits", "restarts", "reboots", None),
}


def checked(what, said):
    """Has a test that says what nothing here reads fail, and not pass by mistake."""
    if unknown := set(said) - set(KEYS[what].split()):
        raise SystemExit(f"the fake vx: {what} of the scenario knows no {', '.join(sorted(unknown))}")
    for key, known in WORDS.items():
        if key in said and said[key] not in known:
            raise SystemExit(f"the fake vx: {key} in {what} is not {said[key]!r}")


def scenario():
    path = os.environ.get("LATER_FAKE_SCENARIO")
    if not path:
        return {}
    with open(path, encoding="utf-8") as file:
        read = json.load(file)
    checked("scenario", read)
    checked("pool", read.get("pool", {}))
    for rule in read.get("commands", []):
        checked("commands", rule)
    for keys in read.get("machines", {}).values():
        checked("machines", keys)
        for what in ("service", "check", "trips"):
            for rule in keys.get(what, []):
                checked(what, rule)
    return read


def main(words):
    end = words.index("--") if "--" in words else len(words)
    if "--json" not in words[:end]:
        say("the fake vx speaks --json alone, and it counts only before --")
        return 2
    words = [word for word in words[:end] if word != "--json"] + words[end:]
    cluster, out = Cluster(os.environ["LATER_FAKE_CLUSTER"], scenario(), words), Out()
    try:
        code = run(cluster, words, out)
    except Failure as failure:
        wait(0 if out.printed else out.rule.get("linger", 0))
        say(compact(failure.said))
        code = failure.code
    except KeyboardInterrupt:
        code = INTERRUPTED
    return out.rule.get("exit", code)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
