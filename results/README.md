# What was proved

Each file beside this one has the rows of one run at GitHub, a row for each round of each group, as the run gave them.
Rounds that failed are kept too. `tools/table` writes from here on.

<!-- what was proved: tools/table writes from here -->
A machine is skipped when the time in which it only waits is jumped over: each jump is a hop, and all hops to one time are a trip. A copy is a machine that was started from a capture of another, and to fork is to make one. virtax-vmm is the program of virtax that runs a machine. A machine keeps the time by the TSC, a counter of the processor, and by KVM's clock, which its host gives it.

A round is one run of a group of [prove/](../prove). Those below had the present virtax-vmm (`2c31ebe7` for virtax 0.1.17) and were judged by the present [bars](../prove/bars.json). A figure is the worst of all of them, rounded to its bad side.

| What had to hold | Rounds that were right | The worst that was seen (and the bar) | Runs |
| --- | --- | --- | --- |
| **clocks**, 1 processor<br>The clocks of a skipped machine never go back, and its timers go off on time. | **none that counts** |  |  |
| **clocks**, 2 processors<br>The same, also when the TSCs of the two are a little apart. | **none that counts** |  |  |
| **speed**, 1 processor<br>The idle time of stock Postgres and Node goes by hundreds of times as fast as real time. | **8&nbsp;of&nbsp;8**<br>AMD:&nbsp;5&nbsp;of&nbsp;5<br>Intel:&nbsp;3&nbsp;of&nbsp;3 | as fast as real time: **482&nbsp;times** (min&nbsp;300&nbsp;times)<br>how far it went, by the vmm and by the machine's own clock, differs by: **0.01%** (max&nbsp;1%) | [1](https://github.com/duongnq2798/later/actions/runs/51297239502/attempts/1) [2](https://github.com/duongnq2798/later/actions/runs/51302137333/attempts/1) [3](https://github.com/duongnq2798/later/actions/runs/51312180477/attempts/1) |
| **days**, 1 processor<br>A machine that was taken 24.8 days ahead keeps its date when it is paused, captured, copied or hibernated. A copy of it that virtax's own vmm starts, and any machine that was never skipped, has the host's. | **8&nbsp;of&nbsp;8**<br>AMD:&nbsp;5&nbsp;of&nbsp;5<br>Intel:&nbsp;3&nbsp;of&nbsp;3 | ahead of the host: **24.7&nbsp;days** (min&nbsp;24.7&nbsp;days)<br>its date set by: **0.01&nbsp;ms** (max&nbsp;5&nbsp;ms)<br>time lost while it stood still: **5.39&nbsp;s** (max&nbsp;60&nbsp;s)<br>the others' date off the host's by: **9.49&nbsp;ms** (max&nbsp;500&nbsp;ms) | [1](https://github.com/duongnq2798/later/actions/runs/51297239502/attempts/1) [2](https://github.com/duongnq2798/later/actions/runs/51302137333/attempts/1) [3](https://github.com/duongnq2798/later/actions/runs/51312180477/attempts/1) |
| **disks**, 1 processor<br>Postgres has every row that it said is committed, and its disk is whole, when it is skipped, captured and started anew. | **4&nbsp;of&nbsp;4**<br>AMD:&nbsp;2&nbsp;of&nbsp;2<br>Intel:&nbsp;2&nbsp;of&nbsp;2 | rows told committed: **7,160** (min&nbsp;6,000)<br>rows lost: **0** (max&nbsp;0)<br>skipped while the clients were at work: **1.37&nbsp;ms** (max&nbsp;20&nbsp;ms) | [1](https://github.com/duongnq2798/later/actions/runs/51312180477/attempts/1) |
| **serving**, 1 processor<br>A machine serves as well while 1, 2 or 4 copies of it are skipped as while they lie still. | **4&nbsp;of&nbsp;4**<br>AMD:&nbsp;2&nbsp;of&nbsp;2<br>Intel:&nbsp;2&nbsp;of&nbsp;2 | requests answered in a minute, of 6,000: **6,000** (min&nbsp;5,500)<br>requests failed: **0** (max&nbsp;0)<br>the slowest 1% of the answers (p99) later by: **3.41&nbsp;ms** (max&nbsp;10&nbsp;ms)<br>while copies are skipped, its clock moved by: **0.46&nbsp;ms** (max&nbsp;5&nbsp;ms)<br>while it was captured, its clock moved by: **26.4&nbsp;ms** (no&nbsp;bar)<br>while it was captured, the slowest answer took: **159&nbsp;ms** (no&nbsp;bar) | [1](https://github.com/duongnq2798/later/actions/runs/51297239502/attempts/1) [2](https://github.com/duongnq2798/later/actions/runs/51302137333/attempts/1) |
| **odd**, 1 processor<br>Of machines with no network card, with two, or with one by another name, with a disk of their own, without a shell, with a timer every 5 ms, with connections to others, and of some that end or restart on the way, `later` says what is so. `later rm` takes away what it made and nothing else, and the machines that were forked live on. | **4&nbsp;of&nbsp;4**<br>AMD:&nbsp;2&nbsp;of&nbsp;2<br>Intel:&nbsp;2&nbsp;of&nbsp;2 | cases tried: **22**<br>2 s after its caller is gone, a trip still goes on by: **0&nbsp;s** (max&nbsp;0&nbsp;s)<br>a fork's uptime off by: **0.81&nbsp;s** (max&nbsp;15&nbsp;s)<br>a fork's date off by: **0.72&nbsp;s** (max&nbsp;15&nbsp;s)<br>forked machines that do not answer: **0** (max&nbsp;0)<br>their uptime off by: **0.03&nbsp;s** (max&nbsp;1&nbsp;s) | [1](https://github.com/duongnq2798/later/actions/runs/51297239502/attempts/1) [2](https://github.com/duongnq2798/later/actions/runs/51302137333/attempts/1) |
| **odd**, 2 processors<br>The same of a machine with two. One whose clocks were moved in part is stopped, and never runs again. | **4&nbsp;of&nbsp;4**<br>AMD:&nbsp;2&nbsp;of&nbsp;2<br>Intel:&nbsp;2&nbsp;of&nbsp;2 | cases tried: **2** | [1](https://github.com/duongnq2798/later/actions/runs/51297239502/attempts/1) [2](https://github.com/duongnq2798/later/actions/runs/51302137333/attempts/1) |
| **find**, 1 processor<br>`later find` names the seconds in which a machine begins to fail: by its uptime, by its date, by the end of its service, all at a time hidden from it, and by the timer of Node 10.8.0 that stops after 2^31 ms. Of Node 10.9.0 it says that all is well, also of a machine that was ill for half an hour between two looks. Of a service that cannot bear a late timer it says that this is all. | **none in results/** |  |  |
| **try**, 1 processor<br>`./try` finds the timer of Node 10.8.0 that stops after 2^31 ms, and none in 10.9.0. The two machines that it forks run on. | **none in results/** |  |  |
| **clocks-short**, 1 processor<br>The clocks once more, as `./try` looks at them. | **none in results/** |  |  |

Faults were planted to see that these checks can fail. One is caught only when it shows by its own sign.

| Group | What was spoilt | Its sign, the least that was seen (and the bar) | Rounds that caught it |
| --- | --- | --- | --- |
| clocks | Each hop goes 20 ms past the next timer. | timers lost, or 1 ms late or more: not seen (min&nbsp;90%)<br>half of the timers late by: not seen (min&nbsp;10&nbsp;ms) | **none that counts** |
| clocks | KVM's clock is left behind. | the kernel's log clock off by: not seen (min&nbsp;50%) | **none that counts** |
| clocks | The timers are not set again after a hop. | timers lost, or 1 ms late or more: not seen (min&nbsp;50%) | **none that counts** |
| clocks | It hops while the disk still owes an answer. | reads of the disk in which time was skipped: not seen (min&nbsp;1%)<br>hops while the disk owed an answer: not seen (min&nbsp;1) | **none that counts** |
| clocks | The TSC of the second processor is left behind. | times the TSC went back between processors: not seen (min&nbsp;1) | **none that counts** |
| clocks | The timers of the second processor are not set again. | timers lost, or 1 ms late or more: not seen (min&nbsp;25%) | **none that counts** |
| days | The vmm forgets that a machine is a day ahead, and it is paused. | its date fell back by: **86,398&nbsp;s** (min&nbsp;86,000&nbsp;s) | **8 of 8** |
| days | The vmm forgets that a machine is a day ahead, and it is captured. | its date fell back by: **86,398&nbsp;s** (min&nbsp;86,000&nbsp;s) | **8 of 8** |
| days | The vmm forgets that a machine is a day ahead, and it is copied. | its date fell back by: **86,395&nbsp;s** (min&nbsp;86,000&nbsp;s) | **8 of 8** |
| days | The vmm forgets that a machine is a day ahead, and it is hibernated. | its date fell back by: **86,393&nbsp;s** (min&nbsp;86,000&nbsp;s) | **8 of 8** |
| disks | It hops while the disk still owes Postgres an answer. | skipped while the clients were at work: **1,115&nbsp;ms** (min&nbsp;20&nbsp;ms)<br>hops while the disk owed an answer: **482** (min&nbsp;1) | **4 of 4** |
| disks | A row that was told committed is deleted. | rows lost: **1** (min&nbsp;1) | **4 of 4** |
| disks | Postgres is asked to divide by nought. | errors in Postgres's log: **1** (min&nbsp;1) | **4 of 4** |
| disks | A process of Postgres is killed. | crashes of Postgres: **1** (min&nbsp;1) | **4 of 4** |
| disks | The kernel's log is given a line of a failed disk. | errors in the kernel's log: **1** (min&nbsp;1) | **4 of 4** |
| disks | The machine loses the program that shows the kernel's log. | kernel's logs that could not be read: **1** (min&nbsp;1) | **4 of 4** |
| disks | A row is added that its index does not know. | databases that pg_amcheck finds broken: **1** (min&nbsp;1) | **4 of 4** |
| disks | The captured file system has an error noted on it. | errors in the kernel's log: **1** (min&nbsp;1) | **4 of 4** |
| disks | The captured disk's journal was played back before. | journals that were not played back: **1** (min&nbsp;1) | **4 of 4** |
| disks | A file on the captured disk is struck out. | exit code of e2fsck, where 0 is whole: **4** (min&nbsp;4) | **4 of 4** |
| serving | The machine's vmm is held still for 0.3 s. | the slowest 1% of the answers (p99) later by: **102&nbsp;ms** (min&nbsp;50&nbsp;ms) | **4 of 4** |
| serving | The service drops a request. | requests failed: **1** (min&nbsp;1) | **4 of 4** |
| serving | The machine's date is set back by 1 s. | its clock moved by: **1,583&nbsp;ms** (min&nbsp;900&nbsp;ms) | **4 of 4** |
| odd | A service sets its own machine's date back by an hour on the way. | a fork's date off by: **3,599&nbsp;s** (min&nbsp;3,000&nbsp;s) | **4 of 4** |
| odd | Of the machines that were forked one is stopped, and one is started anew. | forked machines that do not answer: **1** (min&nbsp;1)<br>their uptime off by: **208&nbsp;s** (min&nbsp;60&nbsp;s) | **4 of 4** |
| odd | KVM refuses to move the clock of the second processor. | the trip ends as BROKEN, the machine is stopped, and no point of it can be taken | **4 of 4** |

Rounds set aside, for other bars, other runs, another virtax-vmm or another virtax: 85, and 9 of them were not right.

Rounds not made, as the processor was of another maker than was asked for: 6.
<!-- what was proved: to here -->
