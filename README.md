# later

Some faults show only after weeks: a counter that overflows, a timer that dies, a certificate that expires. `later`
takes copies of a running [virtax](https://github.com/boxd-sh/virtax) machine weeks ahead in minutes, and finds when
its service begins to fail, to within a few seconds. The machine itself keeps serving.

**[A film of it](https://duongnq2798.github.io/later/)**, 2:37, without sound: both faults below are found in it.

Whenever a copy is idle, a patched `virtax-vmm` moves its TSC, its armed timers and KVM's clock forward together. KVM,
the guest's kernel and the service are unchanged. A day of an idle service takes two to five seconds. Setting the date
would not do: timers and uptime follow the monotonic clock, which Linux lets nobody set.

Two faults that it shows in current programs:

- **HAProxy 3.5.1** with `rate-limit sessions` stops answering once nobody has come for 24.9 days, if its last visitors
  came in two consecutive seconds.
- **FreeUnit 1.37.3**, which continues NGINX Unit, stops answering from day 42.7 to day 49.7 of its machine's uptime,
  if it has no spare process and an `idle_timeout` of a week. We found no report of that, and [made
  one](https://github.com/freeunitorg/freeunit/issues/1220).

This is Docker's official image of HAProxy, just started and limited to 100 new sessions a second. Three visitors have
come, one after the other. What if nobody comes for 26 days? The check is three more visits:

```
$ ./later find haproxy --until 26d --ask 'for i in 1 2 3; do wget -T 2 -qO- 127.0.0.1:8080 || exit; sleep 0.7; done'
  ...
+1d: reached in 5 s; date inside 2026-12-25 00:14:39; passed
  ...
+24d: reached in 5 s; date inside 2027-01-17 00:14:39; passed
+25d: reached in 5 s; date inside 2027-01-18 00:14:39; FAILED: wget: download timed out
  ...
The check begins to fail between +24d20h31m24.6s and +24d20h31m27.4s, in 3 of 3 tries:
  passed at +24d20h31m24.6s: uptime 2147487.90 s, date inside 2027-01-17T20:46:02Z
  failed at +24d20h31m27.4s: uptime 2147490.60 s, date inside 2027-01-17T20:46:04Z: wget: download timed out
  ...
FAILED: wget: download timed out; a copy that was asked 15 s before that passed there, so it may be that this shows only
when nobody asks for long; ...
```

That took three and a half minutes. The search by days goes in steps, which can fire timers up to 400 s late, so it
only shows where to look. The last two hours went exactly, from timer to timer. `later` keeps a point from before the
fault, and prints the commands that make a machine from it.

2^31 ms are 24 days, 20 hours, 31 minutes and 23.6 s. HAProxy reads as a signed 32-bit number how long ago the second of
a counter ended, so an older one looks new again: 24.6 s in place of 23.6 s, counted from when that second began. The
last visitors then count as millions in a second, and whoever comes waits in vain, for 25 days more. Parts of this were
known. [In 2022](https://github.com/haproxy/haproxy/issues/1701#issuecomment-1136884207) one of HAProxy's developers
explained why its statistics show a wrong rate when nothing has changed it for 24.8 days, even if it was read all the
time. [In 2024](https://github.com/haproxy/haproxy/issues/2704#issuecomment-2342894851) a user wrote that a rule which
rejects by a frontend's rate always rejects after 24.8 days. On 14 December 2026 [a change was
proposed](https://www.mail-archive.com/haproxy@formilux.org/msg47915.html), for the rates of a stick table. No release
had it by 24 December: [3.5.2 fails as well](results/trials.md#haproxy). We have found no report that `rate-limit
sessions` alone stops a whole frontend.

FreeUnit takes each process that it starts in those days for one that was idle all week, and ends it. Now and then one
still answers first, so a single request is a weak check. Its master of 24 December has the same comparison, but starts
the next process then, over and over: [of 600 requests in those days](results/trials.md#freeunits-master) 119 got no
answer within 5 s.

We suspected both from how their sources compare two times, and `later` showed when it happens.
[prove/real](prove/real) has it find them, and pass the same programs with that one place mended.
[prove/without](prove/without) shows both without virtax and without `later`.

What fails need not be a bug. By Vault's defaults a login to Vault 2.2 ends [32
days](https://developer.hashicorp.com/vault/docs/concepts/tokens) after it was made, even if it is renewed on the way.
`later find vault --until 40d --every 5d --ask 'vault token lookup'` found the two seconds in which that happens, in
nine minutes. [prove/examples](prove/examples) makes these machines, and [here is what it
printed](results/examples.txt).

## What is new

All of this was made during the virtax holiday hackathon, from 22 December 2026 on. virtax itself is boxd's, and is
changed only by the six [patches](patches).

New: taking a copy of an already serving machine weeks ahead, with KVM and the guest's kernel as they were, and
finding when it begins to fail, to within a few seconds. A search through saved states of a machine finds what has
already happened to it. `later` looks at days that nobody has lived through, while the machine is well. Jumping an
idle machine's clock to its next timer is not new:

- QEMU does it without KVM (`-icount sleep=off`), and User Mode Linux by `time-travel`.
- [Trigger.dev](https://trigger.dev/blog/deterministic-firecracker-vms) does it to replay Firecracker machines from a
  seed, with patches to Firecracker, KVM and the guest's kernel. [Rewind VM](https://rewindvm.dev) does it on unchanged
  KVM, with a patched guest kernel, and forks the runs that it has recorded. Both make a run repeatable, which `later`
  does not.
- [libfaketime](https://github.com/wolfcw/libfaketime) gives a program another time, and was used to show the fault of
  Node 10.8.0 that `./try` uses first. It has to be there when the program starts, and does nothing for a static one. A
  time namespace of Linux gives another monotonic clock to new processes, but not to one that already runs.

## Try it

You need an x86-64 server with KVM, Linux 6.17 or later, and the TSC as its clock. It has virtax 0.1.17, 0.1.18 or
0.1.19, or is an empty Ubuntu 26.04 with an ssh server:

```
git clone https://github.com/duongnq2798/later && cd later
./try            # on a server that has virtax
./try --install  # on an empty one: runs virtax's own installer first
./try --build    # builds the patched virtax-vmm there and fetches none; also for another release that the patches fit
./try undo       # takes it back, but for what --install put there
```

It takes about three minutes, one more with `--install`, and some seven more with `--build`. It first says what it will
change, or refuses in one sentence. Then it

1. forks a small service to 24d21h12m: on Node 10.8.0, whose timers stop for good after 2^31 ms, as was met [when a
   service had run for a month](https://github.com/nodejs/node/issues/22149), and on 10.9.0, where that is fixed;
2. skips the time of a machine whose clocks are watched from inside, once as it should be and once with each of four
   planted faults, and says whether the watcher found them.

Afterwards `prove/examples haproxy` makes the HAProxy machine from above and has `later find` look for its fault, in
some five minutes. To use `later` yourself after `--install`, run `. ~/later-virtax/env` first.

What it changes: it fetches a `virtax-vmm` that GitHub Actions built from these patches, checks it against the sum in
[vmm/](vmm), puts it in the place of virtax's own, and starts two machines. `--install` also puts virtax there, with
packages and a kernel module, and starts the ssh server, which has to be installed (`apt install openssh-server`): all
of that stays. It adds a key to `~/.ssh/authorized_keys`, which `./try undo` takes away.

Machines that are already running are left alone, in the same process and program. Start none in the moment in which
`./try` or `./try undo` changes the file: virtax could give it a process that is about to be ended, and would start it
again some seconds later. One that virtax starts, wakes or restarts from then on runs on the patched `virtax-vmm`,
until it is stopped and started again after `./try undo`. Run `./try undo` before the next `virtax-install up`, which
otherwise finds a file that is not its own, and refuses while machines run.

## How time is skipped

A machine is idle when all its processors sleep, no interrupt is on its way to them, its disks owe it no answer and no
timer is due. Nothing happens in it until its next timer goes off, unless something comes from outside, such as a
packet. That is not lost, but it comes after the time that was skipped, so a wait for it can [time
out](docs/hop.md#what-it-does-not-claim). The patched `virtax-vmm` holds all processors in that moment, checks all of
this again, moves the clocks and timers ahead, and lets them go. A machine of one processor is held for [0.07 ms in the
median, 0.11 ms in 99 of 100 hops and 1.12 ms at the longest](results/trials.md#how-long-the-processors-are-held). In
KVM's words:

- **Asleep?** `blocking` in each vCPU's statistics (`KVM_GET_STATS_FD`) says so, without an exit of the guest. Halt
  polling is off meanwhile.
- **Held.** The thread of each vCPU is kicked out of `KVM_RUN`, and the vCPU is checked again: halted, nothing in its
  APIC's IRR, no NMI, and no open request in a disk's queue.
- **Moved.** The TSC goes ahead by `KVM_VCPU_TSC_OFFSET`, then the timer is armed again by `IA32_TSC_DEADLINE`, and
  KVM's clock is set by `KVM_SET_CLOCK`: always reckoned from one and the same first reading, and read back, so that no
  error adds up.
- **Not taken for a hang.** After a long step `KVM_KVMCLOCK_CTRL` tells the guest's kernel that its host had stopped
  it.

To read the code, begin with `skip/rules.rs` in [patch 3](patches/0003-Skip-a-running-machine-s-idle-time.patch), which
decides all of it and knows nothing of KVM. [docs/hop.md](docs/hop.md) goes through what can come during a hop, such as
a wake-up between "asleep" and "held", says why it is not lost, and which of it no check covers. Time is skipped in two
ways:

- **Exactly** is from timer to timer, some ten in a second of an idle service. None goes off early, and none is passed
  over. Idle Postgres and Node went at least 447 times as fast as real time.
- **In steps** is for days, and takes two to five seconds for each day of an idle service. A step is 400 s at most,
  as the guest's kernel can go some 440 s without a look at its clock. Timers that are passed go off late.

A skipped machine keeps its own time. virtax sets a machine's date to the host's whenever it comes back from a pause, a
sleep or a capture, but no longer does so for one that was skipped.

`later` skips only copies, as there is no way back. The vmm refuses a machine that it does not know to be a copy,
unless the order says `own_risk`. The order goes to the vmm like any call to a guest service, by `vx machine call`. No
other program of virtax is touched.

## Use it

```
later find MACHINE --until TIME --ask CMD            finds when the check begins to fail, by copies, each a day farther
later fork MACHINE --to TIME[,TIME...] [--ask CMD]   forks it, takes a fork to each time, and asks the check there
later skip FORK --for TIME [--steps 400s]            takes a fork further ahead
later rm MACHINE                                     removes all that later made from it: until then its forks run on
```

`later` is one file of Python 3 that needs only the standard library, and does everything by `vx`. It needs the patched
`virtax-vmm`, which is in place from `./try` to `./try undo`. A TIME is at most 60 days.

`later fork` goes in steps of 400 s, except for the last two hours before each time. With `--exactly` it goes from
timer to timer all the way, and so does `later find`.

The check is a command for `sh` in the fork, and passes when it ends with 0 within 30 s (`--ask-within`). It is also
asked before any time is skipped, by `later fork` in each fork and by `later find` in its first copy: what fails there
fails for being a copy, and not for its age.

`later find` goes ahead a day at a time (`--every`), or a day and a half when it looks 60 days ahead. Each time it makes
a new copy from the last good point and asks it once, on arrival. So nobody has asked since day 0, and a fault that is
gone as soon as somebody asks is found too: `later` then says that it may show only when nobody asks for long. The day
in which the check fails is halved, in steps down to two hours and then exactly, until the last check that passed and
the first that failed begin about a second apart. The time that the failing one took is added to what `later` names:
above, `wget` waited 2 s. Then, twice more, one copy has to pass 3 s before that stretch and another to fail at its end.

If the fault is at most three days ahead, these last copies go exactly all the way from day 0. Farther ahead they go
exactly only from the last good point, and `later` says that timers which were late before may have a part in what it
found. A check that fails after steps and passes exactly proves nothing: `later` then goes on exactly, up to three days
ahead, and ends with 3 if all is well there. A fault that has passed again by the time the check is asked is not seen.

The exit code is the verdict: 0 passed, 1 failed, 2 refused, and 3 that it cannot be told, which is never shown as a 0.
`later --help` says more.

## Fifty days on

Counters of milliseconds overflow after 2^31 ms (24.9 days) or 2^32 ms (49.7 days). `later find --until 50d` looks past
both. Twenty services, as their images are, were sent 25 and then 50 days ahead on each of the three releases, in steps
except for the last two hours of each half. Nineteen got there and do their work, and in none did the kernel complain
on the way:

| | until day 50 |
|---|---|
| nginx 1, Apache httpd 2, HAProxy LTS (without `rate-limit sessions`), Caddy 2, Traefik 3, registry 3, Node 24, Redis 8, Valkey 9, Postgres 18, MariaDB 12, memcached 1 | 1 to 4 minutes |
| NATS 2, RabbitMQ 4 | 3 to 6 minutes |
| MongoDB 8, Gitea 28, Prometheus 3, Vault 2.2 | 7 to 14 minutes |
| Consul 2.1 | 24 to 42 minutes |
| MySQL 9 | `later fork` says that it cannot get there: it wakes up all the time |

Services that store data had to write one more item and still have all earlier ones; the others had to do their usual
work. Each question fails where its service is not started. Caddy has renewed its 12-hour certificate by then.
[prove/stock](prove/stock) says how each is started and asked. Only a service's first process is watched: one that
restarts a part of itself and goes on would pass. Node 10.8.0 went beside them, and its fault was found each time.

virtax's own control node goes there too. [prove/itself](prove/itself) runs one alone in a machine, a cluster of one
that has issued a certificate for 30 days. `later find --until 50d --every 5d` says in some three minutes that all is
well: the node still takes and keeps what it is given, and has renewed the certificate twice. A second one has lost the
issuer from its configuration. `later` names the second in which its certificate ends. [Twenty days
after](results/trials.md#virtaxs-control-node-whose-issuer-is-gone) virtax still calls it issued, though it adds that
the configuration has no such issuer.

## How it is proved

A check that cannot fail proves nothing. So each check in [prove/](prove), except the one of speed, runs twice: once as
things are, and once with something spoilt, which it has to notice. [A table](results/README.md) shows each. Half of
these faults are in the skipping itself: a hop that goes 20 ms too far, a clock left behind, a refusal by KVM half way.
The patched `virtax-vmm` that `./try` fetches can itself be ordered to have eight such faults, and refuses unless root
has made `/run/virtax/skip-faults`. The others are done to the machine, such as a deleted row. `later find` has to find
faults that come at a random second, which it is not told, and the two faults from above at the seconds that their
sources give.

In all rounds that count, where no fault was planted but in the last line:

| | |
|---|---|
| timers lost or early, times that a clock went back | 0 |
| rows lost of those that Postgres had called committed, at least 7,160 in a round | 0 |
| requests that a machine did not answer while up to four copies of it were skipped | 0 |
| rounds in which `later find` named wrong seconds for HAProxy or FreeUnit | 0 of 12 |
| planted faults that were noticed | 605 of 605 |

The watchers run inside the machine and know nothing of the skipping: the programs in [prove/guest](prove/guest) set a
thousand timers, compare the TSC and five clocks of the kernel, read the disk, and write to Postgres.

[prove/bars.json](prove/bars.json) holds the limits by which a round is right. Each group runs at GitHub, on a machine
that is made for it and at most two others. [results](results) keeps the rounds, also those that failed, says why they
did, and shows the worst figures of all that had the present `virtax-vmm` and limits. Four of these were not right: one
for how it was measured, two because virtax's pool was full, and one because a disk did not answer for 10 s. While up to
four copies were skipped, the slowest 1% of the machine's own answers came at most 3.5 ms later.

## What it does not do

- **It has run only on GitHub's runners so far**, which are virtual machines themselves, and not yet on a dedicated
  server.
- **Days ahead go in steps, with timers late.** A fault that builds up a little at each tick, such as a slow leak, is
  not found that way, unless `--exactly` is given. HAProxy 2.4, 2.8 and 3.0 take a late timer for a changed clock, and
  pass day 25 in steps. [Taken there exactly](results/trials.md#haproxy), in some 48 minutes, they fail like 3.5.1.
  When all passes in steps, `later find` says that this can be so.
- **`later find` asks each copy once.** What builds up with each request is not found.
- **A machine that is busy is not skipped.** One that reads 4 MiB from its disk every 20 ms gets ahead 9 to 24 times
  as fast as real time, and one that computes gets ahead no faster than it would. What wakes up more often than every
  10 ms, as MySQL 9 does, keeps a machine from going in steps: `later find` and `later fork` end with 3, unless
  `--exactly` is given. A week then takes hours, where an idle service takes a quarter of an hour.
- **A fork stands alone.** It has another address, and the connections that its service held to others are lost. `later`
  counts these, and does not blame the time for a check that fails after. A fork has no way out but one: where the
  cluster has host services, it still reaches them, with a date that is weeks ahead. `later` says so where it is so.
- **It needs room in virtax's storage pool.** To find a fault in 26 days takes about 7 GiB for a machine of 256 MiB,
  and the point that is kept holds them until `later rm` removes it. When less of the pool is free than virtax keeps
  for new disks, every write waits, in every machine. So `later` looks before each point, and stops where the room may
  not do. virtax keeps 64 MiB for each point even if nothing was written
  ([virtax#1936](https://github.com/boxd-sh/virtax/issues/1936)).
- **One worker, x86-64, virtax's own guest kernel**, and no `put_away`. Machines of 2 and 4 processors were tried less
  than those of 1, as [results](results/README.md) shows, and of more not at all.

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
  timers were 1 to 6 ms late on one kind of Xeon, and at most 0.5% on the five others that were met.

</details>

The tests need no virtax: `python3 -m unittest discover -s tests`.

The patches, and the `virtax-vmm` built from them, are under virtax's own terms, the [PolyForm Noncommercial
License](patches/LICENSE). All else is under the [Apache License 2.0](LICENSE).
