#!/usr/bin/env python3
"""Judges what the groups of prove/ saw of machines that were skipped.

    judge.py judge GROUP CPUS REPORT           the row of a group that ran
    judge.py skip GROUPS ROUND WHY             rows for groups that are not to run here
    judge.py collect GROUPS ROUNDS RESULT DIR  a row for each group and round asked for
    judge.py summary ROWS                      what ./try showed, for a person

A report has a line for each run: {"run": its name, "saw": what was seen, as the
program in the machine printed it, "told": the last word of the trip}. Either can be
{"failed": WHY} in its place. The bars are in bars.json, beside this file. A run
without a planted fault must keep within all of them. A run with one must be
caught, and by that fault's own sign. A run that lacks anything it is judged by
proves nothing, and then its group fails: what is missing is never taken for a
nought.

A row is a line of results/. Its "pass" is true, false, or null for a group
that was not to run on this processor and does not count. Its "why" also names
the bars that were only measured there. Its "virtax" is the release that it
counts for, by VIRTAX_VERSION; the oldest rows, all of 0.1.17, lack it. The exit
code is 1 when a row is false, and when a group was skipped in every round: then
nothing was proved of it.
"""

import datetime
import hashlib
import json
import os
import pathlib
import re
import statistics
import sys

HERE = pathlib.Path(__file__).resolve().parent

# What a trip always says of itself.
FIGURES = set(
    "tsc_khz looks late clock_untied clock_tries_most clock_off_ns_most"
    " hop_held_ns_p50 hop_held_ns_p99 hop_held_ns_p100 hop_farthest_ns hops_disk_owed".split()
)

# The runs of each group, by the number of the machine's processors.
ON_ONE = (
    "unskipped right right-disk right-kvm-clock fault-overshoot fault-kvm-clock fault-timers fault-disk".split()
)
ON_TWO = ON_ONE + "right-tscs-apart right-tscs-apart-kvm-clock fault-last-tsc fault-last-timers".split()
# Those of the group odd after which `later rm` takes away what `later` made, those
# that look at a trip before and after its end, those by the fork's own clocks, and
# those that look at the machines that were forked.
LEAVE_NOTHING = (
    "stock no-card card-main two-cards disk fails-on-day-0 no-sh ends begins-again restarts wakes-by-strides"
    " wakes-exactly client server called-off date-back removed two-cpus".split()
)
CUT_OFF, BY_CLOCKS = ["called-off", "killed"], ["date-back", "ahead", "further"]
ORIGINALS = ["originals", "fault-originals"]
DAYS = (
    "right-ahead right-paused right-captured right-copied right-woken"
    " fault-paused fault-captured fault-copied fault-woken host-unskipped host-original host-stock".split()
)
# One machine, `captured`, is spoilt by one of these after another.
SPOILT = "fault-lost-row fault-postgres-error fault-crash fault-kernel-error fault-kernel-log fault-index".split()
# Postgres started anew on a disk that was captured under another.
COLD = ["cold-right", "cold-captured", "fault-mount"]
FILES = ["files-right", "files-captured", "fault-journal", "fault-files"]
DISKS = ["right", "fault-disk", "captured", *SPOILT, *COLD, *FILES]
# The machines of the group find that begin to fail.
FOUND = ["by-uptime", "by-date", "by-its-end", "node-10.8.0", "vault-token"]
# By the date they fail, and not by their uptime.
BY_DATE = ["by-date", "control-no-issuer"]
# Those of the group real, of which all but two are well, and the two that are built here as they are.
REAL = (
    "haproxy haproxy-one-visitor haproxy-no-limit haproxy-mended freeunit freeunit-mended haproxy-rebuilt"
    " freeunit-rebuilt".split()
)
# The services as they come. The last of each is known to fail after 24.8 days.
STOCK = {
    "stock-data": "redis valkey postgres mariadb mongo rabbitmq nats memcached mysql fault-old-node".split(),
    "stock-web": "nginx httpd haproxy caddy traefik registry node fault-old-node".split(),
    "stock-apps": "consul prometheus gitea vault fault-old-node".split(),
}
RUNS = {
    "clocks": {1: ON_ONE, 2: ON_TWO},
    # As many processors as a runner of GitHub's has.
    "clocks-four": {4: ON_TWO},
    "speed": {1: ["postgres", "node"]},
    "odd": {
        1: [*LEAVE_NOTHING[:-1], "ahead", "further", "killed", "theirs", "held", *ORIGINALS],
        2: ["two-cpus", "broken"],
    },
    "serving": {1: "captured copies-1 copies-2 copies-4 fault-stalled fault-dropped fault-date".split()},
    "days": {1: DAYS},
    "disks": {1: DISKS},
    "find": {1: [*FOUND, "node-10.9.0", "heals", "nervous", "typed", "left", "originals"]},
    "real": {1: [*REAL, "originals"]},
    "itself": {1: ["control", "control-no-issuer", "originals"]},
    **{group: {1: [*services, "originals"]} for group, services in STOCK.items()},
    "try": {1: ["node-10.8.0", "node-10.9.0", "originals"]},
    # Those of clocks that ./try has the time for, by the bars of clocks.
    "clocks-short": {1: "right fault-overshoot fault-kvm-clock fault-timers fault-disk".split()},
}

