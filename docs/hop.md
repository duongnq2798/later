# Why a hop loses nothing

A hop moves the clocks of an idle machine to its next timer, and a trip is all the hops that one order asks for. This
page is for who looks for the race: what if a wake-up comes between "asleep" and "held", or between "held" and "moved"?
In short:

- **Between asleep and held** nothing is decided yet. That a machine sleeps is only a hint to try. All is looked at
  again when no processor can run any more, and only that second look counts.
- **Between held and moved** a wake-up is either there at the look, and then there is no hop, or it comes after it.
  Then it stays in KVM: a hop takes no interrupt out of a processor, and what it sets there is the TSC's offset and
  the timer, which is armed again for the time it had. The processor wakes with it when it is let go, and finds that
  it came after the time that was skipped. That is wrong only if the machine was waiting for it, and so disks and
  timers are looked at too.

## The steps

Paths are under `worker/vmm/src/vm/` of virtax's tree. [Patches 1 to 3](../patches) make these steps.

1. **Asleep?** `Run::go` in `skip/mod.rs` asks `Asleep::all` in `skip/asleep.rs`, which reads `blocking` in the
   statistics of each vCPU. Nothing is stopped for it. Only to learn the clocks, at the start of a trip, is the
   machine held without this question.
2. **Held.** `Hold::stop` in `hold.rs` closes the gate (`Gate::hold` in `vcpu.rs`) and sends a signal to each vCPU's
   thread (`kick_thread`), again after each millisecond. A thread leaves `KVM_RUN`, ends an exit that is half done
   (`settle`) and waits in `Gate::park`. `Gate::all_held` says when all do. If one is still out after some 5 ms, all
   run on.
3. **Do the disks owe anything?** `Run::step` asks `Root::owes` in `pci.rs`, and that `Transport::owes` in
   `virtio/mod.rs` for each device, which only a disk can affirm. `owed` in `virtio/owed.rs` compares the rings of
   each queue: all requests answered, and all answers taken by the driver. If the devices are locked by another thread
   just then, that counts as owing. From virtax 0.1.26 on it also asks `Root::unheard`: does the machine's init wait to
   hear whether a caller is still there?
4. **What do the processors do?** `Clocks::see` in `arch/x86_64/clocks.rs` has each thread read its own vCPU (`see`):
   its state, its TSC and deadline, then its APIC with the IRR, its NMIs and SMIs, and the TSC's offset.
5. **May it hop, and how far?** `next` in `skip/rules.rs`. A hop needs every processor that the machine has halted, no
   interrupt, NMI or SMI, no disk that owes, no caller to be heard, and a next timer that is still to come and not too
   near. From virtax 0.1.26 on it also needs the helper processor, which virtax never runs, to be free just then. If not,
   all are let go, and no clock or timer was changed.
6. **Moved.** `Clocks::go_on` checks that nobody else moved a TSC, and marks the machine as halfway (`Held::halfway`).
   Each thread sets its TSC's offset (`set_offset`) and then its old deadline again (`arm`). On a trip in steps it
   calls `KVM_KVMCLOCK_CTRL` between the two. The trip's own thread then sets the helper's TSC offset too. Then `Clocks::put` sets KVM's clock and reads it back, and `Held::whole`
   takes the mark away.
7. **Let go.** `Held` is dropped, which opens the gate (`Gate::let_go`). Each thread calls `KVM_RUN` again.

From the end of step 2 to step 7 no vCPU runs, so the machine itself can start nothing: no request to a disk, no
timer, no IPI.

## What can come, and when

"Before the look" is until step 4 has read that vCPU, "after the look" is from then to step 7. What comes before step
2 is done wakes the machine as it always does, and steps 3 to 5 see what is left of it. Words like `Due` are the
reasons in `rules.rs` not to hop; if several hold, the first in the order of `next` is given. Unit tests are named by
their function. Those of `skip/kvm_tests.rs` and `a_disk_owes_...` need `/dev/kvm`, and `tools/build` runs them. The
faults are numbered in `skip/faults.rs`.

