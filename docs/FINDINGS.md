# What was found

`later` showed two faults in programs that people run today. We had suspected both from their source; it showed that the
published images fail, and when. Of twenty stock services that were sent 50 days ahead, nineteen got there and did their work.

## HAProxy and FreeUnit

- **HAProxy 3.5.1** with `rate-limit sessions` stops answering once nobody has come for 24.9 days, if its last visitors
  came in two consecutive seconds.
- **FreeUnit 1.37.3**, which continues NGINX Unit, stops answering from day 42.7 to day 49.7 of its machine's uptime,
  if it has no spare process and an `idle_timeout` of a week. We found no report of that, and [made
  one](https://github.com/freeunitorg/freeunit/issues/1220).

2^31 ms are 24 days, 20 hours, 31 minutes and 23.6 s. HAProxy reads as a signed 32-bit number how long ago the second of
a counter ended, so an older one looks new again: 24.6 s in place of 23.6 s, counted from when that second began. The
last visitors then count as millions in a second, and whoever comes waits in vain, for 25 days more. Parts of this were
known. [In 2022](https://github.com/haproxy/haproxy/issues/1701#issuecomment-1136884207) one of HAProxy's developers
explained why its statistics show a wrong rate when nothing has changed it for 24.8 days, even if it was read all the
time. [In 2024](https://github.com/haproxy/haproxy/issues/2704#issuecomment-2342894851) a user wrote that a rule which
rejects by a frontend's rate always rejects after 24.8 days. On 14 December 2026 [a change was
proposed](https://www.mail-archive.com/haproxy@formilux.org/msg47915.html), for the rates of a stick table. No release
had it by 24 December: [3.5.2 fails as well](../results/trials.md#haproxy). We have found no report that `rate-limit
sessions` alone stops a whole frontend.

FreeUnit takes each process that it starts in those days for one that was idle all week, and ends it. Now and then one
still answers first, so a single request is a weak check. Its master of 24 December had the same comparison, but started
the next process then, over and over: [of 600 requests in those days](../results/trials.md#freeunits-master) 119 got no
answer within 5 s.

We tried only an `idle_timeout` of a week. By the source it fails in the last `idle_timeout` before each 2^32 ms of
uptime: with no spare process and the default of 15 s, in the last 15 s. NGINX Unit has the comparison [since
0.5](https://github.com/nginx/unit/commit/9cd4fdbdb78e035254e8094b5cff2155857ab764), of February 2018. On 25 December
2026 [a fix](https://github.com/freeunitorg/freeunit/pull/1238) went into FreeUnit's master, and on 31 December into
[release 1.37.4](https://github.com/freeunitorg/freeunit/releases/tag/1.37.4), whose notes give thanks for the report. It
is their own, follows the same idea as the change in our report, and covers more. We ran it: of [600 requests in those
days](../results/trials.md#freeunits-master) all got an answer, and 432 of 600 on the commit before it.

We suspected both from how their sources compare two times, and `later` showed when it happens.
[prove/real](../prove/real) has it find them, and pass the same programs with that one place mended.
[prove/without](../prove/without) shows both without virtax and without `later`.

What fails need not be a bug. By Vault's defaults a login to Vault 2.2 ends [32
days](https://developer.hashicorp.com/vault/docs/concepts/tokens) after it was made, even if it is renewed on the way.
`later find vault --until 40d --every 5d --ask 'vault token lookup'` found the two seconds in which that happens, in
nine minutes. [prove/examples](../prove/examples) makes these machines, and [here is what it
printed](../results/examples.txt).

## Fifty days on

Counters of milliseconds overflow after 2^31 ms (24.9 days) or 2^32 ms (49.7 days). `later find --until 50d` looks past
both. Twenty services, as their images are, were sent 25 and then 50 days ahead on each of virtax 0.1.17 to 0.1.29, in steps except
for the last two hours of each half. Nineteen got there and do their work, and in none did the kernel complain
on the way:

| | until day 50 |
|---|---|
| nginx 1, Apache httpd 2, HAProxy LTS (without `rate-limit sessions`), Caddy 2, Traefik 3, registry 3, Node 24, Redis 8, Valkey 9, MariaDB 12, memcached 1 | 1 to 6 minutes |
| Postgres 18, NATS 2, RabbitMQ 4 | 3 to 11 minutes |
| MongoDB 8, Gitea 28, Prometheus 3, Vault 2.2 | 6 to 14 minutes |
| Consul 2.1 | 24 to 49 minutes |
| MySQL 9 | `later fork` says that it cannot get there: it wakes up all the time |

Services that store data had to write one more item and still have all earlier ones; the others had to do their usual
work. Each question fails where its service is not started. Caddy has renewed its 12-hour certificate by then.
[prove/stock](../prove/stock) says how each is started and asked. Only a service's first process is watched: one that
restarts a part of itself and goes on would pass. Node 10.8.0, whose [timers
stop after 2^31 ms](https://github.com/nodejs/node/issues/22149), went beside them, and its fault was found each time.

virtax's own control node goes there too. [prove/itself](../prove/itself) runs one alone in a machine, a cluster of one
that has issued a certificate for 30 days. `later find --until 50d --every 5d` says in three to seven minutes that all is
well: the node still takes and keeps what it is given, and has renewed the certificate twice. A second one has lost the
issuer from its configuration. `later` names the second in which its certificate ends. [Twenty days
after](../results/trials.md#virtaxs-control-node-whose-issuer-is-gone) virtax 0.1.19 to 0.1.21 still call it issued, though
they add that the configuration has no such issuer. virtax's developers [confirmed
it](https://github.com/boxd-sh/virtax/issues/2208) and mended it: since 0.1.22 it is called expired from that second on.

## What was there before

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