# What ./try showed when nothing is wrong with it.
SHOWN = {
    "node-10.8.0": "Node 10.8.0 is well an hour ahead, and not 24d21h12m ahead: its timer stopped after"
    " {timer_stopped_s:.0f} s, which is 2^31 ms. That is a real fault of this version.",
    "node-10.9.0": "Node 10.9.0, where it was mended, is well at both.",
    "originals": "The two machines they were forked from ran on in the same processes and by virtax's own virtax-vmm."
    " Asked {answers:.0f} times meanwhile, they answered each time.",
    "right": "A machine's idle time was skipped {hops:,.0f} times, from timer to timer, {times:.0f} times as fast as real"
    " time: {missed} of its timers were lost, {early} were early and {late_share:.1%} came 1 ms late or more.",
    "fault-overshoot": "Four faults were planted in the skipping, and the programs inside found each:\n"
    "  a hop goes 20 ms too far: {late_share:.0%} of the timers were late",
    "fault-kvm-clock": "  KVM's clock is left behind: the kernel's log clock lost {log_apart_share:.0%} of the time",
    "fault-timers": "  timers are not set again: {late_share:.0%} of them were late or lost",
    "fault-disk": "  the disk is not waited for: time was skipped during {disk_skipped_share:.0%} of the reads from it",
}
# A copy that is skipped wants a core, and its trip another. On a host of fewer
# than these the run is not made, and the row says so.
CORES = {"copies-2": 4, "copies-4": 4}
# The exit code by which `later` says that it does not do this.
REFUSED = 2


class ProvesNothing(Exception):
    """The run lacks what it is judged by."""


def trip(told, *ends):
    """The figures of a trip that went somewhere and ended in one of `ends`."""
    if not told:
        raise ProvesNothing("the order to skip was not answered")
    if "failed" in told:
        raise ProvesNothing(f"the trip failed: {told['failed']}")
    if told["end"] not in ends:
        raise ProvesNothing(f"the trip ended as {told['end']}: {told['why'] or 'it does not say why'}")
    if not told["hops"]:
        raise ProvesNothing("nothing was skipped")
    if lacking := FIGURES - told["figures"].keys():
        raise ProvesNothing(f"the trip does not say {', '.join(sorted(lacking))}")
    return told["figures"]


def of_reads(saw):
    if saw["disk_reads"] < 100:
        raise ProvesNothing(f"the disk was read only {saw['disk_reads']} times")
    return {
        # By the host's clock, so that a disk that is slow for a moment is none of it.
        "disk_skipped_share": saw["skipped_in"] / saw["disk_reads"],
        "disk_skipped_most_ns": saw["skipped_most"],
        "disk_reads": saw["disk_reads"],
        "disk_p99_ns": saw["p99"],
        "disk_most_ns": saw["p100"],
    }


def of_ticks(saw, cpus):
    """What `ticks` saw, as the numbers that the bars are about."""
    if saw["cpus"] != cpus:
        raise ProvesNothing(f"the machine's processors number {saw['cpus']}, not {cpus}")
    if cpus > 1 and not saw["reads_crossing"]:
        raise ProvesNothing("the clocks were never read on one processor after another")
    if saw["log_apart_ns"] is None:
        raise ProvesNothing("the kernel's log clock could not be read")
    if not saw["beats"]:
        raise ProvesNothing("no sleeper woke")
    return {
        "went_back": sum(times for times, _, _ in saw["back"].values()),
        "tsc_back_crossing": saw["back"]["tsc"][1],
        "missed": saw["missed"],
        "early": saw["early"] + saw["beats_early"],
        # A timer that never went off is as late as can be.
        "late_share": (saw["late_1ms_or_more"] + saw["missed"]) / saw["timers"],
        "sleepers_late_share": saw["beats_late_1ms_or_more"] / saw["beats"],
        "late_10ms": saw["any_late_10ms_or_more"],
        "late_median_ns": saw["late_ns"]["p50"],
        "late_most_ns": max(saw["late_ns"]["p100"], saw["beat_late_most_ns"]),
        # As a share of the time that went by: a machine's clocks run up to
        # half a millionth apart by themselves, for how it rounds its TSC's rate.
        "log_apart_share": abs(saw["log_apart_ns"]) / saw["monotonic_ns"],
        "date_set_ns": abs(saw["realtime_set_by_ns"]),
    }


def clocks(run, cpus, maker, bars):
    """What a run of the group clocks measured, and what is wrong with it."""
    name, saw, told = run["run"], run["saw"], run["told"]
    if not saw:
        raise ProvesNothing("the program in the machine gave no result")
    if "failed" in saw:
        raise ProvesNothing(saw["failed"])
    if name == "unskipped":
        # How late this host makes timers by itself, which is not for us to pass.
        return of_ticks(saw, cpus), []

    fault = name.startswith("fault-")
    # A fault may well keep a trip from its end.
    figures = trip(told, "THERE", "OUT_OF_TIME", "NO_PROGRESS") if fault else trip(told, "THERE")
    if name.endswith("-disk"):
        program, measured = "reads", of_reads(saw) | {"hops_disk_owed": figures["hops_disk_owed"]}
    else:
        program, measured = "ticks", of_ticks(saw, cpus)
        if not figures["tsc_khz"]:
            raise ProvesNothing("the trip does not say how fast the TSC runs")
        by_tsc = saw["tsc"] * 1e6 / figures["tsc_khz"]
        measured["tsc_apart_share"] = abs(by_tsc - saw["monotonic_ns"]) / saw["monotonic_ns"]
    measured |= {"hops": told["hops"], "times": told["gone_ns"] / told["real_ns"]}

    if fault:
        return measured, uncaught(measured, bars["caught when at least"][name])

    owed = told["stayed"].get("disk", 0)
    if name == "right-disk" and owed < bars["disk seen owing at least"]:
        raise ProvesNothing(f"the disk was seen owing an answer only {owed} times")
    if name.startswith("right-tscs-apart") and figures["clock_untied"] != told["hops"]:
        raise ProvesNothing(f"KVM's clock was free of the TSC in {figures['clock_untied']} of {told['hops']} hops")
    unjudged = only_measured(bars, maker, cpus)
    most = {what: bar for what, bar in bars["at most"][program].items() if what not in unjudged}
    return measured, over(measured, most)


def only_measured(bars, maker, cpus):
    """The bars of a group that do not count on such a machine."""
    return bars.get("only measured", {}).get(f"{maker}, {cpus} processors", [])


def over(measured, most):
    return [f"{what} is {measured[what]:.4g}, at most {bar} is right" for what, bar in most.items() if measured[what] > bar]