| Event | Before the look | After the look | What covers it |
|---|---|---|---|
| **The vCPU's own timer goes off** | Its interrupt is in the IRR: `Interrupt`. Or it is not yet, and KVM still has the deadline, which is then past: `Due`. KVM may be up to 5 µs early: `Near`, or at the very end of a trip a hop as in the next column. | `arm` sets the same deadline. KVM drops an expiry that it only noted and, as the TSC is past the deadline, fires at once. If the interrupt was in the IRR by then, it is the same bit. So the machine gets one, late by the time from its deadline to step 7. | `a_timer_that_is_due_stays`, `a_timer_nearer_than_a_hop_is_worth_is_left_to_come`, `a_machine_that_sleeps_is_moved_on_with_all_its_clocks`. [prove/clocks](../prove/clocks) counts lost, early and late timers; faults 1, 4 and 5 (too far, not armed again). None fires a timer between look and `arm` on purpose. |
| **IPI from another vCPU** | It is in the IRR: `Interrupt`. An INIT changes the state: `Awake`. | Cannot come: its sender is held too. | The rule: `an_interrupt_on_its_way_stays`, `no_hop_leaves_anything_undone`. prove/clocks and prove/clocks-four run 1, 2 and 4 processors, but no planted fault ignores the IRR. That `see` reads it right is not covered by a check. |
| **A disk answers, by irqfd** | The queue owes until the driver took the answer, and the driver is held: `Disk`, wherever its interrupt is. | No answer can come: the disk owed nothing, and nobody can ask it. A late interrupt for an answer that was already taken can, and does no harm. | `a_disk_that_owes_stays`, the tests of `owed.rs`, `a_disk_owes_the_machine_an_answer_until_the_machine_took_it_and_no_other_device_does`. prove/clocks and [prove/disks](../prove/disks), each with fault 6 (not minded). |
| **A caller answers init**, from virtax 0.1.26 on | init asks one that was silent for 10 s, by HTTP/2's ping over vsock, and ends its calls when no answer comes in 10 s of the machine's time. The vmm carries both, and reads them (`virtio/vsock/pings.rs`): `Call`, until the machine was told of the answer. | No answer can come: none was waited for, and init cannot ask. | `a_machine_that_waits_to_hear_of_a_caller_stays`, the tests of `pings.rs` and of `connections.rs`. [prove/trials/calls](../prove/trials/calls) holds a call open through trips, also on a busy host. |
| **A network packet, or another device's interrupt** | In the IRR: `Interrupt`. If irqfd left it to a kernel thread, it may come after the look. | It stays in the IRR and wakes the vCPU at step 7. For the machine it came after the skipped time. | Not covered by a check. |
| **NMI** | `see` reads it as pending: `Interrupt`. virtax may send one when a machine is resumed, before its processors run, or when it is started from a point, before it can take an order to skip. So none of these comes during a trip. | It stays queued in KVM until step 7. | The rule, as for an IPI. The reading is not covered by a check. |
| **Async page fault** | A vCPU that KVM itself halts for a page is `Awake`. If the guest was told, and runs idle meanwhile, the page that is out is **not seen**, nor is one that has just come in. | The page is noted in KVM and wakes the vCPU at step 7. Nothing is lost, but time was skipped while the host owed a page. | Not covered by a check. See the last part. |
| **Pause, capture, throttle** | `Vm::pause`, and `Vm::throttle` to less than all, first call `Skip::end`, which waits until the trip's thread has ended. Step 2 is called off. A machine is saved only when paused. | The hop is finished first. | `a_trip_that_is_called_off_says_why_and_ends_at_once`, with a machine that is awake. [prove/odd](../prove/odd) ends trips under way by hanging up, which takes effect between hops. [prove/days](../prove/days) and prove/disks pause or capture after a trip. During a hop: not covered by a check. |
| **A signal that comes late** | It makes one `KVM_RUN` return at once, and the thread looks at the gate again. | The same, at step 7. | Not covered by a check of its own. |
| **The host stops the vmm for long** | If a thread has not answered after some 5 ms at step 2 or 1 s at step 4: no hop. | Between look and move it makes the timer late by that long, and there is no limit. If a thread has not moved its clock after 10 s, the machine is ended: `Gate::whole` refuses to save it, and it never runs again. | `a_processor_that_does_not_come_out_is_not_taken_for_held`, `an_errand_that_takes_too_long_is_not_waited_for_and_not_counted_later`, `a_machine_left_halfway_runs_no_more_but_stops`. Fault 8 (a move that fails half way) in prove/odd. [prove/clocks-four](../prove/clocks-four) has as many vCPUs as the host has. |

## What this rests on in KVM

Read in Linux 6.17: `lapic.c`, `x86.c` and, for Intel's timer and posted interrupts, `vmx/vmx.c` in `arch/x86/kvm`;
`kvm_main.c`, `eventfd.c` and `async_pf.c` in `virt/kvm`. The part for AMD alone was not read for this page.

- **A wake-up is a state, not a moment.** Before `KVM_RUN` lets a halted vCPU sleep, `vcpu_block` asks
  `kvm_arch_vcpu_runnable`, which looks at the IRR, NMIs and pages that came. So one that came while no thread was in
  `KVM_RUN` still wakes it. A signal alone leaves it halted, which is what `KVM_GET_MP_STATE` then says at step 4.
- **Posted interrupts are seen.** `KVM_GET_LAPIC` calls `sync_pir_to_irr` before it copies the APIC's registers. So
  with Intel's APICv too the IRR that `see` reads has what was posted until then. A hop never puts an APIC's state
  back, so nothing in it is overwritten.
- **`KVM_GET_VCPU_EVENTS` counts queued NMIs.** It calls `process_nmi` first.
- **The offset alone does not arm the timer anew.** After `KVM_VCPU_TSC_OFFSET` a timer still has its old host time,
  unless KVM happens to reckon it again, as when the thread has changed to another CPU while Intel's preemption timer
  is in use. So `arm` comes after it, on the same thread, and is right in both cases.
- **Arming again is whole.** `kvm_set_lapic_tscdeadline_msr` cancels the host's timer, drops a pending expiry, and
  reckons anew from the TSC as it now is. If the deadline is past, it fires at once.
- **An expiry does not vanish while a vCPU is held.** KVM clears the deadline only after it has put the interrupt into
  the IRR. `see` reads the deadline first and the IRR after it, so it finds one or the other.
- **The timer is a TSC deadline.** An APIC timer that counts is not moved by this, and `see` reports one that is set
  and not masked as `Fixed`: no hop. virtax gives the machine no PIT.
- **`blocking` need not be right.** KVM sets it while `kvm_vcpu_block` waits. If it is out of date, a hold was in vain
  or a hop comes later. Step 4 decides.

## What it does not claim

- **That waiting for the outside is safe.** Only disks are known to owe, and a caller that init has asked. If the machine waits for a packet, a host
  service or a page that the host still has to read in, time can be skipped meanwhile, and the wait can time out.
- **That steps keep timers on time.** In steps of up to 400 s a hop passes timers by intent. They go off late, and
  none is lost. What is said above of how late a timer is holds for hops from timer to timer.
- **That a timer is exact to the microsecond.** It is late by what a hop takes, and more on a busy host.
- **That each race was seen to happen.** No check puts an event into a chosen gap. prove/clocks counts what is lost in
  runs of up to some 100,000 hops. That was on GitHub's runners only, and the results do not say whether APICv was on
  there. For the rest there is the argument above.
