#!/usr/bin/env python3
"""Asks a service for the time, 100 times a second for so many seconds, and
prints how it served as a line of JSON.

    ask.py HOST:PORT SECONDS

Each request is due by a schedule that waits for nobody, and is late by the
time from when it was due to the end of its answer: so a service that stands
still is late for all that it was asked meanwhile. "late_ms" has these for each
20 s. "clock_ms" has, for each 10 s, how far the service's clock is ahead of
this host's, as {"now": ms} in its answers says. Either has null for a time in
which nothing was answered. "began_s" is when the first request was due, by this
host's uptime.
"""

import asyncio
import collections
import json
import statistics
import sys
import time

A_SECOND, WITHIN = 100, 5
LATE_OVER, CLOCK_OVER = 20, 10


async def ask(host, port):
    """The service's time, in ms."""
    reader, writer = await asyncio.open_connection(host, port)
    try:
        writer.write(b"GET / HTTP/1.0\r\n\r\n")
        said = await reader.read()
    finally:
        writer.close()
    head, _, body = said.partition(b"\r\n\r\n")
    if b" 200 " not in head.partition(b"\r\n")[0]:
        raise ValueError(f"it answers {said[:80]!r}")
    return json.loads(body)["now"]


async def keep_asking(host, port, seconds):
    """When it began. For each answer: which request it is to, how late it is, and
    how far the service's clock is ahead, in ms. And how often it failed, by the
    reason."""
    answers, failures = [], collections.Counter()
    start = time.monotonic() + 0.1

    async def one(number):
        due = start + number / A_SECOND
        await asyncio.sleep(due - time.monotonic())
        sent = time.time()
        try:
            now = await asyncio.wait_for(ask(host, port), WITHIN)
        except (OSError, ValueError, asyncio.TimeoutError) as why:
            failures[f"{type(why).__name__}: {why}"] += 1
        else:
            answers.append((number, (time.monotonic() - due) * 1e3, now - (sent + time.time()) / 2 * 1e3))

    await asyncio.gather(*(one(number) for number in range(seconds * A_SECOND)))
    return start, answers, failures


def spread(late):
    """The nearest-rank median, 99th percentile and most of these."""
    late = sorted(late)
    return {name: round(late[-(-len(late) * share // 100) - 1], 3) for name, share in (("p50", 50), ("p99", 99), ("p100", 100))}


def each(over, seconds, answers, which, summed):
    """One of the figures of the answers, summed up for each `over` seconds."""
    parts = [[one[which] for one in answers if one[0] // (over * A_SECOND) == part] for part in range(seconds // over)]
    return [summed(part) if part else None for part in parts]


def main(address, seconds):
    host, _, port = address.partition(":")
    seconds = int(seconds)
    start, answers, failures = asyncio.run(keep_asking(host, int(port), seconds))
    seen = {
        "began_s": round(start, 3),
        "asked": seconds * A_SECOND,
        "answers": len(answers),
        "failures": failures,
        "late_ms": each(LATE_OVER, seconds, answers, 1, spread),
        "clock_ms": each(CLOCK_OVER, seconds, answers, 2, lambda ahead: round(statistics.median(ahead), 3)),
    }
    print(json.dumps(seen))


if __name__ == "__main__":
    main(*sys.argv[1:])