def under(measured, least):
    return [f"{what} is {measured[what]:.4g}, under {bar}" for what, bar in least.items() if measured[what] < bar]


def uncaught(measured, signs):
    """What a planted fault lacks of its own signs."""
    lacking = {sign: least for sign, least in signs.items() if measured[sign] < least}
    return [f"NOT CAUGHT: {sign} is {measured[sign]:.4g}, caught at {least}" for sign, least in lacking.items()]


def speed(run, _cpus, _maker, bars):
    """How fast an idle service was skipped, by the machine's own uptime and
    this host's, and whether the vmm says the same of how far it went."""
    if not run["saw"]:
        raise ProvesNothing("the machine's uptime could not be read")
    trip(run["told"], "THERE")
    before, after = run["saw"]["uptime_s"]
    host_before, host_after = run["saw"]["host_uptime_s"]
    went, told = after - before, run["told"]["gone_ns"] / 1e9
    measured = {
        "times": went / (host_after - host_before),
        "went_s": went,
        "apart_share": abs(went - told) / told,
        "hops": run["told"]["hops"],
    }
    return measured, under(measured, bars["at least"]) + over(measured, bars["at most"])


def tried(run, _cpus, _maker, bars):
    """What `later` said of the forks of a service of ./try. The one on Node
    10.8.0 must fail, and by its own fault: its timer stops after 2^31 ms."""
    name, saw = run["run"], run["saw"]
    if not saw:
        raise ProvesNothing("there is no report of it")
    if name == "originals":
        return originals(saw, bars)
    forks = {fork["to"]: fork for fork in saw["forks"]}
    measured, wrong = {"exit": saw["exit"]}, []
    for to, right in bars["verdicts"][name].items():
        if to not in forks:
            raise ProvesNothing(f"later said nothing of the fork at +{to}")
        fork = forks[to]
        if fork["verdict"] not in ("passed", "failed"):
            raise ProvesNothing(f"the fork at +{to} is {fork['verdict']}: {fork['why']}")
        if fork["verdict"] != right:
            wrong.append(f"the fork at +{to} {fork['verdict']}, and it should have {right}: {fork['why'] or 'all was well'}")
            continue
        if fork["uptime_s"] < bars["uptime at least"][to]:
            raise ProvesNothing(f"the fork at +{to} was up for no more than {fork['uptime_s']} s")
        if right == "failed":
            stopped = re.search(r"its timer went off last at ([0-9]+) s", fork["why"])
            if not stopped:
                raise ProvesNothing(f"the fork at +{to} failed, and not by its timer: {fork['why']}")
            measured["timer_stopped_s"] = int(stopped[1])
            measured["timer_stopped_off_by_s"] = abs(int(stopped[1]) - bars["timer stops after"])
    if saw["exit"] != bars["later ends with"][name]:
        wrong.append(f"later ended with {saw['exit']}, and {bars['later ends with'][name]} is right")
    return measured, wrong + over(measured, {what: bar for what, bar in bars["at most"].items() if what in measured})


def originals(saw, bars):
    """The machines that the forks were made from. Nothing may have happened to them."""
    wrong = []
    for name in bars["verdicts"]:
        before, after = saw["before"][name], saw["after"][name]
        if not before["started"] or before["program"] != saw["own"]:
            raise ProvesNothing(f"{name} was not seen to run by virtax's own vmm at first: {before}")
        if after != before:
            wrong.append(f"{name} did not run on as it was: at first {before}, at last {after}")
    measured = {"answers": saw["answers"], "unanswered": saw["unanswered"]}
    return measured, wrong + under(measured, bars["at least"]) + over(measured, {"unanswered": bars["at most"]["unanswered"]})


def find(run, _cpus, _maker, bars):
    """Whether `later find` named the seconds in which a fault came that was
    hidden from it, or that there is none; what it left; and what the words do
    that it gives to go on."""
    name, saw = run["run"], run["saw"]
    if not saw:
        raise ProvesNothing("nothing was seen of it")
    if name == "originals":
        measured = lived_on(saw["before"], saw["after"])
        return measured, over(measured, bars["at most"]["the originals"])
    if name == "typed":
        if saw["at_first"] is None:
            return {}, ["later find printed no words that make a machine from the last good point"]
        if saw["at_first"]:
            return {}, [f"the check ended with {saw['at_first']} at first on the machine from the last good point"]
        if saw["failed_after_s"] is None:
            return {}, ["the machine from the last good point never came to fail"]
        return {"failed_after_s": saw["failed_after_s"]}, []
    if name == "left":
        taken = saw["taken"]
        # What virtax keeps for a machine once it has been captured is not later's.
        return {
            "took_gib": taken["most"] - taken["before"], "captures_keep_gib": taken["after"] - taken["before"]
        }, only_points(saw)
    told, must = saw["told"], bars["ends with"][name]
    if not told:
        raise ProvesNothing(f"later ended with {saw['code']}, and said nothing in JSON")
    measured, wrong = {"took_s": saw["took_s"]}, []
    if saw["code"] != must:
        return measured, [f"later ended with {saw['code']}, and {must} is right: {told['why']}"]
    if name == "nervous" and "only after timers that fired late" not in told["why"]:
        wrong.append(f"it does not say that late timers are to blame: {told['why']}")
    if name not in bars["says that late timers have no part in it"]:
        return measured, wrong
    # It goes all the way exactly, where that is not too far.
    says, must = told["late_timers_ruled_out"], bars["says that late timers have no part in it"][name]
    if says is not must:
        wrong.append(f"of whether late timers have a part in it, late_timers_ruled_out says {says}, and {must} is right")
    if not saw["truth"]:
        raise ProvesNothing("when it begins to fail is not known here")
    passed, failed = told["passed_at"], told["failed_at"]
    first, last = saw["truth"]
    if name in BY_DATE:
        # Whole seconds are told of the date, and so the last look that was well
        # may have been a second later than it says.
        ends = [datetime.datetime.fromisoformat(end["date_inside"].replace("Z", "+00:00")).timestamp() for end in (passed, failed)]
        outside = max(ends[0] + 1 - last, first - ends[1], 0)
    else:
        outside = max(passed["uptime_s"] - last, first - failed["uptime_s"], 0)
    measured |= {
        "known_to_s": last - first,
        "outside_s": outside,
        "wide_s": failed["uptime_s"] - passed["uptime_s"],
        "failed_of_3": told["failed_of_3"],
        "lead_s": passed["uptime_s"] - told["point"]["uptime_s"],
    }
    if measured["wide_s"] < 0:
        wrong.append("it failed before it passed")
    return measured, wrong + under(measured, bars["at least"]) + over(measured, bars["at most"]["the stretch"])


