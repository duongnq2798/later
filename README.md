# later

Some faults show only after weeks: a counter that overflows, a timer that dies, a certificate that runs out. `later`
forks a [virtax](https://github.com/boxd-sh/virtax) machine that is serving, takes the forks weeks ahead in seconds, and
asks each of them there whether all is well. The machine itself serves on. When something fails, `later` finds the
second in which it begins to.

Node 10.8.0 has such a fault: its timers stop for good after 2^31 ms, which is 24.8 days. Here is a service on it that
was started ten seconds before:

```
$ ./later find node-10.8.0 --until 26d --ask 'said=$(wget -qO- 127.0.0.1:8080); echo "$said"; [ "$said" = ok ]'
+1d: reached in 2 s; date inside 2026-12-24 13:07:57; passed
+2d: reached in 2 s; date inside 2026-12-25 13:07:57; passed
  ...
+24d: reached in 2 s; date inside 2027-01-16 13:07:57; passed
+25d: reached in 2 s; date inside 2027-01-17 13:07:57; FAILED: its timer went off last at 2147212 s, 12799 s ago
  ...
The check begins to fail between +24d20h31m17.6s and +24d20h31m18.4s, in 3 of 3 tries:
  passed at +24d20h31m17.6s: uptime 2147488.93 s, date inside 2027-01-17T09:39:15Z
  failed at +24d20h31m18.4s: uptime 2147489.68 s, date inside 2027-01-17T09:39:16Z: its timer went off last at 2147484 s, 5 s ago
```

That took it less than five minutes. It leaves a point from 16 s before that, and prints the commands that make a machine
from it, to be there when it happens.

Node 10.9.0 has the fault mended. `later fork` asks at the times that you name, here the same service on both:

```
./later fork node-10.8.0 --to 1h,24d21h12m --ask 'said=$(wget -qO- 127.0.0.1:8080); echo "$said"; [ "$said" = ok ]'
  +1h: there in 5 s, where it is 2026-12-23T10:31:48Z: passed
  +24d21h12m: there in 35 s, where it is 2027-01-17T06:43:54Z: failed: its timer went off last at 2147483 s, 2446 s ago
./later fork node-10.9.0 --to 1h,24d21h12m --ask 'said=$(wget -qO- 127.0.0.1:8080); echo "$said"; [ "$said" = ok ]'
  +1h: there in 5 s, where it is 2026-12-23T10:32:30Z: passed
  +24d21h12m: there in 36 s, where it is 2027-01-17T06:44:36Z: passed
```

The far fork goes in steps of 400 s until two hours before its time, and from there exactly, from timer to timer.

## Try it

On a server that has virtax 0.1.17, 0.1.18 or 0.1.19, or on an empty Ubuntu 26.04 server, x86-64 with KVM:

```
git clone https://github.com/duongnq2798/later && cd later
./try            # on a server that has virtax
./try --install  # on an empty one: runs virtax's own installer first
./try --build    # on one with another release that the patches fit: builds the virtax-vmm there, from source
./try undo       # gives everything back
```

It takes about three minutes, says first what it will change, and refuses in one sentence where it cannot run. It does
what is shown above, then skips the time of a machine whose clocks are watched from the inside, once as it should be and
once with each of four faults planted in the skipping, and says whether the watcher found them.

What it changes: it puts a patched `virtax-vmm` in the place of virtax's own. Machines that run meanwhile are left alone,
in the same process and by the same program. One that is started, woken or restarted by virtax from then on runs on the
patched one, until it is stopped and started again after `./try undo`. Run `./try undo` before the next
`virtax-install up`, which would take the patched one for a stranger's.

## Use it

```
later find MACHINE --until TIME --ask CMD            finds when the check begins to fail, by copies that go day by day
later fork MACHINE --to TIME[,TIME...] [--ask CMD]   forks it, takes a fork to each time, and asks the check there
later skip FORK --for TIME [--steps 400s]            takes a fork further ahead
later rm MACHINE                                     removes all that later made from it
```

`later` is one file of Python 3 with nothing but the standard library, and does everything by `vx`.

The check is a command for `sh` in the fork, and passes when it ends with 0. It is asked in each fork before any time is
skipped too: one that fails there fails for being a fork, and not for its age.

`later find` has a copy go on by a day at a time (`--every`), and asks it each time. When the check fails, it halves the
day, always from the last point that was good, until about a second is left. Then it has that go twice more, and says
that it failed only when it did so three times out of three. Where the first bad second is no more than three days
ahead, one more copy goes there exactly all the way: so it is seen whether only timers that fired late are to blame.
Farther ahead it says that this may be. A fault that has passed again by the time the check is asked is not seen.

The exit code is the verdict:

| | |
|---|---|
| 0 | every fork got to its time, and the check passed there |
| 1 | the check failed in a fork, or its service ended or began again on the way |
| 2 | refused, and nothing is left behind |
| 3 | it cannot be told, or not for every time that was asked for. This is never shown as a 0 |

## How time is skipped

A machine is idle when all its processors sleep, no interrupt is on its way to them, its disks owe it no answer and no
timer is due. Nothing happens in it then until its next timer goes off, and nobody but the clock is waited for. The
patched `virtax-vmm` holds all processors in that moment, looks at all of this again, moves the TSC, the armed timers and
KVM's clock ahead together, to the next timer and never past it, and lets them go. That takes about a tenth of a
millisecond, and a second of an idle service has some ten of them. While the machine works, its time goes by as ever.

- **Exactly** is from timer to timer. No timer goes off early, and none is passed over.
- **In steps**, of 400 s at most, is for days. Timers that are passed go off late, as after a long pause. It shows what
  comes with uptime or with the date, and not what builds up a little at each tick.

A skipped machine keeps its own time: virtax sets a machine's date to the host's whenever it comes back from a pause, a
sleep or a capture, and this is left out for one that was skipped.

Only copies are skipped, as there is no way back. The vmm refuses a machine that does not come from a point.

The [patches](patches) are six, fit virtax v0.1.17, v0.1.18 and v0.1.19 as they are, and touch no other program of
virtax. The order to skip goes the way of any call to a guest service, by `vx machine call`.

## How it is proved

The programs that watch, in [prove/guest](prove/guest), run inside the machine and know nothing of the skipping: they set
a thousand timers, compare every clock the kernel has, read the disk, write to Postgres. A look at them counts only if
the same look finds a fault that is planted for it in the skipping, in the vmm that is released and not in a build of its
own: a hop that goes 20 ms too far, a clock left behind, timers not set again, a disk not waited for, a refusal by KVM
half way, a machine that forgets that it was skipped. Without the file `/run/virtax/skip-faults`, which only root can
make, the vmm refuses an order that asks for a fault.

[prove/bars.json](prove/bars.json) says what is right and what is caught. Each group of `prove/` is run at GitHub, each
round on a fresh machine. [results](results) keeps every round, also those that failed, and shows the worst figures of all
of them beside their bars.

## What it does not do

- **It has not run on a server of its own yet**, only on GitHub's runners, which are virtual machines themselves.
- It is for a machine that stands alone. A fork has no way out and another address, and what its service held open to
  others is lost to it. `later` counts these connections, and does not blame the time for a check that fails after.
- Points and copies take room in virtax's storage pool. When less of it is free than virtax keeps for new disks, whatever
  is written waits, in every machine. So `later` looks first, and refuses where the room may not do. To find a fault in
  26 days takes about 6 GiB for a machine of 256 MiB. The point that is left holds them until `later rm` removes it.
  About 0.2 GiB is kept by virtax for each machine that was captured.
- A machine that is busy is not skipped. One that writes to its disk all the time gets ahead about 40 times as fast as
  real time, and one that computes gets ahead no faster than it would.
- What wakes up more often than every 10 ms keeps a machine from going in steps. It can only go exactly, which is much
  slower for days: about a quarter of an hour for a week.
- While time is skipped, what is waited for from outside the machine can run out of its time: a name that is looked up,
  or one of virtax's host services. Afterwards both work.
- A fork that is restarted is back at today's date. Its CMOS clock and `/dev/ptp0` show the host's time all along, so
  that a program that sets the date by one of them takes it back to today.
- Capturing a machine moves its clock by some 25 ms and holds up one answer for about a tenth of a second. That is so
  with virtax's own `virtax-vmm` too.
- When a skipped machine is copied, its kernel notes `clock not set to 1969-12-31`, and init that `the clock is set`.
  Neither is an error.
- Who can call the cluster's API can skip any copy in it. A machine of yours that was itself made from a point is a
  copy to the vmm. `later` skips only what it made.
- One worker, x86-64, virtax's own guest kernel, and no `put_away`.

## What was there before

That an idle machine's clock can go to the next timer at once is not new.
[Trigger.dev](https://trigger.dev/blog/deterministic-firecracker-vms) does it to replay Firecracker machines from a seed,
with patches to Firecracker, KVM and the guest's kernel.
[Rewind VM](https://rewindvm.dev) does it on KVM as it is, with a patched guest kernel, and forks the runs that it has
recorded. Both make a run repeatable, which `later` does not. What `later` adds: the guest's kernel and KVM are as they
were, and what goes ahead are copies of a machine that is already serving, each to a day of its own.

## What is in here

| | |
|---|---|
| `later` | the command |
| `try` | shows it on a server, and takes it back |
| `patches/` | what is changed in `virtax-vmm` |
| `prove/` | the groups of runs, the programs inside the machines, the bars and the judge |
| `tests/` | tests of `later`, `try` and the judge that need no virtax: `python3 -m unittest discover -s tests` |
| `tools/` | applies, checks and builds the patches |

The patches, and the `virtax-vmm` built from them, are under virtax's own terms, the
[PolyForm Noncommercial License](patches/LICENSE). All else is under the [Apache License 2.0](LICENSE).
