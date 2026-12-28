# Development

## Test without virtax

```sh
python3 -m unittest discover -s tests   # all tests; no KVM, no virtax, no packages
tools/table --check                     # results/README.md says what the rows in results/ say
tools/summary --check                   # and so does results/summary.json, for a picture and for the page of the film
tools/draw --check                      # the pictures in docs/diagrams are what tools/draw draws
```

`tests/fake_vx.py` stands in for `vx`, so that `later` can be tested on any machine with Python 3 and Linux.

## Build the patched virtax-vmm

You need Linux on x86-64, git, curl, make, gcc, Rust by `rustup`, the headers of the running kernel, and some seven minutes.
The tests need `erofs-utils` as well. Zig is fetched if it is missing.

```sh
tools/build DIR OUT           # builds virtax-vmm to OUT; clones virtax to DIR and patches it, if DIR is not there
tools/build DIR OUT --test    # and runs its tests, some of which need /dev/kvm
tools/patches apply DIR       # puts the patches on a clean tree of virtax
tools/patches export          # writes patches/ anew from the commits in .virtax
```

After a change in `patches/` give `tools/build` a new DIR. `export` reads them from `.virtax`, a clone of virtax with the
patches as commits; with another release checked out there it changes nothing. With `VIRTAX_VERSION=0.1.22`, and that
release's commits checked out, it writes anew what is in `patches/0.1.22/`, and nothing else.

`tools/build` and `apply` take virtax 0.1.17, or another release by `VIRTAX_VERSION=0.1.23`. On a server with virtax,
`./try --build` builds the program and puts it in place.

## What a push is checked by

A push to `main` or to a branch `wip-...` runs the job `quick` of [prove.yml](../.github/workflows/prove.yml). It runs
the tests, which also look at the pictures and at each link from page to page, and checks the table and its summary, the syntax of the
scripts, the C programs, and that the patches fit each release that has a lock in [vmm/](../vmm). It needs no KVM and
builds no vmm.

Everything else is started by hand:

| Workflow | What it does |
|---|---|
| `prove` | builds the patched program, and runs groups of [prove/](../prove), each round on a fresh machine; `clocks+speed` puts two groups on one |
| `release` | packs the program of a `prove` run and makes a GitHub release |
| `try` | runs `./try`, `./try undo` and what can go wrong, on each release, and the README's own commands on the newest |
| `patches` | builds the tree after each single patch |
| `without virtax` | shows the two faults in plain Docker; also when its files change |

## Add a check

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/data-flow-dark.svg">
  <img src="diagrams/data-flow.svg" width="960" alt="How a round is judged and kept.">
</picture>

1. Write a group in [prove/](../prove). It makes machines with the functions of `prove/lib.sh` and adds a line to its report for
   each run.
2. Plant a fault that it has to notice. A check that cannot fail proves nothing.
3. Name its runs in `RUNS` of [prove/judge.py](../prove/judge.py), give it a function there that `verdict` knows, with a test,
   and limits in [prove/bars.json](../prove/bars.json). [tools/table](../tools/table) says in words what had to hold.
4. Run it by the workflow `prove`. Put the file of rows that it leaves into [results/](../results) whole, also if a round
   failed, run `tools/table` and `tools/summary`, and then `tools/draw`.

`later` never plants a fault. [prove/order.py](../prove/order.py) does, with code of its own for the protocol, so that the two
check each other.

## Change a picture

[tools/draw](../tools/draw) draws every picture in [docs/diagrams](diagrams), once for a light and once for a dark page, with
Python's standard library. The figures of `fifty-days` come from `results/summary.json`. Edit the picture's function, run `tools/draw`, and look at both files. It stops when a word does not
fit its box.

## Style

- `later` stays one file that needs nothing but Python 3.
- Say what was measured and where. What was not tried is said to be so.
- A round that failed is kept, with the reason.