def real(run, cpus, maker, bars):
    """Whether `later find` named the seconds in which a program of today begins to
    fail, and says that all is well of one that is mended, or used in another way."""
    measured, wrong = find(run, cpus, maker, bars)
    name, told = run["run"], run["saw"].get("told")
    if wrong or not told:
        return measured, wrong
    # HAProxy's fault is hidden by each question.
    if run["saw"]["code"] == 0 and "was not looked for" in told["why"]:
        raise ProvesNothing(f"its copies were asked on the way too: {told['why']}")
    if not told["why"].startswith(way := bars["fails with"].get(name, "")):
        wrong.append(f"it fails in another way: {told['why']}, and not: {way}")
    must = bars["says that it shows only when nobody asks"].get(name)
    if must is not None and (says := told["only_when_nobody_asks"]) is not must:
        wrong.append(f"of whether it shows only when nobody asks, only_when_nobody_asks says {says}, and {must} is right")
    return measured, wrong


def itself(run, cpus, maker, bars):
    """Whether virtax's own control node is well all the way, and `later find` named
    the second in which a certificate ends that nobody makes anew."""
    measured, wrong = find(run, cpus, maker, bars)
    told, way = run["saw"].get("told"), bars["fails with"].get(run["run"])
    if way and not wrong and not told["why"].startswith(way):
        wrong.append(f"it fails in another way: {told['why']}, and not: {way}")
    return measured, wrong


def only_points(saw):
    """What is wrong with what there is in the cluster after all finds, and after
    `later rm`: a last good point of each machine that fails, and then nothing."""
    before, found, after = saw["before"], saw["found"], saw["after"]
    wrong = []
    # The disk that a point keeps goes with it.
    new = found.keys() - before.keys() - set(saw["frozen"])
    if len(new) != len(FOUND) or not all(one.startswith("pnt_") for one in new):
        wrong.append(f"not one point for each of {len(FOUND)} faults is left, but {named(found, new) or 'nothing'}")
    if any(saw["removed"]):
        wrong.append(f"later rm ended with {saw['removed']}")
    if stay := after.keys() - before.keys():
        wrong.append(f"later rm leaves {named(after, stay)}")
    if gone := before.keys() - found.keys() | before.keys() - after.keys():
        wrong.append(f"the user's are gone: {named(before, gone)}")
    return wrong


def whole(group):
    """The group that this one is a part of, or the same with other machines."""
    return "stock" if group in STOCK else group.removesuffix("-short").removesuffix("-four")


def signs(group, bars):
    return bars.get(group, {}).get("caught when at least", {})


def bars_of(group, bars):
    """Such a group is judged by the bars of the whole one, but for those that
    it has of its own, as clocks-four:
    - The last of four processors has a quarter of the timers, and the last of
      two has half of them.
    - One of four is more often still awake when the vmm looks, which then looks
      again only after the disk has answered: that a disk is not waited for
      shows in fewer of its answers. Where it is waited for, it shows in none.
    - A machine with as many processors as its host leaves none to what skips it,
      which on some of Intel makes a timer in a hundred 1 ms late or more."""
    of, own = bars[whole(group)], bars.get(group, {}) if group != whole(group) else {}
    return of | {kind: of.get(kind, {}) | bar for kind, bar in own.items()}


def own_date_ns(look):
    """A machine's date less its uptime, which changes only when the date is
    set: by themselves both go on together."""
    if look["inside"]["read_within_ns"] > 1e6:
        raise ProvesNothing("the machine's date and uptime were never read close together")
    return look["inside"]["date_ns"] - look["inside"]["uptime_ns"]


def off_host_ns(look):
    """How far a machine's date is from this host's, which was looked at before
    and after it."""
    date, (before, after) = look["inside"]["date_ns"], look["host_ns"]
    return min(date - before, 0) + max(date - after, 0)


# How the order to skip must be refused, in the vmm's words or the installed one's.
NOT_SKIPPED = {"host-original": "is not a copy of another", "host-stock": "no such guest service"}


def days(run, _cpus, _maker, bars):
    """Whether the date in a machine is its own after it was skipped, however it
    comes back, and else the host's."""
    name, saw, told = run["run"], run["saw"], run["told"]
    if not saw:
        raise ProvesNothing("the machine's clocks could not be read")
    set_by, off = own_date_ns(saw["after"]) - own_date_ns(saw["before"]), off_host_ns(saw["after"])
    measured = {"date_set_ms": abs(set_by) / 1e6, "off_host_ms": abs(off) / 1e6, "days_ahead": off / 86400e9}

    if name.startswith("fault-"):
        trip(told, "THERE")
        measured["fell_back_s"] = -set_by / 1e9
        caught = uncaught(measured, bars["caught when at least"][name])
        return measured, caught or over(measured, bars["at most"]["the host's date"])
    if name.startswith("right-"):
        trip(told, "THERE")
        # Its date and its uptime go by one clock, which could be moved as a whole
        # and neither would show it. It may lose what it stood still for.
        measured["lost_s"] = (told["ahead_ns"] - off) / 1e9
        return measured, under(measured, bars["at least"]) + over(measured, bars["at most"]["its own date"])

    # Else it would have had the host's date also if nobody had set it.
    if measured["date_set_ms"] < bars["set by at least, in ms"][name]:
        raise ProvesNothing(f"its date was set by {measured['date_set_ms']:.4g} ms only")
    wrong = over(measured, bars["at most"]["the host's date"])
    if name in NOT_SKIPPED and NOT_SKIPPED[name] not in (told or {}).get("failed", ""):
        wrong.append(f"the order to skip it was not refused: {told}")
    return measured, wrong


