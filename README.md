# later

Some faults show only after weeks: a clock counter that overflows, a timer that dies, a certificate that runs out.
`later` forks a [virtax](https://github.com/boxd-sh/virtax) machine that is serving, takes the forks weeks ahead, a day
of an idle one in two seconds, and asks each of them there whether all is well. The machine itself serves on. When
something fails, `later` finds the second in which it begins to.

Whenever a fork only waits, a patched `virtax-vmm` moves its TSC, its armed timers and KVM's clock on together. KVM, the
guest's kernel and the service are as they were. Setting the date would not do: timers and uptime go by the monotonic
clock, which Linux lets nobody set.

HAProxy has such a fault now. This is its makers' image of this month, told to let in no more than 100 new sessions a
second. It has just begun, and three visitors have come to it, one after the other. The check has three more come:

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

That took three and a half minutes. The days went in steps, by which timers go off up to 400 s late: they only tell
where to look. The last two hours went exactly, from timer to timer. A point from before the fault is left, with the
commands that make a machine from it.

2^31 ms are 24 days, 20 hours, 31 minutes and 23.6 s. HAProxy reads the age of a counter as a signed number of 32 bits,
and so an older one looks new again. If the last visitors came in two seconds in a row, they are then taken for two
million in a second, and whoever comes waits for an answer in vain, for 25 days more. [The cause was
reported](https://www.mail-archive.com/haproxy@formilux.org/msg47916.html) on HAProxy's list on 14 December 2026, with a
change that no release has yet, by somebody whose visitor was held up by the rates of a stick table. That a limit on new
sessions stops all of a frontend this way we have found written nowhere. With that change the same HAProxy passes.

[FreeUnit](https://github.com/freeunitorg/freeunit), which goes on with NGINX Unit, has one of which we have found no
report at all. With no spare process and an `idle_timeout` of a week, version 1.37.3 answers nobody from day 42.7 of its
machine's uptime to day 49.7: it takes the first process that it begins then for one that was idle all week, and ends
it.

Their sources made us suspect both, for how they compare two times. `later` showed that it is so, and when.
[prove/real](prove/real) has it find them, beside the same programs with the one place mended, and
[prove/without](prove/without) shows them without virtax and without `later`.

What fails after weeks need not be a bug. Vault keeps the passwords of other services. One that logs in gets a token,
and by Vault's defaults that ends [32 days](https://developer.hashicorp.com/vault/docs/concepts/tokens) after it was
made, also when it is renewed on the way. In this machine somebody has logged in to Vault 2.2 once, and the check asks
whether that is still so:

```
$ ./later find vault --until 40d --every 5d --ask 'vault token lookup'
  ...
The check begins to fail between +31d23h59m58.1s and +31d23h59m59.9s, in 3 of 3 tries:
  passed at +31d23h59m58.1s: uptime 2764800.90 s, date inside 2027-01-25T00:19:56Z
  failed at +31d23h59m59.9s: uptime 2764802.61 s, date inside 2027-01-25T00:19:57Z: * invalid token
  ...
```

That took nine minutes, as Vault wakes up far more often. [prove/examples](prove/examples) makes these machines and asks
this of them, and [here is all that it printed](results/examples.txt).

## What is new

All of this was made during the virtax holiday hackathon, from 22 December 2026 on. virtax itself is boxd's, and is
changed only by the six [patches](patches).

New is to take a copy of a machine that is already serving weeks ahead, with KVM and the guest's kernel as they were,
and to find the second in which it begins to fail. That an idle machine's clock can go to the next timer at once is not
new:

- QEMU does it without KVM (`-icount sleep=off`), and User Mode Linux by `time-travel`.
- [Trigger.dev](https://trigger.dev/blog/deterministic-firecracker-vms) does it to replay Firecracker machines from a
  seed, with patches to Firecracker, KVM and the guest's kernel. [Rewind VM](https://rewindvm.dev) does it on KVM as it
  is, with a patched guest kernel, and forks the runs that it has recorded. Both make a run repeatable, which `later`
  does not.
- [libfaketime](https://github.com/wolfcw/libfaketime) gives a program another time, and by it the fault of Node 10.8.0
  that `./try` uses was shown first. It has to be there when the program starts, and does nothing for a static one. A time namespace of Linux gives
  another monotonic clock to new processes, and to none that already runs.

## Try it

On an x86-64 server with KVM and Linux 6.17 or later, where
`cat /sys/devices/system/clocksource/clocksource0/current_clocksource` says `tsc`. The server has virtax
0.1.17, 0.1.18 or 0.1.19, or is an empty Ubuntu 26.04:

```
git clone https://github.com/duongnq2798/later && cd later
./try            # on a server that has virtax
./try --install  # on an empty one: runs virtax's own installer first
./try --build    # builds the patched virtax-vmm there and fetches none; also for another release that the patches fit
./try undo       # takes it back, but for what --install put there
```

It takes about three minutes, one more with `--install`, and some seven more with `--build`. It says what it will change
and goes on, or refuses in one sentence. By `later fork` it takes a small service 24d21h12m ahead: on Node 10.8.0, whose
timers stop for good after 2^31 ms, as was met [when a service had run for a
month](https://github.com/nodejs/node/issues/22149), and on 10.9.0, which has that mended. Then it skips the time of a
machine whose clocks are watched from the inside, as it should be and with each of four faults planted in the skipping,
and says whether the watcher found them. After it, `prove/examples haproxy` makes the HAProxy of above and has
`later find` look for its fault, in some five minutes.

What it changes: it fetches a `virtax-vmm` that GitHub Actions built from these patches, holds it against the sum in
[vmm/](vmm), puts it in the place of virtax's own, and starts two machines. `--install` also puts virtax there, with
packages and a kernel module, and starts the ssh server: that stays. Machines that run meanwhile are left alone, in the
same process and program. One that is started, woken or restarted by virtax from then on runs on the patched one, until
it is stopped and started again after `./try undo`. Run `./try undo` before the next `virtax-install up`, which else
finds a file that is not its own, and refuses while machines run.

## How time is skipped

A machine is idle when all its processors sleep, no interrupt is on its way to them, its disks owe it no answer and no
timer is due. Nothing happens in it then until its next timer goes off. The patched `virtax-vmm` holds all processors in
that moment, looks at all of this again, moves the clocks and timers ahead, and lets them go. That takes about a tenth
of a millisecond. In KVM's words:

- **Asleep?** `blocking` in each vCPU's statistics (`KVM_GET_STATS_FD`) says it, with no exit of the guest. Halt polling
  is off meanwhile.
- **Held.** The thread of each vCPU is kicked out of `KVM_RUN`, and it is looked at again: halted, nothing in its APIC's
  IRR, no NMI, and no open request in a disk's queue.
- **Moved.** The TSC goes on by `KVM_VCPU_TSC_OFFSET`, then the timer is armed again by `IA32_TSC_DEADLINE`, and KVM's
  clock is put by `KVM_SET_CLOCK`: always reckoned from one and the same first reading, and read back, so that no error
  adds up.
- **Not taken for a hang.** After a long step `KVM_KVMCLOCK_CTRL` tells the guest's kernel that its host had stopped it.

To begin reading, take `skip/rules.rs` in [patch 3](patches/0003-Skip-a-running-machine-s-idle-time.patch), which
decides all of it and knows nothing of KVM. Time is skipped in two ways:

- **Exactly** is from timer to timer, some ten in a second of an idle service. None goes off early, and none is passed
  over. Idle Postgres and Node went at least 447 times as fast as real time.
- **In steps**, of 400 s at most, is for days, and takes about 2 s for each: the guest's kernel can go some 440 s
  without a look at its clock. Timers that are passed go off late. It shows what comes with uptime or with the date, and
  not what builds up a little at each tick.

A skipped machine keeps its own time: virtax sets a machine's date to the host's whenever it comes back from a pause, a
sleep or a capture, and this is left out for one that was skipped.

`later` skips only copies, as there is no way back. The vmm refuses a machine that it does not know to be a copy, unless
the order says `own_risk`.

The patches fit virtax v0.1.17, v0.1.18 and v0.1.19 as they are, and touch no other program of virtax. The order to skip
goes the way of any call to a guest service, by `vx machine call`.

## Use it

```
later find MACHINE --until TIME --ask CMD            finds when the check begins to fail, by copies, each a day farther
later fork MACHINE --to TIME[,TIME...] [--ask CMD]   forks it, takes a fork to each time, and asks the check there
later skip FORK --for TIME [--steps 400s]            takes a fork further ahead
later rm MACHINE                                     removes all that later made from it: until then its forks run on
```

`later` is one file of Python 3 with nothing but the standard library, and does everything by `vx`. It needs the patched
`virtax-vmm`, which is in place from `./try` to `./try undo`. A TIME is at most 60 days. The `virtax-vmm` takes a
machine at most 40 by one order, and so farther ones go by two.

`later fork` goes in steps of 400 s, but for the last two hours before each time. With `--exactly` it goes from timer to
timer all the way, and so does `later find`. `later skip` goes on from there: exactly, unless `--steps` is given.

The check is a command for `sh` in the fork, and passes when it ends with 0 within 30 s (`--ask-within`). `later fork`
asks it in each fork before any time is skipped too, and `later find` in its first copy: what fails there fails for
being a copy, and not for its age.

`later find` goes ahead a day at a time (`--every`), or a day and a half to look 60 days ahead, each time with a new
copy, made from the last good point and asked once, when it is there. So nobody has asked since day 0, and what is gone
as soon as somebody asks is found too: `later` then says that it may show only when nobody asks for long. Days go in
steps, which make timers late, and so they only tell where to look. The leg in which the check fails is halved in steps
too, to two hours. From there on copies go exactly, until about a second is left. Then, twice over, one copy has to pass
3 s before it and another to fail at its end.

Up to three days ahead, all of the way from day 0 is gone exactly for this. Farther ahead only what is near is, and
`later` says that timers which were late before may have a part in what it found. A check that fails after steps and
passes exactly proves nothing: `later` then goes on exactly, up to three days ahead, and ends with 3 if all is well
there. What has passed again by the time the check is asked is not seen.

The exit code is the verdict: 0 passed, 1 failed, 2 refused, and 3 that it cannot be told, which is never shown as a 0.
`later --help` says more.

## Fifty days on

Counters of milliseconds run over after 2^31 ms, which is 24.9 days, or after 2^32 ms, which is 49.7. `later find
--until 50d` looks past both. Twenty services, as their images are, were to go 25 and then 50 days ahead on each of the
three releases: in steps, but for the last two hours of each half. Nineteen got there and do their work, and in none did
the kernel complain on the way:

| | until day 50 |
|---|---|
| nginx 1, Apache httpd 2, HAProxy, Caddy 2, Traefik 3, registry 3, Node 24, Redis 8, Valkey 9, Postgres 18, MariaDB 12, memcached 1 | 1 to 4 minutes |
| NATS 2, RabbitMQ 4 | 3 to 6 minutes |
| MongoDB 8, Gitea 28, Prometheus 3, Vault 2.2 | 7 to 14 minutes |
| Consul 2.1 | 26 to 33 minutes |
| MySQL 9 | `later fork` says that it cannot get there: it wakes up all the time |

Those that keep things had to write one more and to have all that were written before, and the others to serve what they
are there for. Each question fails where its service is not started. Caddy has made its 12-hour certificate anew by
then. [prove/stock](prove/stock) says how each is started and asked. Only a service's first process is watched: one that
starts a part of itself again and goes on would pass. Beside them went Node 10.8.0, whose fault was found each time.

## How it is proved

A check that cannot fail proves nothing. So each check in [prove/](prove), but for that of speed, is made twice: as
things are, and with something spoilt, which it has to notice. 26 times something is spoilt. In 12 of these it is the
skipping itself, such as a hop that goes 20 ms too far, a clock left behind or a refusal by KVM half way: the very
`virtax-vmm` that is released can be ordered to have eight such faults, and refuses unless root has made
`/run/virtax/skip-faults`. The others are done to the machine, such as a deleted row. `later find` has to find faults
that come at a random second, which it is not told, and the two of above in the seconds in which their sources say that
they come. Of the same programs with the one place mended it has to say that all is well.

What watches runs inside the machine and knows nothing of the skipping: the programs in [prove/guest](prove/guest) set a
thousand timers, compare the TSC and five clocks of the kernel, read the disk, write to Postgres.

[prove/bars.json](prove/bars.json) says what is right and what is caught. Each group is run at GitHub, each round on a
fresh machine, but for the second round of `./try` on each release, which goes on where the first has ended.
[results](results) keeps the rounds, also those that failed, says why they did, and shows the worst figures of all that
had the present `virtax-vmm` and bars. One of these was not right, for how it was measured. In none was a timer lost or
early, did a clock go back or was a committed row lost. While up to four copies were skipped, the machine itself
answered every request, the slowest 1% at most 3.5 ms later.

## What it does not do

- **It has not run on a server of its own yet**, only on GitHub's runners, which are virtual machines themselves.
- **Days ahead go in steps, with timers late.** A fault that builds up a little at each tick, such as a slow leak, is
  not found that way, unless `--exactly` is given.
- **`later find` asks each copy once.** What builds up with each request is not found.
- **A machine that is busy is not skipped.** One that reads 4 MiB from its disk every 20 ms gets ahead 9 to 24 times as
  fast as real time, and one that computes gets ahead no faster than it would. What wakes up more often than every 10
  ms, as MySQL 9 does, keeps a machine from going in steps: `later find` and `later fork` end with 3. `later skip` takes
  the fork on exactly, but a week, a quarter of an hour for an idle service, then takes hours.
- **A fork stands alone.** It has no way out and another address, and what its service held open to others is lost to
  it. `later` counts these connections, and does not blame the time for a check that fails after.
- **It needs room in virtax's storage pool.** To find a fault in 26 days takes about 7 GiB for a machine of 256 MiB, and
  the point that is left holds them until `later rm` removes it. When less of the pool is free than virtax keeps for new
  disks, whatever is written waits, in every machine. So `later` looks before each point, and goes no further where the
  room may not do. virtax itself keeps some more for each machine that was captured: about 0.2 GiB for one of 256 MiB,
  and 0.5 GiB for one of 512 MiB.
- **One worker, x86-64, virtax's own guest kernel**, and no `put_away`. Machines of 2 processors were tried only in the
  groups clocks and odd, of 4 only in clocks, and of more not at all.

<details><summary>Smaller limits</summary>

- While time is skipped, what is waited for from outside the machine can run out of its time: a name that is looked up,
  or one of virtax's host services.
- A fork that is restarted is back at today's date. Its CMOS clock and `/dev/ptp0` show the host's time all along, so
  that a program that sets the date by one of them takes it back to today.
- Capturing a machine moves its clock by up to 41 ms, and its slowest answer then took up to 159 ms. That is so with
  virtax's own `virtax-vmm`, and is not the skipping.
- Who can call the cluster's API can skip any machine on the patched `virtax-vmm`, by `own_risk` an original too.
  `later` skips only what it made.
- A machine with as many processors as its host leaves none to what skips it. With 4 on a host of 4, up to 1.4% of its
  timers were 1 to 6 ms late on one kind of Xeon, and at most 0.5% on the five others that were met.

</details>

The tests need no virtax: `python3 -m unittest discover -s tests`.

The patches, and the `virtax-vmm` built from them, are under virtax's own terms, the [PolyForm Noncommercial
License](patches/LICENSE). All else is under the [Apache License 2.0](LICENSE).
