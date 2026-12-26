<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/banner-dark.svg">
  <img src="docs/diagrams/banner.svg" width="960" alt="later: see your service fail weeks from now, in minutes. Copies of a machine go a day farther each time, until one stops answering 24 days, 20 hours and 31 minutes ahead.">
</picture>

[![tests on each push](https://img.shields.io/github/actions/workflow/status/duongnq2798/later/prove.yml?branch=main&event=push&label=tests)](https://github.com/duongnq2798/later/actions/workflows/prove.yml?query=branch%3Amain+event%3Apush)
[![virtax 0.1.17 to 0.1.21](https://img.shields.io/badge/virtax-0.1.17_to_0.1.21-8a5a00)](vmm)
[![planted faults that the checks noticed: 1,126 of 1,126](https://img.shields.io/badge/planted_faults_that_the_checks_noticed-1%2C126_of_1%2C126-1a7337)](results/README.md)
[![License: Apache 2.0, patches PolyForm Noncommercial](https://img.shields.io/badge/license-Apache_2.0_·_patches_PolyForm_NC-5b6472)](#license-and-credits)

**[Watch the film](https://duongnq2798.github.io/later/)** ·
[Try it](#getting-started) ·
[User guide](docs/USER_GUIDE.md) ·
[Architecture](docs/ARCHITECTURE.md) ·
[Proof](results/README.md)

</div>

## What is later?

Some faults show only after weeks: a counter that overflows, a timer that dies, a certificate that expires.
[virtax](https://github.com/boxd-sh/virtax) runs services in small virtual machines on your own server. `later` takes
copies of such a machine weeks ahead in minutes, and finds when its service begins to fail, to within a few seconds. The
machine itself keeps serving.

It is for whoever runs a service on virtax for longer than they can test it. It takes one command and a check: a line of
shell that asks the service whether it is well. The service and its kernel are not changed. One program of virtax is, and
`./try undo` puts virtax's own back.

<div align="center">
<a href="https://duongnq2798.github.io/later/"><img src="docs/film.jpg" width="760" alt="A still of the film, with a play button: in a terminal, later finds that HAProxy begins to fail between 24 days 20 h 31 min 25.1 s and 27.9 s ahead, in 3 of 3 tries. A note says that 2^31 ms is 24 days 20 h 31 min 23.6 s."></a>
<br><em>The film: 2 min 52 s, with sound and captions. A real run in one take, recorded on a GitHub runner.</em>
</div>

## The problem

Take a virtax machine made from Docker's official image of HAProxy 3.5.1, limited to 100 new sessions a second
(`rate-limit sessions`). Three visitors come, one after the other, and all get an answer. Then nobody comes for 24 days,
20 hours and 31 minutes, and from that second on it answers nobody: 2^31 ms have gone by, and a counter's age no longer
fits into a signed 32-bit number. [3.5.2 fails as well](results/trials.md#haproxy).

A test would have to wait 25 days to see that. Setting the date does not help: timers and uptime follow the monotonic
clock, which Linux lets nobody set.

## The solution

`later` forks the running machine and lets the copy live through those days without the waiting. An idle day takes two
to five seconds:

```console
$ ./later find haproxy --until 26d --ask 'for i in 1 2 3; do wget -T 2 -qO- 127.0.0.1:8080 || exit; sleep 0.7; done'
  ...
+24d: reached in 5 s; date inside 2027-01-17 00:14:39; passed
+25d: reached in 5 s; date inside 2027-01-18 00:14:39; FAILED: wget: download timed out
  ...
The check begins to fail between +24d20h31m24.6s and +24d20h31m27.4s, in 3 of 3 tries:
  passed at +24d20h31m24.6s: uptime 2147487.90 s, date inside 2027-01-17T20:46:02Z
  failed at +24d20h31m27.4s: uptime 2147490.60 s, date inside 2027-01-17T20:46:04Z: wget: download timed out
  ...
```

That took three and a half minutes, and [here is all that it printed](results/examples.txt).

| | Wait for it | Set the date | `later` |
|---|---|---|---|
| Uptime and timers move too | yes | no | yes |
| Works on a service that already runs | yes | yes | yes, on a copy of it |
| Time to look 26 days ahead | 26 days | seconds | minutes |

[libfaketime](https://github.com/wolfcw/libfaketime) and Linux's time namespaces can move a program's monotonic clock too,
but only if they are there when it starts. `later` takes a service that already runs, with the state that it has.

### What it has found

We suspected the first two from their source. `later` showed that the published images do fail, and when:

- **HAProxy 3.5.1** with `rate-limit sessions` stops answering once nobody has come for 24.9 days, if its last visitors
  came in two consecutive seconds. Parts of this were known, and a change has been proposed.
- **FreeUnit 1.37.3**, which continues NGINX Unit, stops answering from day 42.7 to day 49.7 of its machine's uptime, if
  it has no spare process and an `idle_timeout` of a week. We found no report of that, and [made
  one](https://github.com/freeunitorg/freeunit/issues/1220). On 25 December 2026 [a
  fix](https://github.com/freeunitorg/freeunit/pull/1238) went into its master, not yet into a release.
- **Vault 2.2** ends a login after 32 days, as documented, even if it is renewed. What `later` finds need not be a bug.

[What was found](docs/FINDINGS.md) says why HAProxy and FreeUnit fail, and what was known before. Twenty stock services,
nginx, Postgres and Redis among them, were also sent 50 days ahead: nineteen got there and did their work, and MySQL 9
wakes too often to be skipped.

### What is new

Taking a copy of a machine that already serves weeks ahead, with KVM and the guest's kernel as they were, and finding when
it begins to fail. We know of nothing else that does this. Jumping an idle machine's clock to its next timer is older: QEMU
does it without KVM, and [Trigger.dev](https://trigger.dev/blog/deterministic-firecracker-vms) and [Rewind
VM](https://rewindvm.dev) do it to replay machines. [More on earlier work](docs/FINDINGS.md#what-was-there-before).

All of this was made during the virtax holiday hackathon, from 22 December 2026 on.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/user-flow-dark.svg">
  <img src="docs/diagrams/user-flow.svg" width="960" alt="How later find works: take a point of the running machine, look at each day with a new copy, halve the day that fails, go through the last two hours exactly, and try the end twice more.">
</picture>

*The run from above; most looks of step 4 are left out. Each dot is a copy that was asked once.*

1. **Take a point.** virtax captures the memory and the disk of your machine while it runs. A first copy is asked whether
   all is well today.
2. **Look at each day.** Each new copy goes on from just before the last look that passed, a day farther, and is asked once,
   on arrival. So nobody has asked it before. It goes in steps of up to 400 s: timers on the way go off late, and this
   only shows where to look.
3. **Halve the day that fails**, until at most two hours are left.
4. **Go through these exactly**, from one timer to the next, and halve on.
5. **Try the end twice more.** You get the seconds in which it begins to fail, and a point from just before them.

And how does a day pass in five seconds? An idle machine does nothing until its next timer goes off, so that wait can be
left out. virtax runs each machine in a process of its own, `virtax-vmm`. The patched one holds the machine's processors for
a moment and moves all its clocks ahead together: the processor's own time counter (TSC), the armed timers, and KVM's clock.
Then it lets go. We call that a hop:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/hop-dark.svg">
  <img src="docs/diagrams/hop.svg" width="960" alt="One hop: asleep, hold, look again, move, let go. The guest does the same work, without the waiting between.">
</picture>

*One hop. A machine of one processor is held for [0.07 ms in the median](results/trials.md#how-long-the-processors-are-held).
[docs/hop.md](docs/hop.md) goes through what can come during a hop, why it is not lost, and which of it no check covers.*

## Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/system-architecture-dark.svg">
  <img src="docs/diagrams/system-architecture.svg" width="960" alt="later runs vx, which talks to virtax-control and virtax-worker. Your machine runs on virtax's own vmm. Copies of it run on the patched one, which takes the order and skips.">
</picture>

*Only the yellow parts are ours. The order to skip travels like any call to a guest service, and the patched vmm answers
it before it would reach the guest. Machines that already ran stay on the program they were started with.*

Four more pictures, each behind its line:

<details><summary><b>Components</b>: what the code is made of</summary>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/component-architecture-dark.svg">
  <img src="docs/diagrams/component-architecture.svg" width="960" alt="Above, the parts of later: search, trips, copies, vx. Below, the modules of virtax-vmm that the six patches add or change.">
</picture>

*Above, the command. Below, what the six patches add to `virtax-vmm` or change in it. `skip/rules.rs` decides everything
and knows nothing of KVM: begin there.*

</details>

<details><summary><b>Sequence</b>: one order to skip, from start to end</summary>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/sequence-dark.svg">
  <img src="docs/diagrams/sequence.svg" width="960" alt="One order goes from later through vx, control and worker to the vmm, whose thread virtax-skip repeats hops and sends a word back each second.">
</picture>

*virtax passes the order on unread. The patched vmm answers it, hops until the time is reached, and says each second how
far it is.*

</details>

<details><summary><b>Data flow</b>: how a claim is proved</summary>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/data-flow-dark.svg">
  <img src="docs/diagrams/data-flow.svg" width="960" alt="A round makes right copies and copies with a planted fault. The judge holds the report against fixed limits, the row is kept, and the table is written from the rows.">
</picture>

*The watcher that has to find all in order also has to notice each planted fault. No figure in the table is typed by hand.*

</details>

<details><summary><b>Deployment</b>: from the patches to your server, and back</summary>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/deployment-dark.svg">
  <img src="docs/diagrams/deployment.svg" width="960" alt="The patches are built and tested on GitHub, published as a release, and pinned by a lock file. ./try fetches it, compares the sums and puts it in place; ./try undo puts virtax's own back.">
</picture>

*GitHub builds and tests the program. `./try` compares its sums and puts it in place, and `./try undo` puts virtax's own back.*

</details>

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) goes through each of them, and says what each choice costs.

## Key features

| What | Why | What you get |
|---|---|---|
| **`later find`** looks at each day, halves the one that fails, and tries the end twice more | A fault in five weeks is no use without its moment | The seconds in which it begins, and a point from just before it |
| **`later fork`** takes copies to the times that you name | Some dates are known: a certificate's end, 2^31 ms | An answer for each date, and forks that you can look into |
| **Only copies are skipped** | A skipped machine cannot be taken back to today | The original serves on, in the same process |
| **Guest, kernel and KVM unchanged** | A changed service proves little about yours | No agent and no rebuild: what is tested is what runs |
| **A verdict that can say “cannot tell”** | A false “all is well” is worse than none | Exit code 3 for what is not proved, never shown as a 0 |
| **Exactly, or in steps of 400 s** | Days have to be fast, and the end has to be right | Steps show where to look; from timer to timer, no timer is early or lost |

## Technology

| Part | Why this one |
|---|---|
| [virtax](https://github.com/boxd-sh/virtax) microVMs | They can be captured and copied while they run, memory and disk |
| KVM on x86-64 | Lets the host move a guest's TSC, timers and clock by calls that it already has |
| Rust, six patches to `virtax-vmm` | The language of the program that they change; nothing else of virtax is touched |
| Python 3, one file | `later` needs no packages, only virtax's command `vx` and the patched `virtax-vmm` on the server |
| C, in `prove/guest` | Watchers inside the machine that compare clocks and timers without a runtime in the way |
| GitHub Actions | A fresh machine for one to three groups of checks, and a public log of each |

## Getting started

**You need** an x86-64 server with KVM, Linux 6.17 or later, the TSC as its clock, `curl`, Python 3.11 or later, and
`sudo`: for `--install` without a password, else after a `sudo -v`. It is one of these:

- a server with virtax 0.1.17 to 0.1.21 and one worker, where `vx` works;
- an empty Ubuntu 26.04 with an ssh server.

An empty server needs 7 GiB of free disk for `./try --install`, and about 7 more for the search below. One that has virtax
needs 24 GiB free, or on a disk of more than 1,000 GiB 2% of it and 4 GiB, and 4 GiB in virtax's storage pool above its
reserve.

Take a server for tests: until `./try undo`, each machine that virtax starts or wakes there runs on the patched program.
Those that already run are left alone.

```sh
git clone https://github.com/duongnq2798/later && cd later
./try            # on a server that has virtax
./try --install  # on an empty one: runs virtax's own installer first
```

`./try` takes about three minutes, one more with `--install`. It says what it will change and goes on without asking, or
refuses in one sentence. It ends with `PASS` or `FAILED`. On the way it

1. finds a real fault: Node 10.8.0, whose [timers stop after 2^31 ms](https://github.com/nodejs/node/issues/22149), has to
   fail at 24d21h12m, and Node 10.9.0, where that is fixed, has to pass;
2. skips a machine whose clocks are watched from inside, once as it should be and once with each of four planted faults,
   and says whether the watcher noticed them.

No such server at hand? [Here it ran on five of GitHub's](https://github.com/duongnq2798/later/actions/runs/51957983590), one
for each release from 0.1.17 to 0.1.21. None of them had virtax before.

`./try` leaves two machines running, `node-10.9.0` and `node-10.8.0`. Find the fault of the second, then look at a machine
of your own: MACHINE is its name or its id. What follows `--ask` runs inside each copy, so it can use only what is in the
image, and it passes when it ends with 0.

```sh
. ~/later-virtax/env      # only after --install

# When do the timers of Node 10.8.0 stop? It then still answers, but no longer with "ok". Two minutes.
./later find node-10.8.0 --until 26d --ask '[ "$(wget -T 2 -qO- 127.0.0.1:8080)" = ok ]'

./later find MACHINE --until 26d --ask 'wget -T 2 -qO- 127.0.0.1:8080'      # when does it begin to fail?
./later fork MACHINE --to 7d,30d --ask 'wget -T 2 -qO- 127.0.0.1:8080'      # is it well on these days?
./later rm MACHINE        # remove all that later made from it
```

`prove/examples haproxy` makes the HAProxy machine from above, finds its fault in some five minutes, and removes the machine
again. `./try undo` puts everything back, except what `--install` installed; run `later rm` for your own machines first.
`./try --build` builds the patched program on your server and fetches none; [this is what it
needs](docs/DEVELOPMENT.md#build-the-patched-virtax-vmm).

**Environment:** `vx` takes `VIRTAX_API` and `VIRTAX_API_KEY`, and `later` reaches virtax by `vx`. `./try --install` writes
both to `~/later-virtax/env`. Nothing else has to be set. The [user guide](docs/USER_GUIDE.md) has all commands, what
`./try` changes on your server, and what the answers mean.

## Project structure

```text
later              the command: one file of Python 3
try                puts the patched virtax-vmm in place, shows that it works, takes it back
patches/           six patches to virtax-vmm; begin with 0003, skip/rules.rs
vmm/               which build ./try fetches for each release of virtax, and its sums
prove/             the checks, the faults that they have to notice, and the limits
results/           the rows of all rounds that left any, also of those that failed
tests/             tests that need no virtax
tools/             build, pack, and the makers of the table and of these pictures
docs/              user guide, architecture, development, findings, and why a hop loses nothing
```

## Integrations

- **Scripts and CI:** the exit code is the verdict: 0 passed, 1 failed, 2 refused, 3 cannot be told. What is refused says
  why on standard error. With `--json`, `later find` prints one object, here [for Node
  10.8.0](https://github.com/duongnq2798/later/actions/runs/51819436936) and shortened. The
  [guide](docs/USER_GUIDE.md#for-scripts) has all of it, and an example for CI.

  ```json
  {"verdict": "failed", "failed_of_3": 3, "until": "26d", "every": "1d",
   "passed_at": {"ahead": "24d20h28m59.6s", "uptime_s": 2147487.78, "date_inside": "2027-01-19T13:41:27Z"},
   "failed_at": {"ahead": "24d20h29m0.4s", "uptime_s": 2147488.49, "date_inside": "2027-01-19T13:41:27Z"}}
  ```

- **virtax:** everything goes through its own command `vx`, which signs in with `VIRTAX_API_KEY`; `later` has no key of its
  own. The vmm takes one gRPC call, `later.Later/Skip`, by `vx machine call`. [Its
  messages](docs/ARCHITECTURE.md#the-order-to-skip) are described with the architecture.

## Security and reliability

What is there today:

- **Checksums.** `./try` compares the archive and the program in it with the sums in [vmm/](vmm) before it uses them.
- **Originals are refused.** The vmm skips no machine that it does not know to be a copy, unless the order says
  `own_risk`. `later` skips only copies that it made, and says `own_risk` only for one without a network card, which the vmm
  cannot tell from an original.
- **Copies are cut off.** They get no way out of their network. One is left: where the cluster has host services, a copy
  still reaches them, and `later` says so.
- **No half-moved machine.** If a move fails half way, the copy is ended and can never be saved or run again.
- **Checks that can fail.** Each check in [prove/](prove), except the one of speed, also runs with something spoilt, and
  has to notice it.

A round is one run of a group of checks. 500 count: those made with the present `virtax-vmm` and judged by the present
limits. 496 of them were right. Of the other four, one was measured wrongly, two found virtax's storage pool full, and in
one a disk did not answer for 10 s. 169 more are kept but do not count, as the limits or the `virtax-vmm` have changed
since; 53 of those were not right. [The results](results/README.md) say why.

| In the 500 rounds; copies with a planted fault are only in the last line | |
|---|---|
| timers lost or early, times that a clock went back | 0 |
| rows lost of those that Postgres had called committed, at least 7,140 in a round | 0 |
| requests that a machine did not answer while up to four copies of it were skipped | 0 |
| rounds in which `later find` named wrong seconds for HAProxy or FreeUnit | 0 of 17 |
| planted faults that were noticed, of 29 kinds | 1,126 of 1,126 |

**What to know before you use it:**

- It has run only on GitHub's runners so far, which are virtual machines themselves, and not yet on a dedicated server.
- To find a fault 26 days ahead takes about 7 GiB of virtax's storage pool for a machine of 256 MiB. `later` looks for room
  before each point, because a full pool makes every machine wait.
- Taking the copy is not free. The original's slowest answer took up to 159 ms then, as with virtax's own `virtax-vmm`. The
  copy has another address, and its connections to others are lost.
- Whoever can call the cluster's API can skip any machine on the patched `virtax-vmm`, by `own_risk` an original too.
- Days ahead go in steps, with timers late. A fault that builds up a little at each tick needs `--exactly`. One that
  builds up with each request is not found, as each copy is asked once.
- A copy that is busy by itself is not skipped, and one that wakes all the time, as MySQL 9 does, goes slowly or not at
  all. Visitors do not count: they stay with the original.
- One worker, x86-64, virtax's own guest kernel.

[All limits](docs/USER_GUIDE.md#limits) are in the user guide.

## Roadmap

**Done**

- [x] `find`, `fork`, `skip`, `rm`, and a verdict that separates “failed” from “cannot tell”
- [x] Builds for virtax 0.1.17 to 0.1.21, with checksums
- [x] `./try` and `./try undo` on a server with virtax and on an empty one
- [x] Twenty stock services sent 50 days ahead

**In progress**

- [ ] The next release of virtax: the patches are fitted to its source and tested [on a
  branch](https://github.com/duongnq2798/later/tree/wip-0122), and wait for it to come out

**Planned**

- [ ] Rounds on a dedicated server
- [ ] Asking a copy on the way, to find what builds up with each request
- [ ] Clusters of more than one worker

## Contributing

Issues and pull requests are welcome. The tests need Linux, but no virtax and no KVM:

```sh
python3 -m unittest discover -s tests
```

[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) says how to build the patches, add a check, and what each push is checked by.

## License and credits

`later` is made by [duongnq2798](https://github.com/duongnq2798), and its code is under the [Apache License
2.0](LICENSE). The six [patches](patches), and the `virtax-vmm` built from them, change a program of boxd's and are
under virtax's own terms, the [PolyForm Noncommercial License with its Small Company Exception](patches/LICENSE): free
for noncommercial use, and for companies of fewer than 25 people with less than 10 million USD of revenue in the last
tax year. Any other company may evaluate them for 30 days, not in production; more than that needs [a license from
virtax's makers](https://virtax.dev/register).

The film is made
with Remotion. Its voice is [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M), an open model, and its music is by
ElevenLabs.