def of_postgres(name, saw):
    """What `checks` and the logs said of a Postgres, as numbers."""
    if not saw["told"]:
        raise ProvesNothing("Postgres said of no row that it is committed")
    if saw["amcheck_ended"] not in (0, 2):
        raise ProvesNothing(f"pg_amcheck did not look: it ended with {saw['amcheck_ended']}")
    if name in COLD:
        if not saw["recoveries"]:
            raise ProvesNothing("Postgres did not have to recover: its disk was not captured under it")
    elif saw["writer_ended"] != 0:
        raise ProvesNothing(f"what wrote to it ended with {saw['writer_ended']}")
    return {
        "told_rows": saw["told"],
        "lost_rows": saw["lost"],
        "tables_broken": int(saw["amcheck_ended"] == 2),
        "postgres_errors": saw["postgres_errors"],
        # Each ends in a recovery. The one of a cold start is right.
        "crashes": saw["recoveries"] - (name in COLD),
        "kernel_errors": saw["kernel_errors"] or 0,
        "kernel_log_unread": int(saw["kernel_errors"] is None),
        "checkpoints": saw["checkpoints"],
        "over_50ms": saw["over_50ms"],
        "over_50ms_before": saw["over_50ms_before"],
        "took_median_ms": saw["took_us"]["p50"] / 1e3,
        "took_most_ms": saw["most_us"] / 1e3,
        # By the host's clock, so that a disk that is slow for a moment is none of it.
        "skipped_waiting_ms": saw["skipped_us"] / 1e3,
        "rounds": saw["rounds"],
        "rounds_skipped_in": saw["skipped_in"],
    }


def disks(run, _cpus, _maker, bars):
    """Whether Postgres has what it said is committed, and whether its disk is whole."""
    name, saw, told = run["run"], run["saw"], run["told"]
    if not saw:
        raise ProvesNothing("it was not looked at to the end")
    if name in FILES:
        if saw["passes"] != 5:
            raise ProvesNothing(f"e2fsck went through {saw['passes']} of its 5 passes")
        measured = {"e2fsck_ended": saw["e2fsck_ended"], "journal_unplayed": int(not saw["journal_played"])}
        most = bars["at most"]["files"]
    else:
        measured, most = of_postgres(name, saw), bars["at most"]["postgres"]
    if name in ("right", "fault-disk"):
        if not saw["rounds"]:
            raise ProvesNothing("none of its rounds was timed by the host's clock")
        trips = [trip(one, "THERE") for one in told or [None]]
        measured["hops_disk_owed"] = sum(figures["hops_disk_owed"] for figures in trips)

    if name.startswith("fault-"):
        return measured, uncaught(measured, bars["caught when at least"][name])
    if name != "right":
        return measured, over(measured, most)
    owed = sum(one["stayed"].get("disk", 0) for one in told)
    if owed < bars["disk seen owing at least"]:
        raise ProvesNothing(f"the disk was seen owing an answer only {owed} times")
    return measured, under(measured, bars["at least"]) + over(measured, most | bars["at most"]["skipped"])


def odd(run, _cpus, _maker, bars):
    """Whether `later` ended as it must of an odd machine and said why, what it
    left behind, and what the clocks say of the way it went."""
    name, saw = run["run"], run["saw"]
    if not saw:
        raise ProvesNothing("nothing was seen of it")
    if name == "broken":
        return {}, broken(saw, run["told"])
    if name in ORIGINALS:
        measured = lived_on(saw["before"], saw["after"])
        signs = bars["caught when at least"].get(name)
        return measured, uncaught(measured, signs) if signs else over(measured, bars["at most"]["the originals"])
    measured, wrong = {}, [] if name == "killed" else answer(saw)
    if name in LEAVE_NOTHING:
        wrong += left_behind(name, saw)
    if name in CUT_OFF:
        measured = cut_off(saw, bars["seen on its way at least"])
        wrong += over(measured, bars["at most"]["cut off"])
    if name in BY_CLOCKS:
        measured = by_clocks(name, saw)
        signs = bars["caught when at least"].get(name)
        wrong += uncaught(measured, signs) if signs else over(measured, bars["at most"]["by its clocks"])
    return measured, wrong


def answer(saw):
    """What is wrong with the exit code of `later`, and with its words."""
    said, wrong = " ".join(saw["said"].split())[-400:], []
    if saw["code"] != saw["must"]:
        wrong.append(f"it ended with {saw['code']}, and {saw['must']} is right: {said}")
    if not re.search(saw["words"], saw["said"], re.MULTILINE):
        wrong.append(f"it does not say '{saw['words']}': {said}")
    return wrong


def left_behind(name, saw):
    """What is wrong with what there is in the cluster when `later` and then
    `later rm` are done. Each look has the names of all things by their ids."""
    before, made, after = saw["before"], saw["made"], saw["after"]
    new = made.keys() - before.keys()
    # What a user made of a fork, and what came with it.
    theirs = saw["theirs"].keys() - made.keys() if name == "removed" else set()
    if saw["must"] != REFUSED and not new:
        raise ProvesNothing("nothing that later made was seen, and so nothing that it left would be")
    if name == "removed" and not theirs:
        raise ProvesNothing("the user made nothing of a fork")
    wrong = []
    if saw["must"] == REFUSED and new:
        wrong.append(f"it refused, and left {named(made, new)}")
    if name == "called-off" and (untold := {one for one in new if made[one] and made[one] not in saw["said"]}):
        wrong.append(f"it does not say that it leaves {named(made, untold)}")
    if saw["removed"] != 0:
        wrong.append(f"later rm ended with {saw['removed']}")
    if stay := after.keys() - before.keys() - theirs:
        wrong.append(f"later rm leaves {named(after, stay)}")
    if gone := (before.keys() | theirs) - after.keys():
        wrong.append(f"later rm took what is the user's: {named(before | saw.get('theirs', {}), gone)}")
    return wrong


