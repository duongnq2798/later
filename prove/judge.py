#!/usr/bin/env python3
"""Judges what the programs of prove/guest saw in a machine that was skipped.

    judge.py judge GROUP CPUS REPORT           the row of a group that ran
    judge.py skip GROUPS ROUND WHY             rows for groups that are not to run here
    judge.py collect GROUPS ROUNDS RESULT DIR  a row for each group and round asked for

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
RUNS = {
    "clocks": {1: ON_ONE, 2: ON_TWO},
    "speed": {1: ["postgres", "node"]},
    "days": {1: DAYS},
    "disks": {1: DISKS},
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
        return measured, not_caught(measured, bars["caught when at least"][name])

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


def not_caught(measured, signs):
    """What a planted fault lacks of its own signs."""
    lacking = {sign: least for sign, least in signs.items() if measured[sign] < least}
    return [f"NOT CAUGHT: {sign} is {measured[sign]:.4g}, caught at {least}" for sign, least in lacking.items()]


def under(measured, least):
    return [f"{what} is {measured[what]:.4g}, under {bar}" for what, bar in least.items() if measured[what] < bar]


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
REFUSED = {"host-original": "is not a copy of another", "host-stock": "no such guest service"}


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
        caught = not_caught(measured, bars["caught when at least"][name])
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
    if name in REFUSED and REFUSED[name] not in (told or {}).get("failed", ""):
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
        "took_most_ms": saw["took_us"]["p100"] / 1e3,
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
        trips = [trip(one, "THERE") for one in told or [None]]
        measured["hops_disk_owed"] = sum(figures["hops_disk_owed"] for figures in trips)

    if name.startswith("fault-"):
        return measured, not_caught(measured, bars["caught when at least"][name])
    if name != "right":
        return measured, over(measured, most)
    owed = sum(one["stayed"].get("disk", 0) for one in told)
    if owed < bars["disk seen owing at least"]:
        raise ProvesNothing(f"the disk was seen owing an answer only {owed} times")
    return measured, under(measured, bars["at least"]) + over(measured, most | bars["at most"]["skipped"])


def verdict(group, runs, cpus, maker, bars):
    """What each run measured, and all that is wrong with the group."""
    judged = {"clocks": clocks, "speed": speed, "days": days, "disks": disks}[group]
    named = {run["run"]: run for run in runs}
    figures, wrong = {}, []
    for name in RUNS[group][cpus]:
        try:
            if name not in named:
                raise ProvesNothing("it is not in the report")
            figures[name], faults = judged(named[name], cpus, maker, bars[group])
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
            figures, wrong = verdict(group, lines(pathlib.Path(report)), int(cpus), maker, bars)
            for name, measured in figures.items():
                print(f"{name}:", ", ".join(f"{what} {value:.4g}" for what, value in measured.items()), file=sys.stderr)
            print("\n".join(wrong) or f"{group} on {cpus}: right", file=sys.stderr)
            why = list(wrong)
            if unjudged := only_measured(bars[group], maker, cpus):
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
        case _:
            sys.exit("\n".join(__doc__.splitlines()[2:5]))
    for one in rows:
        print(json.dumps(one))
    return bool(unproved) or any(one["pass"] is False for one in rows)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
