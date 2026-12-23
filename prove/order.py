#!/usr/bin/env python3
"""Orders a machine's vmm to skip, through `vx machine call`, and prints each
answer as a line of JSON.

    order.py MACHINE [--span S] [--stride S] [--within S] [--fault N] [--own-risk]

The times are in seconds. Without --span it only asks how far ahead the machine
is. A planted fault, which `later` has no word for, is ordered here. When the
order is refused, or the answers end in the middle, the last line says so as
{"failed": WHY} and the exit code is 1.

It speaks later.proto by itself and not by `later`'s code, so that a mistake
in the one does not hide in the other.
"""

import argparse
import base64
import contextlib
import json
import subprocess
import sys
import threading

END = ["", "IDLE", "GOING", "THERE", "OUT_OF_TIME", "NO_PROGRESS", "NO_TIMER", "STOPPED", "OFF", "BROKEN"]
ASKED = {"span_ns": 1, "stride_ns": 2, "within_ms": 3, "fault": 4, "own_risk": 5}
TOLD = {1: "end", 2: "why", 3: "ahead_ns", 4: "gone_ns", 5: "real_ns", 6: "hops", 7: "stayed", 8: "figures"}
NUMBER, BYTES = 0, 2


def varint(number):
    out = bytearray()
    while number > 127:
        out.append(number & 127 | 128)
        number >>= 7
    out.append(number)
    return bytes(out)


def encode(asked):
    """A SkipRequest. What is 0 is left out, as protobuf does."""
    return b"".join(varint(ASKED[name] << 3 | NUMBER) + varint(int(value)) for name, value in asked.items() if value)


def fields(data):
    """The fields of a message, each as (its number, its value)."""
    at = 0

    def number():
        nonlocal at
        value = shift = 0
        while True:
            byte = data[at]
            at += 1
            value |= (byte & 127) << shift
            shift += 7
            if byte < 128:
                return value

    while at < len(data):
        key = number()
        if key & 7 == NUMBER:
            yield key >> 3, number()
        elif key & 7 == BYTES:
            size = number()
            if at + size > len(data):
                raise ValueError("the message ends in the middle of a field")
            yield key >> 3, data[at : at + size]
            at += size
        else:
            raise ValueError(f"a field of wire type {key & 7}, which later.proto has none of")


def decode(data):
    """A Skipping. What was left out is 0, or empty."""
    told = {"end": 0, "why": "", "ahead_ns": 0, "gone_ns": 0, "real_ns": 0, "hops": 0, "stayed": {}, "figures": {}}
    for number, value in fields(data):
        name = TOLD.get(number)
        if name == "why":
            told[name] = value.decode()
        elif name in ("stayed", "figures"):
            entry = dict(fields(value))
            told[name][entry.get(1, b"").decode()] = entry.get(2, 0)
        elif name:
            told[name] = value
    return told


def order(machine, asked, limit):
    """Yields each answer, and {"failed": WHY} when that is how it ends."""
    words = ["vx", "machine", "call", machine, "later", "/later.Later/Skip", "--json"]
    pipe = subprocess.PIPE
    with subprocess.Popen(words, stdin=pipe, stdout=pipe, stderr=pipe) as call:
        # The vmm keeps its own time. This is for a call that nothing answers.
        late = threading.Event()
        alarm = threading.Timer(limit, lambda: (late.set(), call.kill()))
        alarm.start()
        try:
            # A vx that was refused at once is gone before it has read the order.
            with contextlib.suppress(BrokenPipeError):
                call.stdin.write(encode(asked))
                call.stdin.close()
            end = ""
            for line in call.stdout:
                told = decode(base64.b64decode(json.loads(line)["bytes"]))
                told["end"] = end = END[told["end"]]
                yield told
            said = call.stderr.read().decode(errors="replace").strip()
            ended = call.wait()
            if late.is_set():
                yield {"failed": f"no last word within {limit:g} s"}
            elif ended != 0:
                yield {"failed": said or f"vx ended with {ended}"}
            # Who only asks is told of a trip that another has ordered.
            elif not end or end == "GOING" and asked["span_ns"]:
                yield {"failed": "the answers ended before the trip did"}
        finally:
            alarm.cancel()
            call.kill()


def main():
    words = argparse.ArgumentParser(description="Orders a machine's vmm to skip.")
    words.add_argument("machine")
    words.add_argument("--span", type=float, default=0, help="how far the machine's clocks go on, in seconds")
    words.add_argument("--stride", type=float, default=0, help="so far at a time, past its timers; at most 400")
    words.add_argument("--within", type=float, default=60, help="how long it may take, in seconds")
    words.add_argument("--fault", type=int, default=0, help="the planted fault the trip is to have")
    words.add_argument("--own-risk", action="store_true", help="also a machine that is no copy")
    given = words.parse_args()
    asked = {
        "span_ns": round(given.span * 1e9),
        "stride_ns": round(given.stride * 1e9),
        "within_ms": round(given.within * 1e3),
        "fault": given.fault,
        "own_risk": given.own_risk,
    }
    told = {}
    for told in order(given.machine, asked, given.within + 30):
        print(json.dumps(told), flush=True)
    sys.exit("failed" in told)


if __name__ == "__main__":
    main()