def named(things, ids):
    return ", ".join(sorted(f"{things[one] or 'a nameless one'} ({one})" for one in ids))


def lived_on(before, after):
    """How the machines that were forked went on meanwhile, by two looks at the
    uptime of each and at this host's. One that does not answer has none."""
    if not before or any(uptime is None for uptime, _ in before.values()):
        raise ProvesNothing("not every original was seen before")
    apart = [
        abs((after[one][0] - uptime) - (after[one][1] - host))
        for one, (uptime, host) in before.items()
        if after[one][0] is not None
    ]
    return {"silent": len(before) - len(apart), "lives_apart_s": max(apart, default=0)}


def cut_off(saw, least):
    """What two looks at a trip saw, and two more after whoever asked for it had
    gone. The first two must have seen it go on."""
    looks = saw["going"] + [look["told"] for look in saw["rest"]]
    if failed := [look["failed"] for look in looks if "failed" in look]:
        raise ProvesNothing(f"its vmm did not answer: {failed[0]}")
    ends = [look["end"] for look in looks]
    ahead = [look["ahead_ns"] / 1e9 for look in looks]
    if ends[:2] != ["GOING", "GOING"]:
        raise ProvesNothing(f"it was {' and then '.join(ends[:2])}, and not on its way")
    if ahead[1] - ahead[0] < least:
        raise ProvesNothing(f"it went on by {ahead[1] - ahead[0]:.4g} s only between two looks")
    went = ahead[2] - saw["from_ns"] / 1e9
    if went >= saw["asked_s"]:
        raise ProvesNothing("it had come to the end of its way by itself")
    first, second = saw["rest"]
    return {
        "went_s": went,
        "looks_not_idle": sum(end != "IDLE" for end in ends[2:]),
        "goes_on_s": ahead[3] - ahead[2],
        # Its own uptime has to go by as this host's does.
        "lives_apart_s": abs((second["uptime_s"] - first["uptime_s"]) - (second["host_s"] - first["host_s"])),
    }


def by_clocks(name, saw):
    """How far a fork is from where it should be, by its own clocks and by those
    of the original, which go on as this host's do."""

    def ahead(look):
        return look["fork"][0] - look["original"][0] if look else 0

    before, after = saw["clocks"]
    (uptime, date), (its_uptime, its_date) = after["fork"], after["original"]
    # When each was started, by its date.
    measured = {"date_apart_s": abs((date - uptime) - (its_date - its_uptime))}
    if name == "date-back":
        return measured
    [told] = [json.loads(line) for line in saw["said"].splitlines() if line.startswith("{")]
    there = datetime.datetime.fromisoformat(told["date_inside"].replace("Z", "+00:00")).timestamp()
    return measured | {
        # The original goes on while the fork is on its way.
        "way_apart_s": abs(ahead(after) - ahead(before) + told["reached_in_s"] - saw["span_s"]),
        "told_uptime_apart_s": abs(uptime - told["uptime_s"]),
        "told_date_apart_s": abs(date - there),
    }


def broken(saw, told):
    """What is wrong with a machine whose clocks were moved in part: it must have
    ended there and then, and left no point of itself. The same look must have
    seen it well before."""
    before, at_once, after = saw["before"], saw["at_once"], saw["after"]
    if not before["kept"] or not before["answers"] or before["phase"] != "running":
        raise ProvesNothing(f"the machine was not well before: {before}")
    if not told or "failed" in told:
        raise ProvesNothing(f"the order to skip was not answered: {told}")
    # Only virtax's own no counts: a point that nobody waited for any longer may
    # be kept yet.
    if not at_once["kept"] and not re.search('never becomes ready|"phase":"stopped"', at_once["why"]):
        raise ProvesNothing(f"it is not known whether a point was kept right then: {at_once['why']}")
    wrong = []
    if told["end"] != "BROKEN" or "as was ordered" not in told["why"]:
        wrong.append(f"NOT CAUGHT: the trip ended as {told['end']}: {told['why']}")
    for when, look in (("right then", at_once), ("later on", after)):
        if look["kept"]:
            wrong.append(f"a point of it was kept {when}")
        if look["answers"]:
            wrong.append(f"it answers {when}")
    if after["phase"] != "stopped":
        wrong.append(f"it is {after['phase']}, and not stopped")
    if '"phase":"stopped"' not in after["why"]:
        wrong.append(f"the capture was not refused for its being stopped: {after['why']}")
    return wrong


def serving(run, _cpus, _maker, bars):
    """How a machine served while its copies were skipped, beside how it did
    while they lay still."""
    name, saw = run["run"], run["saw"]
    if not saw:
        raise ProvesNothing("nothing was seen of it")
    windows = [saw["then"]] if name == "captured" else [saw["still"], saw["then"]]
    for window in windows:
        if None in window["late_ms"] or None in window["clock_ms"]:
            raise ProvesNothing("for a while nobody answered")
    # Of each 20 s. A short stall would not show in that of the whole minute.
    late = [[part["p99"] for part in window["late_ms"]] for window in windows]
    measured = {
        "answers": min(window["answers"] for window in windows),
        "failures": sum(window["asked"] - window["answers"] for window in windows),
        "late_p99_ms": max(late[-1]),
        "late_most_ms": max(part["p100"] for part in saw["then"]["late_ms"]),
    }
    if name == "captured":
        # What a capture costs the machine, with virtax's own vmm as with ours.
        measured["clock_moved_ms"] = max(saw["then"]["clock_ms"]) - min(saw["then"]["clock_ms"])
        return measured, over(measured, {"failures": bars["at most"]["failures"]})
    # By the median, for one bad moment beforehand would excuse all that comes.
    measured["late_p99_more_ms"] = max(late[1]) - statistics.median(late[0])
    measured["clock_drift_ppm"], measured["clock_moved_ms"] = strayed(*windows)
    if signs := bars["caught when at least"].get(name):
        return measured, uncaught(measured, signs)
    measured["copies_least_s"] = least = went_on(saw["trips"], int(name.removeprefix("copies-")), bars)
    if least < bars["a copy goes on in a second by at least"]:
        raise ProvesNothing(f"a copy went on by {least:.4g} s only in a second: it was not skipped all through")
    return measured, under(measured, bars["at least"]) + over(measured, bars["at most"])


