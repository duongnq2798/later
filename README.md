<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/banner-dark.svg">
  <img src="docs/diagrams/banner.svg" width="960" alt="later: see your service fail weeks from now, in minutes. Copies of a machine go a day farther each time, until one stops answering 24 days, 20 hours and 31 minutes ahead.">
</picture>

[![prove](https://github.com/duongnq2798/later/actions/workflows/prove.yml/badge.svg?branch=main&event=push)](https://github.com/duongnq2798/later/actions/workflows/prove.yml?query=branch%3Amain+event%3Apush)
[![virtax 0.1.17 to 0.1.19](https://img.shields.io/badge/virtax-0.1.17_|_0.1.18_|_0.1.19-8a5a00)](vmm)
[![planted faults noticed: 605 of 605](https://img.shields.io/badge/planted_faults_noticed-605_of_605-1a7337)](results/README.md)
[![License: Apache 2.0, patches PolyForm Noncommercial](https://img.shields.io/badge/license-Apache_2.0_·_patches_PolyForm_NC-5b6472)](#license-and-credits)

**[Watch the film](https://duongnq2798.github.io/later/)** ·
[Try it](#getting-started) ·
[User guide](docs/USER_GUIDE.md) ·
[Architecture](docs/ARCHITECTURE.md) ·
[Proof](results/README.md)

</div>

## What is later?

Some faults show only after weeks: a counter that overflows, a timer that dies, a certificate that expires. `later`
takes copies of a running [virtax](https://github.com/boxd-sh/virtax) machine weeks ahead in minutes, and finds when its
service begins to fail, to within a few seconds. The machine itself keeps serving.

It is for whoever runs a service for longer than they test it. One command and a check are enough; neither the service
nor its kernel is changed.

## The problem

This is Docker's official image of HAProxy 3.5.1, limited to 100 new sessions a second (`rate-limit sessions`). It
passes every test. Then nobody comes for 24 days, 20 hours and 31 minutes, and from that second on it answers nobody:
2^31 ms have gone by, and a counter's age no longer fits into a signed 32-bit number.

A test would have to wait 25 days to see that. Setting the date does not help: timers and uptime follow the monotonic
clock, which Linux lets nobody set.

## The solution

`later` forks the running machine and lets the copy live through those days without the waiting. An idle day takes two
to five seconds:

```
$ ./later find haproxy --until 26d --ask 'for i in 1 2 3; do wget -T 2 -qO- 127.0.0.1:8080 || exit; sleep 0.7; done'
  ...
+24d: reached in 5 s; date inside 2027-01-17 00:14:39; passed
+25d: reached in 5 s; date inside 2027-01-18 00:14:39; FAILED: wget: download timed out
  ...
The check begins to fail between +24d20h31m24.6s and +24d20h31m27.4s, in 3 of 3 tries:
  passed at +24d20h31m24.6s: uptime 2147487.90 s, date inside 2027-01-17T20:46:02Z
  failed at +24d20h31m27.4s: uptime 2147490.60 s, date inside 2027-01-17T20:46:04Z: wget: download timed out
```

That took three and a half minutes ([all of what it printed](results/examples.txt)).

| | Wait for it | Set the date | `later` |
|---|---|---|---|
| Uptime and timers move too | yes | no | yes |
| Works on a service that already runs | yes | yes | yes, on a copy of it |
| Time to look 26 days ahead | 26 days | seconds | minutes |

### What it has found

- **HAProxy 3.5.1** with `rate-limit sessions` stops answering once nobody has come for 24.9 days, if its last visitors
  came in two consecutive seconds. Parts of this were known, and a change has been proposed.
- **FreeUnit 1.37.3**, which continues NGINX Unit, stops answering from day 42.7 to day 49.7 of its machine's uptime, if
  it has no spare process and an `idle_timeout` of a week. We found no report of that, and [made
  one](https://github.com/freeunitorg/freeunit/issues/1220).
- **Vault 2.2** ends a login after 32 days, as documented, even if it is renewed. What `later` finds need not be a bug.

[What was found](docs/FINDINGS.md) says why these two fail and what was known before. It also says which twenty services,
nginx, Postgres and Redis among them, were sent 50 days ahead: nineteen got there and do their work.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/user-flow-dark.svg">
  <img src="docs/diagrams/user-flow.svg" width="960" alt="How later find works: take a point of the running machine, look at each day with a new copy, halve the day that fails, go through the last two hours exactly, and try the end twice more.">
</picture>

*The run from above; a few looks of step 4 are left out. Each dot is a copy that was asked once.*

And how does a day pass in five seconds? An idle machine does nothing until its next timer goes off. The patched
`virtax-vmm` holds its processors for a moment, moves the TSC, the armed timers and KVM's clock ahead together, and lets
go:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/hop-dark.svg">
  <img src="docs/diagrams/hop.svg" width="960" alt="One hop: asleep, hold, look again, move, let go. The guest does the same work, without the waiting between.">
</picture>

*One hop. A machine of one processor is held for [0.07 ms in the median](results/trials.md#how-long-the-processors-are-held).
[docs/hop.md](docs/hop.md) goes through what can come during a hop, and why it is not lost.*

## Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/system-architecture-dark.svg">
  <img src="docs/diagrams/system-architecture.svg" width="960" alt="later runs vx, which talks to virtax-control and virtax-worker. Your machine runs on virtax's own vmm. Copies of it run on the patched one, which takes the order and skips.">
</picture>

*Only the yellow parts are ours. The order to skip travels like any call to a guest service, and the patched vmm answers
it before it would reach the guest. Machines that already ran stay on the program they were started with.*

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) has the rest: one order from start to end, the modules that the patches add,
how a claim is proved, and how the patched program gets to a server and away again.

## Key features

| What | Why | What you get |
|---|---|---|
| **`later find`** looks at each day, halves the one that fails, and tries the end twice more | A fault in five weeks is no use without its moment | The seconds in which it begins, and a point from just before it |
| **`later fork`** takes copies to the times that you name | Some dates are known: a certificate's end, 2^31 ms | An answer for each date, and forks that you can look into |
| **Only copies are skipped** | There is no way back from next month | The original serves on, in the same process |
| **Guest, kernel and KVM unchanged** | A changed service proves little about yours | No agent and no rebuild: what is tested is what runs |
| **A verdict that can say “cannot tell”** | A false “all is well” is worse than none | Exit code 3 for what is not proved, never shown as a 0 |
| **Exactly, or in steps of 400 s** | Days have to be fast, and the end has to be right | Steps show where to look; from timer to timer, no timer is early or lost |

## Technology

| Part | Why this one |
|---|---|
| [virtax](https://github.com/boxd-sh/virtax) microVMs | They can be captured and copied while they run, memory and disk |
| KVM on x86-64 | Lets the host move a guest's TSC, timers and clock by calls that it already has |
| Rust, six patches to `virtax-vmm` | The language of the program that they change; nothing else of virtax is touched |
| Python 3, one file, standard library | `later` runs wherever `vx` does, with nothing to install |
| C, in `prove/guest` | Watchers inside the machine that compare clocks and timers without a runtime in the way |
| GitHub Actions | A fresh machine for each round, and a public log of it |

## Getting started

**You need** an x86-64 server with KVM, Linux 6.17 or later, and the TSC as its clock. It has virtax 0.1.17, 0.1.18 or
0.1.19, or is an empty Ubuntu 26.04 with an ssh server.

```
git clone https://github.com/duongnq2798/later && cd later
./try            # on a server that has virtax
./try --install  # on an empty one: runs virtax's own installer first
```

`./try` takes about three minutes, one more with `--install`. It first says what it will change, or refuses in one
sentence. Then it

1. finds a real fault: Node 10.8.0, whose [timers stop after 2^31 ms](https://github.com/nodejs/node/issues/22149), has to
   fail at 24d21h12m, and Node 10.9.0, where that is fixed, has to pass;
2. skips a machine whose clocks are watched from inside, once as it should be and once with each of four planted faults,
   and says whether the watcher noticed them.

Then look for a fault of your own:

```
. ~/later-virtax/env                                                   # only after --install
./later find MACHINE --until 26d --ask 'wget -qO- 127.0.0.1:8080'      # when does it begin to fail?
./later fork MACHINE --to 7d,30d --ask 'wget -qO- 127.0.0.1:8080'      # is it well on these days?
./later rm MACHINE                                                     # remove all that later made from it
```

`prove/examples haproxy` makes the HAProxy machine from above and finds its fault, in some five minutes. `./try undo`
takes all back, but for what `--install` put there. `./try --build` builds the patched program on your server and
fetches none.

There is nothing to configure. `later` reads what `vx` reads, `VIRTAX_API` and `VIRTAX_API_KEY`; `./try --install` writes
both to `~/later-virtax/env`. The [user guide](docs/USER_GUIDE.md) has all commands, what `./try` changes on your server,
and what the answers mean.

## Project structure

```
later              the command: one file of Python 3
try                puts the patched virtax-vmm in place, shows that it works, takes it back
patches/           six patches to virtax-vmm; begin with 0003, skip/rules.rs
vmm/               which build ./try fetches for each release of virtax, and its sums
prove/             the checks, the faults that they have to notice, and the limits
results/           every round that was made, also those that failed
tests/             tests that need no virtax
tools/             build, pack, and the makers of the table and of these pictures
docs/              user guide, architecture, development, findings, and why a hop loses nothing
```

## Integrations

- **Scripts and CI:** the exit code is the verdict: 0 passed, 1 failed, 2 refused, 3 cannot be told. `--json` prints an
  object for programs.
- **virtax:** everything goes through its own command `vx`. The vmm takes one gRPC call, `later.Later/Skip`, by `vx machine
  call`; [its messages](docs/ARCHITECTURE.md#the-order-to-skip) are described with the architecture.

## Security and reliability

What is there today:

- **Checksums.** `./try` compares the archive and the program in it with the sums in [vmm/](vmm) before it uses them.
- **Originals are refused.** The vmm skips no machine that it does not know to be a copy, unless the order says
  `own_risk`. `later` never says so.
- **Copies are cut off.** They get no way out of their network. One is left: where the cluster has host services, a copy
  still reaches them, and `later` says so.
- **No half-moved machine.** If a move fails half way, the copy is ended and can never be saved or run again.
- **Checks that can fail.** Each check in [prove/](prove), except the one of speed, also runs with something spoilt, and
  has to notice it.

| In all rounds that count | |
|---|---|
| timers lost or early, times that a clock went back | 0 |
| rows lost of those that Postgres had called committed, at least 7,160 in a round | 0 |
| requests that a machine did not answer while up to four copies of it were skipped | 0 |
| rounds in which `later find` named wrong seconds for HAProxy or FreeUnit | 0 of 12 |
| planted faults that were noticed | 605 of 605 |

Four rounds were not right, and [results](results/README.md) says why.

**What to know before you use it:**

- It has run only on GitHub's runners so far, which are virtual machines themselves, and not yet on a dedicated server.
- Whoever can call the cluster's API can skip any machine on the patched `virtax-vmm`, by `own_risk` an original too.
- Days ahead go in steps, with timers late. A fault that builds up a little at each tick needs `--exactly`. One that
  builds up with each request is not found, as each copy is asked once.
- A machine that is busy is not skipped, and one that wakes all the time, as MySQL 9 does, goes slowly or not at all.
- One worker, x86-64, virtax's own guest kernel.

[All limits](docs/USER_GUIDE.md#limits) are in the user guide.

## Roadmap

**Done**

- [x] `find`, `fork`, `skip`, `rm`, and a verdict that separates “failed” from “cannot tell”
- [x] Builds for virtax 0.1.17, 0.1.18 and 0.1.19, with checksums
- [x] `./try` and `./try undo` on a server with virtax and on an empty one
- [x] Twenty stock services sent 50 days ahead

**In progress**

- [ ] The [report to FreeUnit](https://github.com/freeunitorg/freeunit/issues/1220): open, and waiting for an answer

**Planned**

- [ ] Rounds on a dedicated server
- [ ] Asking a copy on the way, to find what builds up with each request
- [ ] Clusters of more than one worker

## Contributing

Issues and pull requests are welcome. The tests need no virtax and no KVM:

```
python3 -m unittest discover -s tests
```

[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) says how to build the patches, add a check, and what each push is checked by.

## License and credits

All of this was made during the virtax holiday hackathon, from 22 December 2026 on. virtax itself is boxd's, and is changed
only by the six [patches](patches). The patches, and the `virtax-vmm` built from them, are under virtax's own terms, the
[PolyForm Noncommercial License](patches/LICENSE). All else is under the [Apache License 2.0](LICENSE).

Jumping an idle machine's clock to its next timer is not new: QEMU does it without KVM, and
[Trigger.dev](https://trigger.dev/blog/deterministic-firecracker-vms) and [Rewind VM](https://rewindvm.dev) do it to replay
machines. New is taking a copy of a machine that already serves weeks ahead, with KVM and the guest's kernel as they were,
and finding when it begins to fail. [More on earlier work](docs/FINDINGS.md#what-was-there-before).
