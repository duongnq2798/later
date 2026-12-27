# User guide

How to install `later`, what each command does, how to read its answers, and where its limits are. New here? Begin with the
[README](../README.md).

- [Install and take back](#install-and-take-back)
- [The commands](#the-commands)
- [Write a good check](#write-a-good-check)
- [How `later find` searches](#how-later-find-searches)
- [What the answers mean](#what-the-answers-mean)
- [For scripts](#for-scripts)
- [When it refuses](#when-it-refuses)
- [Limits](#limits)

## Install and take back

You need an x86-64 server with KVM, Linux 6.17 or later, the TSC as its clock, `curl`, Python 3.11 or later, and `sudo`.
With `--install`, `sudo` must ask for no password; otherwise a `sudo -v` just before is enough. The server has virtax 0.1.17
to 0.1.23 with one worker, or is an empty Ubuntu 26.04 with an ssh server. The README says [how much free disk it
needs](../README.md#getting-started); from virtax 0.1.22 on that much has to be free too where the worker makes disks from
images, which is `/var/lib/virtax/worker/scratch` unless you chose another place. Fetch the repository, and run all commands from its folder:

```sh
git clone https://github.com/duongnq2798/later && cd later
```

| | |
|---|---|
| `./try` | on a server that has virtax: about three minutes |
| `./try --install` | on an empty one: runs virtax's own installer first, one minute more |
| `./try --build` | builds the patched `virtax-vmm` there and fetches none, some seven minutes more; also for another release that the patches fit |
| `./try undo` | takes it back, but for what `--install` put there; run `later rm` for your own machines first |

`later` needs the patched `virtax-vmm`, which is in place from `./try` to `./try undo`. After `--install`, run
`. ~/later-virtax/env` in each new shell: it sets `VIRTAX_API` and `VIRTAX_API_KEY`, by which `vx` reaches virtax, and puts
`vx` on the PATH. `later` has no file of its own. A big machine may need one setting: `LATER_LIMITS='{"point": 900}'` lets a
capture take 900 s in place of 300.

What it changes: it fetches a `virtax-vmm` that GitHub Actions built from these patches, checks it against the sum in
[vmm/](../vmm), puts it in the place of virtax's own, and starts two machines. `--install` also puts virtax there, with
packages and a kernel module, and starts the ssh server, which has to be installed (`sudo apt install openssh-server`):
all of that stays. Where less than 40 GiB are free, it also gives virtax's disks a file system in the file
`/var/lib/virtax-room.img`. That is mounted only until the server's next restart, so such a server is one to try things
on, and not one to keep. It adds a key to `~/.ssh/authorized_keys`, which `./try undo` takes away.

Machines that are already running are left alone, in the same process and program. Start none in the moment in which
`./try` or `./try undo` changes the file: virtax could give it a process that is about to be ended, and would start it
again some seconds later. One that virtax starts, wakes or restarts from then on runs on the patched `virtax-vmm`,
until it is stopped and started again after `./try undo`. Run `./try undo` before the next `virtax-install up`, which
otherwise finds a file that is not its own, and refuses while machines run.

## The commands

```text
later find MACHINE --until TIME --ask CMD            finds when the check begins to fail
later fork MACHINE --to TIME[,TIME...] [--ask CMD]   forks it, takes a fork to each time, and asks the check there
later skip FORK --for TIME [--steps 400s]            takes a fork further ahead
later rm MACHINE                                     removes all that later made from it
```

Run it as `./later` from the repository, or put that folder on the PATH.

A TIME is written like `26d`, `24d21h12m` or `90s`, and is at most 60 days. MACHINE is an id or a name, as `vx` has them.

| Option | Of | What it does |
|---|---|---|
| `--every TIME` | `find` | how often to ask on the way: a day, unless given, and less often when it looks more than 40 days ahead or the check takes longer |
| `--ask CMD` | `find`, `fork` | the check |
| `--ask-within TIME` | `find`, `fork` | how long the check may take: 30 s, unless given |
| `--exactly` | `find`, `fork` | goes from timer to timer all the way: slower, but no timer fires late |
| `--at-once N` | `fork` | how many forks go at once: as many as the server has processors for, unless given |
| `--steps TIME` | `skip` | goes in steps of at most 400 s; without it, from timer to timer |
| `--json` | `find`, `fork`, `skip` | prints for programs |

`later fork` goes in steps of 400 s, except for the last two hours before each time. Its forks run on until `later rm`, so
that you can look into them. `vx` wants an id for that and not the name, and `vx machine list` shows both: `vx machine exec
ID -- date`.

## Write a good check

The check is a command for `sh` in the fork, and passes when it ends with 0 within 30 s. It runs inside the machine, so it
can use only what is there: `wget` in an Alpine image, `curl` in others, or the service's own client.

- **Ask for the work, not for the port.** `[ "$(redis-cli get key)" = value ]` says more than a port that is open. Only the
  exit code counts: `redis-cli get key` alone passes also when the key is gone.
- **Give it a time limit of its own**, such as `wget -T 2`. A service that hangs is then named sooner and more exactly.
- **Ask more than once if one answer can be luck.** FreeUnit still answered now and then on the days in which it was ill.

It is also asked before any time is skipped, by `later fork` in each fork and by `later find` in its first copy: what fails
there fails for being a copy, and not for its age.

## How `later find` searches

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/user-flow-dark.svg">
  <img src="diagrams/user-flow.svg" width="960" alt="later find takes a point, looks at each day, halves the day that fails, goes through the end exactly, and tries it twice more.">
</picture>

`later find` goes ahead a day at a time (`--every`), or a day and a half when it looks 60 days ahead. Each time it makes
a new copy from the last good point and asks it once, on arrival. So nobody has asked since day 0, and a fault that is
gone as soon as somebody asks is found too: `later` then says that it may show only when nobody asks for long. The day
in which the check fails is halved, in steps down to two hours and then exactly, until the last check that passed and
the first that failed begin about a second apart. The time that the failing one took is added to what `later` names:
in [the run on HAProxy](../README.md#the-solution), `wget` waited 2 s. Then, twice more, one copy has to pass 3 s before that stretch and another to fail at its end.

If the fault is at most three days ahead, these last copies go exactly all the way from day 0. Farther ahead they go
exactly only from the last good point, and `later` says that timers which were late before may have a part in what it
found. A check that fails after steps and passes exactly proves nothing: `later` then goes on exactly, up to three days
ahead, and ends with 3 if all is well there. A fault that has passed again by the time the check is asked is not seen.

## What the answers mean

| Exit code | Meaning |
|---|---|
| 0 | Every fork got to its time, and the check passed there |
| 1 | The check failed, or the service ended or began again on the way. `later find` says so only of what failed three times out of three |
| 2 | Refused; nothing is left behind |
| 3 | It cannot be told for every time that was asked for. This is never shown as a 0 |

A line of `later find` such as `+25d: reached in 5 s; date inside 2027-01-18 00:14:39; FAILED: wget: download timed out`
says how far ahead the copy was, how long the way took, which date its machine shows, and what the check said.

When `later find` has found a fault it keeps the last good point, some seconds before it, and prints the `vx` commands that
make a machine from it. `later rm MACHINE` removes that point too.

## For scripts

`--json` prints one object for each fork, and `later find --json` one at the end. What is refused prints none: look at the
exit code first, and for the reason on standard error. This is [what it
printed](https://github.com/duongnq2798/later/actions/runs/51819436936) for Node 10.8.0, with `why` shortened:

```json
{
    "verdict": "failed",
    "why": "its timer went off last at 2147483 s, 5 s ago; ...",
    "said": "its timer went off last at 2147483 s, 5 s ago\n",
    "failed_of_3": 3,
    "until": "26d",
    "every": "1d",
    "passed_at": {"ahead": "24d20h28m59.6s", "uptime_s": 2147487.78, "date_inside": "2027-01-19T13:41:27Z"},
    "failed_at": {"ahead": "24d20h29m0.4s", "uptime_s": 2147488.49, "date_inside": "2027-01-19T13:41:27Z"},
    "point": {
        "id": "pnt_0007779d7f0964401f8f",
        "name": "later-757093da-at-24d20h28m43s",
        "ahead": "24d20h28m43.3s", "uptime_s": 2147471.51, "date_inside": "2027-01-19T13:41:10Z"
    },
    "late_timers_ruled_out": false,
    "connections_lost": 0,
    "only_when_nobody_asks": false
}
```

`verdict` is `passed`, `failed` or `unproven`. `point` is the last good point, which is kept. In CI the exit code is enough:

```sh
verdict=0
./later fork web --to 7d,30d --ask 'wget -T 2 -qO- 127.0.0.1:8080' || verdict=$?
./later rm web
exit $verdict
```

## When it refuses

It says why in a sentence, with exit code 2, and leaves nothing behind. Most often:

- **The patched `virtax-vmm` is not in place**: run `./try`.
- **`later skip` was given a machine that `later` did not make**: it takes only its own forks, as there is no way back.
- **The machine's image has no `sh`**, as one that is built from scratch: `later` looks at the machine by it, and asks the check
  by it.
- **The storage pool has too little room for the first point**: `later rm` what you no longer need. If the room runs out on
  the way, `later find` ends with 3.

With exit code 3 `later` says what was in the way. If the machine wakes too often to go in steps, `--exactly` may get it
there, slowly.

## Limits

- **It has run only on GitHub's runners so far**, which are virtual machines themselves, and not yet on a dedicated
  server.
- **Days ahead go in steps, with timers late.** A fault that builds up a little at each tick, such as a slow leak, is
  not found that way, unless `--exactly` is given. HAProxy 2.4, 2.8 and 3.0 take a late timer for a changed clock, and
  pass day 25 in steps. [Taken there exactly](../results/trials.md#haproxy), in some 48 minutes, they fail like 3.5.1.
  When all passes in steps, `later find` says that this can be so.
- **`later find` asks each copy once.** What builds up with each request is not found.
- **A machine that is busy is not skipped.** One that reads 4 MiB from its disk every 20 ms gets ahead 8 to 25 times
  as fast as real time, and one that computes gets ahead no faster than it would. What wakes up more often than every
  10 ms, as MySQL 9 does, keeps a machine from going in steps: `later find` and `later fork` end with 3, unless
  `--exactly` is given. A week then takes hours, where an idle service takes a quarter of an hour.
- **A fork stands alone.** It has another address, and the connections that its service held to others are lost. `later`
  counts these, and does not blame the time for a check that fails after. A fork has no way out but one: where the
  cluster has host services, it still reaches them, with a date that is weeks ahead. `later` says so where it is so.
- **Let the service be the machine's own command, and not one that `vx machine exec` runs.** In a machine made from a
  point, and so in each copy that `later` makes, such a program is ended as soon as it prints. On virtax 0.1.21 it is
  ended there within half a minute though it prints nothing
  ([virtax#2141](https://github.com/boxd-sh/virtax/issues/2141)); [on 0.1.22 and
  0.1.23](https://github.com/duongnq2798/later/actions/runs/52083100967) that is mended. The original serves on. `later
  find` then names a fault less than half a minute ahead that is not the service's, or ends with 3 when the program is
  gone at once. A program that its caller lets go of went on in the copies there and [on 0.1.20 and
  0.1.21](https://github.com/duongnq2798/later/actions/runs/51902790463):
  `vx machine exec ID -- sh -c "setsid sh -c 'SERVICE' < /dev/null > /dev/null 2>&1 &"`.
- **Before virtax 0.1.20 a copy's disk can be older than its memory**
  ([virtax#1987](https://github.com/boxd-sh/virtax/issues/1987)): each time that virtax had to try a capture again while
  the machine wrote, and now and then otherwise. What was written last is then missing on the copy's disk, and nothing
  shows it.
- **It needs room in virtax's storage pool.** To find a fault in 26 days takes about 7 GiB for a machine of 256 MiB,
  and the point that is kept holds them until `later rm` removes it. When less of the pool is free than virtax keeps
  for new disks, every write waits, in every machine. So `later` looks before each point, and stops where the room may
  not do. Before 0.1.21 virtax keeps 64 MiB for each point even if nothing was written
  ([virtax#1936](https://github.com/boxd-sh/virtax/issues/1936)). Not even `later rm` can remove a machine that waits so,
  until there is room ([virtax#1992](https://github.com/boxd-sh/virtax/issues/1992)). virtax 0.1.20 was to mend that;
  its reporter still met it there and on 0.1.21, and another user on 0.1.22.
- **One worker, x86-64, virtax's own guest kernel**, and no `put_away`. Machines of 2 and 4 processors were tried less
  than those of 1, as [results](../results/README.md) shows, and of more not at all.

<details><summary>Smaller limits</summary>

- While time is skipped, waiting for something outside the machine can time out: a name that is looked up, or one of
  virtax's host services. So can waiting for a page of the machine's memory that its host still has to read in, where
  KVM tells the guest of it: only what the disks owe is known.
- A fork that is restarted is back at today's date. Its CMOS clock and `/dev/ptp0` show the host's time all along, so a
  program that sets the date by one of them takes it back to today.
- Capturing a machine moves its clock by up to 41 ms, and its slowest answer then took up to 159 ms. That is so with
  virtax's own `virtax-vmm`, and is not the skipping.
- Whoever can call the cluster's API can skip any machine on the patched `virtax-vmm`, by `own_risk` an original too.
  `later` skips only what it made.
- The patched `virtax-vmm` is built without link-time optimization, to be built in minutes, where virtax's own has it.
- It answers each call to a guest service named `later` itself. A machine with a service of its own by that name is not
  reached by it.
- A machine with as many processors as its host leaves none to what skips it. With 4 on a host of 4, up to 1.4% of its
  timers were 1 to 7 ms late on two kinds of Xeon, and at most 0.5% on the five other processors that were met.

</details>
