#!/usr/bin/env python3
"""Judges what the groups of prove/ saw of machines that were skipped.

    judge.py judge GROUP CPUS REPORT           the row of a group that ran
    judge.py skip GROUPS ROUND WHY             rows for groups that are not to run here
    judge.py collect GROUPS ROUNDS RESULT DIR  a row for each group and round asked for

A report has a line for each run: {"run": its name, "saw": what was seen, as the
program in the machine printed it, "told": the last word of the trip}. Either can be
{"failed": WHY} in its place. The bars are in bars.json, beside this file. A run
without a planted fault must keep within all of them. A run with one must be
caught, and by that fault's own sign. A run that lacks anything it is judged by
proves nothing, and then its group fails: what is missing is never taken for a
nought.

A row is a line of results/. Its "pass" is true, false, or null for a group
that was not to run on this processor and does not count. Its "why" also names
the bars that were only measured there. The exit code is 1 when a row is false,
and when a group was skipped in every round: then nothing was proved of it.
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
RUNS = {
    "clocks": {1: ON_ONE, 2: ON_TWO},
    "speed": {1: ["postgres", "node"]},
    "odd": {
        1: [*LEAVE_NOTHING[:-1], "ahead", "further", "killed", "theirs", "held", *ORIGINALS],
        2: ["two-cpus", "broken"],
    },
    "serving": {1: "captured copies-1 copies-2 copies-4 fault-stalled fault-dropped fault-date".split()},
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
    return {"disk_over_10ms": saw["over_10ms"], "disk_p99_ns": saw["p99"], "disk_most_ns": saw["p100"]}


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
        # A host that stalls makes reads slow too, whatever its vmm does.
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
    # One that virtax was asked for in time, and refused or gave up. One that
    # nobody waited for any longer may be kept yet.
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
    """How fast the machine's clock drifted from this host's while the copies lay
    still, for no two clocks run quite alike; and how far, in ms, it was from
    going on like that afterwards."""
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


def due(group, cpus, cores):
    """The runs that count on a host of so many cores."""
    return [name for name in RUNS[group][cpus] if CORES.get(name, 1) <= cores]


def verdict(group, runs, cpus, maker, bars, cores=4):
    """What each run measured, and all that is wrong with the group."""
    judged = {"clocks": clocks, "speed": speed, "odd": odd, "serving": serving}[group]
    named = {run["run"]: run for run in runs}
    figures, wrong = {}, []
    for name in due(group, cpus, cores):
        try:
            if name not in named:
                raise ProvesNothing("it is not in the report")
            figures[name], faults = judged(named[name], cpus, maker, bars[group])
            wrong += [f"{name}: {fault}" for fault in faults]
        except ProvesNothing as why:
            wrong.append(f"{name} proves nothing: {why}")
        except KeyError as lacking:
            wrong.append(f"{name} proves nothing: its report lacks {lacking}")
    return figures, wrong


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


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
        "vmm": sha256(pathlib.Path(env.get("VMM", "/usr/local/bin/virtax-vmm"))),
        "commit": env.get("GITHUB_SHA"),
        "bars": sha256(HERE / "bars.json"),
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
            if unjudged := only_measured(bars[group], maker, cpus):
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
        case _:
            sys.exit("\n".join(__doc__.splitlines()[2:5]))
    for one in rows:
        print(json.dumps(one))
    return bool(unproved) or any(one["pass"] is False for one in rows)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
