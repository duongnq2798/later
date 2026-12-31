# Measured once

These are not rounds of a group: no bar judges them, and nothing here is counted in [the table](README.md). They are
what [the findings](../docs/FINDINGS.md) and [the user guide](../docs/USER_GUIDE.md#limits) say of other releases, with the scripts that measured it and what these said.

## HAProxy

[prove/trials/haproxy](../prove/trials/haproxy), with `rate-limit sessions 100` and three last visitors. The check is
three more.

| HAProxy | how it went there | the check at 24d20h32m or 33m | run |
|---|---|---|---|
| 2.4 and 2.8 | in steps, the last two hours exactly | passed | [1](https://github.com/duongnq2798/later/actions/runs/51462200041) |
| 3.0 | the same | passed | [2](https://github.com/duongnq2798/later/actions/runs/51465602133) |
| 3.2, 3.4, 3.5.1 and 3.6-dev | the same | `wget: download timed out` | the first |
| 2.4 | exactly, in 2,644 s | `wget: download timed out` | [3](https://github.com/duongnq2798/later/actions/runs/51475691832) |
| 2.8 | exactly, in 3,115 s | `wget: download timed out` | the third |
| 3.0 | exactly, in 2,825 s | `wget: download timed out` | the third |

3.5.2 was built from its source as it is, and with [the change that was proposed](../prove/trials/haproxy-list.patch) on
HAProxy's list on 14 December 2026. `later find --until 50d` found that the first begins to fail, in 235 s, and that
all is well with the second, in 221 s. That is in the second of these runs, which was cancelled when these parts of it
had ended.

## FreeUnit's master

[prove/trials/freeunit-master](../prove/trials/freeunit-master): in containers, by a time namespace, without virtax and
without `later`. One process at most, an `idle_timeout` of a week, and 100 requests one after the other, each with a
limit of 5 s. Each figure is one machine of GitHub's.

| | spare processes | begins at an uptime of | answered, [e752b88a](https://github.com/duongnq2798/later/actions/runs/51500082811) | answered, [7f98d418](https://github.com/duongnq2798/later/actions/runs/51528378959) | processes ended, 7f98d418 |
|---|---|---|---|---|---|
| as it is | 0 | 42 days | 100, 100 | 100, 100 | 0, 0 |
| as it is | 0 | 43 days | 61, 100 | 65, 100 | 26,302 and 526 |
| as it is | 0 | 46 days | 86, 34 | 29, 100 | 37,979 and 702 |
| as it is | 0 | 49 days | 14, 100 | 87, 100 | 21,810 and 546 |
| as it is | 1 | 43 days | 100, 100 | 100, 100 | 1, 1 |
| changed | 0 | 43 days | 100, 100 | 100, 100 | 0, 0 |
| changed | 0 | 49 days | 100, 100 | 100, 100 | 0, 0 |

7f98d418 was the newest on 24 December 2026. The change and the way to see it are in [our
report](https://github.com/freeunitorg/freeunit/issues/1220).

On 25 December 2026 [a fix of FreeUnit's own](https://github.com/freeunitorg/freeunit/pull/1238) went into its master, as
ea10eff6. [The same was asked](https://github.com/duongnq2798/later/actions/runs/51732473145) of that commit and of the
one before it, b10faec0, each as it is:

| | spare processes | begins at an uptime of | answered | processes ended |
|---|---|---|---|---|
| before the fix | 0 | 43 days | 20, 88 | 40,940 and 20,008 |
| before the fix | 0 | 46 days | 100, 76 | 719 and 24,798 |
| before the fix | 0 | 49 days | 73, 75 | 30,455 and 30,208 |
| with the fix | 0 | 42 days | 100, 100 | 0, 0 |
| with the fix | 0 | 43 days | 100, 100 | 0, 0 |
| with the fix | 0 | 46 days | 100, 100 | 0, 0 |
| with the fix | 0 | 49 days | 100, 100 | 0, 0 |
| with the fix | 1 | 43 days | 100, 100 | 1, 1 |

## virtax's control node, whose issuer is gone

[The script](https://github.com/duongnq2798/later/blob/35a74fa/prove/itself) makes the two control nodes of
[prove/itself](../prove/itself), takes forks of both to five points in time, and counts there for 60 s what `virtax-control`
writes. virtax 0.1.19, two machines of GitHub's ([run](https://github.com/duongnq2798/later/actions/runs/51536281426)):

| uptime | its certificate, issued on day 0 for 30 days, ends on day | writes in 60 s | the same without the issuer, ends on day | writes in 60 s |
|---|---|---|---|---|
| 19 days | 30 | 4 KiB, 4 KiB | 30 | 4 KiB, 4 KiB |
| 21 days | 50 | 4 KiB, 4 KiB | 30 | 168 KiB, 156 KiB |
| 39 days | 50 | 4 KiB, 8 KiB | 30 | 160 KiB, 164 KiB |
| 41 days | 70 | 4 KiB, 4 KiB | 30 | 164 KiB, 160 KiB |
| 50 days | 70 | 4 KiB, 4 KiB | 30 | 168 KiB, 168 KiB |

From day 20 on the node tries to renew it. Without an issuer it does so every few seconds, for as long as it runs, and
writes some 40 times as much. On days 39, 41 and 50 `vx certificate get` still calls the certificate issued. It also
says why it cannot be renewed: "the configuration has no issuer own".

virtax 0.1.20 does the same: 160 to 168 KiB in 60 s from day 21 on, in place of 4 KiB on day 19, and the certificate is
called issued on days 39, 41 and 50, on two machines
([run](https://github.com/duongnq2798/later/actions/runs/51732498615)). Its last job, which collects verdicts, failed: this
script gives none. virtax 0.1.21 calls it issued on day 50 as well
([run](https://github.com/duongnq2798/later/actions/runs/51787980136)); how much it writes was not measured there.

virtax 0.1.22 ([run](https://github.com/duongnq2798/later/actions/runs/52086718028)) and 0.1.23
([run](https://github.com/duongnq2798/later/actions/runs/52086720116)) call it expired from the second on in which it ends.

## How long the processors are held

For each hop the vmm holds all processors of the machine, and `virtax-vmm` tells how long, as `hop_held_ns` in a trip's
figures. Three rounds of [prove/speed](../prove/speed) on virtax 0.1.19, one processor
([run](https://github.com/duongnq2798/later/actions/runs/51528098079)):

| round | service | half of the hops, at most | 99 of 100 | the longest |
|---|---|---|---|---|
| 1 | Postgres | 0.066 ms | 0.099 ms | 0.95 ms |
| 1 | Node | 0.066 ms | 0.099 ms | 1.04 ms |
| 2 | Postgres | 0.066 ms | 0.099 ms | 0.93 ms |
| 2 | Node | 0.066 ms | 0.107 ms | 0.52 ms |
| 3 | Postgres | 0.066 ms | 0.091 ms | 1.12 ms |
| 3 | Node | 0.062 ms | 0.091 ms | 0.91 ms |

## A call that is open through a trip

[prove/trials/calls](../prove/trials/calls) holds a `vx machine exec` open into a copy of an idle busybox while the copy
is skipped, three times in each way: a day from timer to timer or 24 days in steps of 400 s, with the host idle or with
eight processes that keep its four processors busy. A trip has 300 s, and a day from timer to timer on the busy host
does not get there in that. Counted are the calls that were still open 3 s after the trip.

Since v0.1.26 virtax's init asks a caller that was silent for 10 s whether it is still there, and gives it 10 s to
answer, by the machine's time. The third patch has a trip wait for that answer. The first row for 0.1.29 is of a build
from before it did.

| virtax | exactly, idle | exactly, busy | in steps, idle | in steps, busy | run |
|---|---|---|---|---|---|
| 0.1.24 | 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 | [1](https://github.com/duongnq2798/later/actions/runs/52950407074) |
| 0.1.29, a trip that does not wait | 6 of 6 | 6 of 6 | 6 of 6 | 0 of 6 | [2](https://github.com/duongnq2798/later/actions/runs/52950402257) |
| 0.1.26 | 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 | [3](https://github.com/duongnq2798/later/actions/runs/52957625937) |
| 0.1.29 | 6 of 6 | 6 of 6 | 6 of 6 | 6 of 6 | [4](https://github.com/duongnq2798/later/actions/runs/52957623111) |

In steps the releases since v0.1.26 take longer than those before, also without that wait: to day 50 nginx took 217 to
299 s, and 71 to 91 s before them. From timer to timer no such difference shows.

The waiting takes no time that shows: 24 days in steps took 91 to 104 s without it on the idle host, and 91 to 101 s with
it. The last job of these runs, which collects verdicts, failed: this script gives none.
