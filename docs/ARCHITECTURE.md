# Architecture

What runs where, how one order to skip goes through it, which code does what, how it is proved, and how it gets to a server.
The pictures are drawn by [tools/draw](../tools/draw), a script in this repository.

- [What runs where](#what-runs-where)
- [How time is skipped](#how-time-is-skipped)
- [The order to skip](#the-order-to-skip)
- [The parts](#the-parts)
- [How a claim is proved](#how-a-claim-is-proved)
- [From patches to a server](#from-patches-to-a-server)
- [Choices, and what they cost](#choices-and-what-they-cost)

## What runs where

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/system-architecture-dark.svg">
  <img src="diagrams/system-architecture.svg" width="960" alt="later runs vx, which talks to virtax-control and virtax-worker. Your machine runs on virtax's own vmm, its copies on the patched one.">
</picture>

virtax runs each machine in a process of its own, `virtax-vmm`. Only that program is changed. `later` is no daemon: it is a
command that runs `vx`, and ends.

A machine that already ran stays on the program that it was started with. `later` captures it to a **point**, its memory and
its disks, and starts **copies** from that point. These run on the patched program. In `later find` each look is a new copy
from the last good point, and only one goes at a time; `later fork` lets several go at once.

## How time is skipped

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/hop-dark.svg">
  <img src="diagrams/hop.svg" width="960" alt="One hop: asleep, hold, look again, move, let go.">
</picture>

A machine is idle when all its processors sleep, no interrupt is on its way to them, its disks owe it no answer and no
timer is due. Nothing happens in it until its next timer goes off, unless something comes from outside, such as a
packet. That is not lost, but it comes after the time that was skipped, so a wait for it can [time
out](hop.md#what-it-does-not-claim). The patched `virtax-vmm` holds all processors in that moment, checks all of this
again, moves the clocks and timers ahead, and lets them go. That is a hop, and all hops of one order are a trip. A
machine of one processor is held for [0.07 ms in the median, 0.11 ms in 99 of 100 hops and 1.12 ms at the
longest](../results/trials.md#how-long-the-processors-are-held). In KVM's words:

- **Asleep?** `blocking` in each vCPU's statistics (`KVM_GET_STATS_FD`) says so, without an exit of the guest. Halt
  polling is off meanwhile.
- **Held.** The thread of each vCPU is kicked out of `KVM_RUN`, and the vCPU is checked again: halted, nothing in its
  APIC's IRR, no NMI, and no open request in a disk's queue.
- **Moved.** The TSC goes ahead by `KVM_VCPU_TSC_OFFSET`, then the timer is armed again by `IA32_TSC_DEADLINE`, and
  KVM's clock is set by `KVM_SET_CLOCK`: always reckoned from one and the same first reading, and read back, so that no
  error adds up.
- **Not taken for a hang.** After a long step `KVM_KVMCLOCK_CTRL` tells the guest's kernel that its host had stopped
  it.

[hop.md](hop.md) goes through what can come during a hop, such as a wake-up between "asleep" and "held", says why it is not
lost, and which of it no check covers.

Time is skipped in two ways:

- **Exactly** is from timer to timer, some ten in a second of an idle service. None goes off early, and none is passed
  over. Idle Postgres and Node went at least 407 times as fast as real time.
- **In steps** is for days, and takes one to ten seconds for each day of an idle service. A step is 400 s at most,
  as the guest's kernel can go some 440 s without a look at its clock. Timers that are passed go off late.

A skipped machine keeps its own time. virtax sets a machine's date to the host's whenever it comes back from a pause, a
sleep or a capture, but no longer does so for one that was skipped. From virtax 0.1.25 on, where a paused machine's clocks
stand still, the time that it stood so is taken off what it is ahead, and at nothing it has the host's date again.

`later` skips only copies, as there is no way back. The vmm refuses a machine that it does not know to be a copy,
unless the order says `own_risk`.

## The order to skip

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/sequence-dark.svg">
  <img src="diagrams/sequence.svg" width="960" alt="One order goes from later through vx, control and worker to the vmm, whose thread virtax-skip repeats hops and sends a word back each second.">
</picture>

The order is one gRPC call, `later.Later/Skip`. virtax takes it for a call to a service in the machine and passes it on
unread; the patched vmm answers it itself. Its messages are in `later.proto`, in
[patch 5](../patches/0005-Take-the-order-to-skip-as-a-call-to-a-guest-service-.patch).

| SkipRequest | |
|---|---|
| `span_ns` | how far to go; 0 only asks whether a trip is under way, and gets one answer, `GOING` or `IDLE` |
| `stride_ns` | 0: from timer to timer. Or steps of 10 ms to 400 s, past timers, which then go off late |
| `within_ms` | how long the trip may take; 0 stands for half an hour |
| `own_risk` | takes a machine that is not known to be a copy |
| `fault` | a fault for the trip to have; refused unless root allows it on the host |

The answers are a stream of `Skipping`: about one a second with `GOING`, and a last one that says how it ended.

| End | |
|---|---|
| `THERE` | the time is reached |
| `OUT_OF_TIME` | it took longer than `within_ms` |
| `NO_PROGRESS` | the machine all but sleeps, and yet cannot be moved on |
| `NO_TIMER` | nothing in the machine would ever wake it |
| `STOPPED` | called off, or it could not go on; the machine is whole |
| `OFF` | the machine powered itself off on the way |
| `BROKEN` | the clocks were moved in part, or the machine crashed on the way: it is stopped for good |

The trip ends when nobody reads the answers any more. So Ctrl-C in `later` ends it too.

## The parts

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/component-architecture-dark.svg">
  <img src="diagrams/component-architecture.svg" width="960" alt="Above, the parts of later: search, trips, copies, vx. Below, the modules of virtax-vmm that the six patches add or change.">
</picture>

To read the code, begin with `skip/rules.rs` in [patch 3](../patches/0003-Skip-a-running-machine-s-idle-time.patch), which
decides all of it and knows nothing of KVM. Then `skip/mod.rs`, which carries it out. [patches/README.md](../patches/README.md)
says what each patch is for.

## How a claim is proved

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/data-flow-dark.svg">
  <img src="diagrams/data-flow.svg" width="960" alt="A round makes right copies and copies with a planted fault. The judge holds the report against fixed limits, the row is kept, and the table is written from the rows.">
</picture>

A check that cannot fail proves nothing. So each check in [prove/](../prove), except the one of speed, runs twice: once as
things are, and once with something spoilt, which it has to notice. [A table](../results/README.md) shows each. Half of
these faults are in the skipping itself: a hop that goes 20 ms too far, a clock left behind, a refusal by KVM half way.
The patched `virtax-vmm` that `./try` fetches can itself be ordered to have eight such faults, and refuses unless root
has made `/run/virtax/skip-faults`. The others are done to the machine, such as a deleted row. `later find` has to find
faults that come at a random second, which it is not told, and [those of HAProxy and FreeUnit](FINDINGS.md) at the
seconds that their sources give.

The watchers run inside the machine and know nothing of the skipping: the programs in [prove/guest](../prove/guest) set a
thousand timers, compare the TSC and five clocks of the kernel, read the disk, and write to Postgres.

[prove/bars.json](../prove/bars.json) holds the limits by which a round is right. Each group runs at GitHub, on a
machine that is made for it and at most two others. [results](../results) keeps the rounds, also those that failed, says
why they did, and shows the worst figures of all that had the present `virtax-vmm` and limits. While up to four copies
were skipped, the slowest 1% of the machine's own answers came at most 3.5 ms later.

## From patches to a server

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/deployment-dark.svg">
  <img src="diagrams/deployment.svg" width="960" alt="The patches are built and tested on GitHub, published as a release, and pinned by a lock file. ./try fetches it, compares the sums and puts it in place; ./try undo puts virtax's own back.">
</picture>

No push builds or publishes anything. A person starts the build, then the release, which takes that same build only if the
patches have not changed since. A push checks that the patches still fit each release that has a lock.

## Choices, and what they cost

| Choice | Instead of | Why | Cost |
|---|---|---|---|
| Move the guest's clocks from the vmm | a changed guest kernel, a preloaded library | works on a service that already runs, a static program too, as long as it is idle most of the time | a patched `virtax-vmm`, for each release |
| Only copies | the machine itself | there is no way back in time | room in the storage pool |
| Steps for days, exact at the end | exact all the way | an idle day takes seconds | timers on the way fire late, so steps only show where to look |
| A new copy for each look | one copy that is asked daily | a fault that is gone once somebody asks is found too | what builds up with requests is not found |
| Orders as a call to a guest service | a socket or a port of its own | control and worker stay as they are | a service of a machine's own named `later` is not reached |
