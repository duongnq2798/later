# The patches

They are written on [virtax](https://github.com/boxd-sh/virtax) v0.1.17, fit v0.1.18 to v0.1.21 as they are, and change
one of its programs, `virtax-vmm`. `tools/patches apply DIR` puts them on a clean tree of it, `tools/build` builds them.
Both take a release other than v0.1.17 by `VIRTAX_VERSION=0.1.21`. The builds that [vmm/](../vmm) names for v0.1.17 to
v0.1.20 were made before the patches were fitted to v0.1.21: [for v0.1.20 the program is another by one
instruction](https://github.com/duongnq2798/later/actions/runs/51763467706).

Four of them do not fit v0.1.22 as they are, and are in [0.1.22/](0.1.22) as it needs them; `tools/patches` takes
those for it and for v0.1.23. The first, the third and the fourth add and remove the same lines, but for one test
that hears now what a pause says, and only the lines around them are others. The fifth differs where virtax now ends a
stream by itself once its answers have ended, which the patch had to add before, and where it reads the first message of
a call before it passes the call on; its tests make init's messages from their bytes, as a release may add a field. A
later release takes them too, but for those that a newer folder has.

[0.1.24/](0.1.24) to [0.1.28/](0.1.28) have what the releases since need, and v0.1.29 takes all of it as it is. The most
of it is the same change among other lines, which `tests/test_patches.py` holds them to. Four are changes of their own,
and the sixth in [0.1.26/](0.1.26) hands on what the third needs there:

- Since v0.1.25 a paused machine's clocks stand still. The fourth patch takes the time that they stood off what the
  machine is ahead, so that it goes back to the host's date once the host has caught up with it.
- Since v0.1.26 virtax gives a machine one processor more than it shows it, which never runs and puts the machine's memory
  back in sight. KVM ties its clock to the TSC only while the TSCs of all processors go together, so the third patch moves
  that one's along with the others'.
- Since v0.1.26 the init of a machine asks a caller that was silent for 10 s whether it is still there, and gives it 10 s
  to answer, by the machine's time. The third patch has the machine wait for that answer before it is moved on.
- Since v0.1.27 the first processor of a copy runs alone until the copy has taken new randomness, or for 20 ms. The first patch, which
  has one rule for which processor waits, has that in it.

1. Holds all processors of a machine for a moment, each on its own thread.
2. Reads the clocks of a held machine and moves them on together: the TSCs, the armed timers and KVM's clock.
3. Says when a machine may be moved on and how far, and does it. Begin here, with `worker/vmm/src/vm/skip/rules.rs`,
   which knows nothing of KVM.
4. Lets a skipped machine keep its own date when it is paused, captured, copied or hibernated.
5. Takes the order as a call to a guest service.
6. Plants faults, where root allows it.

They add 4,000 to 4,400 lines, a third of them tests. KVM's clock is put where the TSC says that it is, always reckoned
from one and the same moment, so that no error adds up. A move that fails half way ends the machine, and no point of it
is taken.

They change files that are under the PolyForm Noncommercial License 1.0.0 with virtax's Small Company Exception, and are
under the same terms: see [LICENSE](LICENSE) and [NOTICE](NOTICE). All else in this repository is under the
[Apache License 2.0](../LICENSE).

Required Notice: Copyright (c) 2026 Azin Tech Operating Company B.V.