def strayed(still, then):
    """How fast the machine's clock drifted from this host's raw one while the
    copies lay still, for no two clocks run quite alike; and how far, in ms, it
    was from going on like that afterwards."""
    before, after = (
        [(window["began_s"] + 10 * part, ms) for part, ms in enumerate(window["clock_ms"])] for window in (still, then)
    )
    (start, first), (end, last) = before[0], before[-1]
    drift = (last - first) / (end - start)
    return abs(drift) * 1e3, max(abs(ms - first - drift * (at - start)) for at, ms in after)


def went_on(trips, copies, bars):
    """The least that a copy went on by, in s, between two words of its trip."""
    if len(trips) != copies:
        raise ProvesNothing(f"{len(trips)} copies were skipped, and not {copies}")
    steps = []
    for words in trips:
        if ended := [end for end, _ in words if end != "GOING"]:
            raise ProvesNothing(f"a copy's trip was over before the minute was: {ended[0]}")
        if len(words) < bars["words of a trip at least"]:
            raise ProvesNothing(f"a trip said only {len(words)} words in the minute")
        steps += [second - first for (_, first), (_, second) in zip(words, words[1:])]
    return min(steps)


def stock(run, _cpus, _maker, bars):
    """How a service as it comes from its image did 25 days on, and 25 more."""
    name, saw = run["run"], run["saw"]
    if not saw:
        raise ProvesNothing("nothing was seen of it")
    if name == "originals":
        measured = lived_on(saw["before"], saw["after"])
        return measured, over(measured, bars["at most"]["the originals"])
    fork = saw["fork"]
    if not fork["told"]:
        raise ProvesNothing(f"later fork ended with {fork['code']}, and said nothing in JSON")
    measured, wrong = {}, []
    if saw["off"]["code"] == 0:
        raise ProvesNothing(f"its check passes where the service was not started: {saw['off']['said']}")
    if saw["original"]["code"] != 0:
        wrong.append(f"the machine that was forked does not pass its check any more: {saw['original']['said']}")
    if name in bars["caught when at least"]:
        stopped = re.search(r"its timer went off last at ([0-9]+) s", fork["told"]["why"])
        measured["timer_stopped_s"] = int(stopped[1]) if stopped and fork["code"] == 1 else 0
        return measured, wrong + uncaught(measured, bars["caught when at least"][name])
    words = bars["cannot be taken on in strides"].get(name)
    must = 3 if words else 0
    if fork["code"] != must:
        return measured, [*wrong, f"later fork ended with {fork['code']}, and {must} is right: {fork['told']['why']}"]
    if words and words not in fork["told"]["why"]:
        wrong.append(f"it does not say why it cannot be told: {fork['told']['why']}")
    trips = [saw[part] for part in (["exactly"] if words else ["strides", "exactly"])]
    for trip in trips:
        if trip["code"] != 0:
            return measured, [*wrong, f"later skip ended with {trip['code']}: {trip['told'] and trip['told']['why']}"]
    if saw["then"]["code"] != 0:
        wrong.append(f"its check ends with {saw['then']['code']} at last: {saw['then']['said']}")
    elif name in bars["counts what it keeps"]:
        # Each question adds one, and it was asked once at 25 days and once at 50.
        then, last = (re.match(r"\s*(\d+)", said) for said in (fork["told"]["said"], saw["then"]["said"]))
        if not then or not last:
            raise ProvesNothing(f"it does not say how many it has: {fork['told']['said']!r}, {saw['then']['said']!r}")
        if int(last[1]) != int(then[1]) + 1:
            wrong.append(f"it had {then[1]} at 25 days and {last[1]} at last, and one more is right")
    if words:
        return measured | {"hour_took_s": saw["exactly"]["took_s"]}, wrong
    first, last = saw["at_first"], saw["at_last"]
    if not first["log_read"] or not last["log_read"]:
        raise ProvesNothing("its kernel's log could not be read")
    measured |= {
        "uptime_days": last["uptime_s"] / 86400,
        "took_s": fork["took_s"] + sum(trip["took_s"] for trip in trips),
        "kernel_errors": len(set(last["complaints"]) - set(first["complaints"])),
        "memory_less_mib": (first["free_kib"] - last["free_kib"]) / 1024,
    }
    most = bars["at most"]["a service"]
    return measured, wrong + under(measured, bars["at least"]) + over(measured, most)


def due(group, cpus, cores):
    """The runs that count on a host of so many cores."""
    return [name for name in RUNS[group][cpus] if CORES.get(name, 1) <= cores]


