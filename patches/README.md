# The patches

They are written on [virtax](https://github.com/boxd-sh/virtax) v0.1.17, fit v0.1.18 and v0.1.19 as they are, and change
one of its programs, `virtax-vmm`. `tools/patches apply DIR` puts them on a clean tree of it, `tools/build` builds them.
Both take a release other than v0.1.17 by `VIRTAX_VERSION=0.1.19`.

1. Holds all processors of a machine for a moment, each on its own thread.
2. Reads the clocks of a held machine and moves them on together: the TSCs, the armed timers and KVM's clock.
3. Says when a machine may be moved on and how far, and does it. Begin here, with `worker/vmm/src/vm/skip/rules.rs`,
   which knows nothing of KVM.
4. Lets a skipped machine keep its own date when it is paused, captured, copied or hibernated.
5. Takes the order as a call to a guest service.
6. Plants faults, where root allows it.

They add about 4,000 lines, a third of them tests. KVM's clock is put where the TSC says that it is, always reckoned
from one and the same moment, so that no error adds up. A move that fails half way ends the machine, and no point of it
is taken.

They change files that are under the PolyForm Noncommercial License 1.0.0 with virtax's Small Company Exception, and are
under the same terms: see [LICENSE](LICENSE) and [NOTICE](NOTICE). All else in this repository is under the
[Apache License 2.0](../LICENSE).

Required Notice: Copyright (c) 2026 Azin Tech Operating Company B.V.
