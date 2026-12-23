#!/usr/bin/env python3
"""Judges what the programs of prove/guest saw in a machine that was skipped.

    judge.py judge GROUP CPUS REPORT           the row of a group that ran
    judge.py skip GROUPS ROUND WHY             rows for groups that are not to run here
    judge.py collect GROUPS ROUNDS RESULT DIR  a row for each group and round asked for
    judge.py summary ROWS                      what ./try showed, for a person

A report has a line for each run: {"run": its name, "saw": what the program in
the machine printed, "told": the last word of the trip}. Either can be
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
RUNS = {
    "clocks": {1: ON_ONE, 2: ON_TWO},
    "speed": {1: ["postgres", "node"]},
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
    "right": "A machine's clocks went {hops:.0f} times ahead, {times:.0f} times as fast as real time: {missed} of its"
    " timers were lost, {early} were early and {late_share:.1%} came 1 ms late or more.",
    "fault-overshoot": "Four faults were planted in the skipping, and the same look at the clocks found each:\n"
    "  a hop goes 20 ms too far: {late_share:.0%} of the timers were late",
    "fault-kvm-clock": "  KVM's clock is left behind: the kernel's log clock lost {log_apart_share:.0%} of the time",
    "fault-timers": "  timers are not set again: {late_share:.0%} of them were late or lost",
    "fault-disk": "  the disk is not waited for: {disk_over_10ms} of its answers took over 10 ms",
}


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
        signs = bars["caught when at least"][name]
        lacking = {sign: least for sign, least in signs.items() if measured[sign] < least}
        return measured, [f"NOT CAUGHT: {sign} is {measured[sign]:.4g}, caught at {least}" for sign, least in lacking.items()]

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


def under(measured, least):
    return [f"{what} is {measured[what]:.4g}, under {bar}" for what, bar in least.items() if measured[what] < bar]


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


def bars_of(group, bars):
    """A short group is judged by the bars of the whole one."""
    return bars[group.removesuffix("-short")]


def verdict(group, runs, cpus, maker, bars):
    """What each run measured, and all that is wrong with the group."""
    judged = {"clocks": clocks, "clocks-short": clocks, "speed": speed, "try": tried}[group]
    named = {run["run"]: run for run in runs}
    figures, wrong = {}, []
    for name in RUNS[group][cpus]:
        try:
            if name not in named:
                raise ProvesNothing("it is not in the report")
            figures[name], faults = judged(named[name], cpus, maker, bars_of(group, bars))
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
            figures, wrong = verdict(group, lines(pathlib.Path(report)), int(cpus), maker, bars)
            for name, measured in figures.items():
                print(f"{name}:", ", ".join(f"{what} {value:.4g}" for what, value in measured.items()), file=sys.stderr)
            print("\n".join(wrong) or f"{group} on {cpus}: right", file=sys.stderr)
            why = list(wrong)
            if unjudged := only_measured(bars_of(group, bars), maker, cpus):
                why.append(f"only measured here: {', '.join(unjudged)}")
            round_ = int(os.environ.get("ROUND", 1))
            rows = [row(group, round_, int(cpus), not wrong, "; ".join(why), figures, cpu, os.cpu_count())]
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