def verdict(group, runs, cpus, maker, bars, cores=4):
    """What each run measured, and all that is wrong with the group."""
    judges = {
        "clocks": clocks,
        "clocks-short": clocks,
        "clocks-four": clocks,
        "speed": speed,
        "odd": odd,
        "serving": serving,
        "days": days,
        "disks": disks,
        "try": tried,
        "find": find,
        "real": real,
        "itself": itself,
        **dict.fromkeys(STOCK, stock),
    }
    judged = judges[group]
    named = {run["run"]: run for run in runs}
    figures, wrong = {}, []
    for name in due(group, cpus, cores):
        try:
            if name not in named:
                raise ProvesNothing("it is not in the report")
            figures[name], faults = judged(named[name], cpus, maker, bars_of(group, bars))
            wrong += [f"{name}: {fault}" for fault in faults]
        except ProvesNothing as why:
            wrong.append(f"{name} proves nothing: {why}")
        except KeyError as lacking:
            wrong.append(f"{name} proves nothing: its report lacks {lacking}")
    # A sign that was there already does not show what was planted after it.
    for before, name in zip(SPOILT, SPOILT[1:]):
        if before in figures and name in figures:
            signs = bars[group]["caught when at least"][name]
            early = [sign for sign, least in signs.items() if figures[before][sign] >= least]
            wrong += [f"{name} proves nothing: {sign} was so before it was planted" for sign in early]
    return figures, wrong


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def bars_kept(group):
    """By which bars a group was judged, as a sum of these alone: those of
    another group may change and it is still the same proof."""
    bars = json.loads((HERE / "bars.json").read_text(encoding="utf-8"))
    if group not in RUNS:
        return None
    return hashlib.sha256(json.dumps(bars_of(group, bars), sort_keys=True).encode()).hexdigest()


def row(group, round_, cpus, passed, why, figures=None, cpu=None, cores=None):
    """A line of results/."""
    env = os.environ
    link = "{GITHUB_SERVER_URL}/{GITHUB_REPOSITORY}/actions/runs/{GITHUB_RUN_ID}/attempts/{GITHUB_RUN_ATTEMPT}"
    return {
        "group": group,
        "round": round_,
        "cpus": cpus,
        "cpu": cpu,
        "cores": cores,
        "virtax": env.get("VIRTAX_VERSION") or None,
        "vmm": sha256(pathlib.Path(env.get("VMM", "/usr/local/bin/virtax-vmm"))),
        "commit": env.get("GITHUB_SHA"),
        "bars": bars_kept(group),
        "run": link.format_map(env) if "GITHUB_RUN_ID" in env else None,
        "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "pass": passed,
        "why": why,
        "figures": figures or {},
    }


def processor():
    """The maker of this host's processor, and its name."""
    about = {}
    for line in pathlib.Path("/proc/cpuinfo").read_text().splitlines():
        name, _, value = line.partition(":")
        about.setdefault(name.strip(), value.strip())
    return about.get("vendor_id"), about.get("model name")


def collect(groups, rounds, result, rows):
    """A row for each group and round that was asked for: the one it has, or one
    that says there is none. A job that died must not be missing from a count."""
    found = {(one["group"], one["round"], one["cpus"]): one for one in rows}
    asked = [group for together in groups for group in together.split("+")]
    why = {group: result if group in RUNS else f"no group is called {group}" for group in asked}
    return [
        found.get((group, round_, cpus)) or row(group, round_, cpus, False, f"no verdict: {why[group]}")
        for group in asked
        for round_ in rounds
        for cpus in RUNS.get(group, [None])
    ]


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def left_in(folder):
    """The rows that the jobs left. A file cut short is passed over, so that it
    costs its own job the verdict and no other."""
    rows = []
    for file in sorted(pathlib.Path(folder).rglob("rows.jsonl")):
        try:
            rows += lines(file)
        except ValueError as why:
            print(f"{file} cannot be read: {why}", file=sys.stderr)
    return rows


def always_skipped(rows):
    return sorted({one["group"] for one in rows} - {one["group"] for one in rows if one["pass"] is not None})


def summary(rows):
    """What ./try showed, line by line, and whether all of it is right."""
    found = {one["group"]: one for one in rows}
    said, well = [], True
    for group in ("try", "clocks-short"):
        one = found.get(group) or {"pass": False, "why": "it has no verdict", "figures": {}}
        if one["pass"]:
            said += [SHOWN[name].format(**measured) for name, measured in one["figures"].items()]
        else:
            well = False
            said.append(f"NOT RIGHT, {group}: {one['why']}")
    return said, well


def main(words):
    unproved = []
    match words:
        case ["judge", group, cpus, report]:
            maker, cpu = processor()
            bars = json.loads((HERE / "bars.json").read_text(encoding="utf-8"))
            cores = os.cpu_count()
            figures, wrong = verdict(group, lines(pathlib.Path(report)), int(cpus), maker, bars, cores)
            for name, measured in figures.items():
                print(f"{name}:", ", ".join(f"{what} {value:.4g}" for what, value in measured.items()), file=sys.stderr)
            print("\n".join(wrong) or f"{group} on {cpus}: right", file=sys.stderr)
            why = list(wrong)
            if unjudged := only_measured(bars_of(group, bars), maker, cpus):
                why.append(f"only measured here: {', '.join(unjudged)}")
            if left_out := set(RUNS[group][int(cpus)]) - set(due(group, int(cpus), cores)):
                why.append(f"not run on {cores} cores: {', '.join(sorted(left_out))}")
            round_ = int(os.environ.get("ROUND", 1))
            rows = [row(group, round_, int(cpus), not wrong, "; ".join(why), figures, cpu, cores)]
        case ["skip", groups, round_, why]:
            _, cpu = processor()
            rows = [
                row(group, int(round_), cpus, None, f"skipped: {why}", None, cpu, os.cpu_count())
                for group in groups.split("+")
                for cpus in RUNS[group]
            ]
        case ["collect", groups, rounds, result, folder]:
            rows = collect(json.loads(groups), [int(round_) for round_ in json.loads(rounds)], result, left_in(folder))
            unproved = always_skipped(rows)
            for group in unproved:
                print(f"{group} was skipped in every round: nothing is proved of it", file=sys.stderr)
        case ["summary", judged]:
            said, well = summary(lines(pathlib.Path(judged)))
            print("\n".join(said))
            return not well
        case _:
            sys.exit("\n".join(__doc__.splitlines()[2:6]))
    for one in rows:
        print(json.dumps(one))
    return bool(unproved) or any(one["pass"] is False for one in rows)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
