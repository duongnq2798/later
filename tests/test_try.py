"""./try must refuse a server that is not fit for it, with one sentence for
each thing that is in the way, and must have changed nothing by then.

A copy of ./try runs in a folder of its own, by programs that stand in for the
server's: they answer as a server does that is fit, but for the one thing that
a test puts wrong, and they note whatever would change the server."""

import contextlib
import hashlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import tarfile
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent.parent
GIB = 1 << 30
VMM = b"#!/bin/sh\n[ ! -e $0.broken ] || { echo 'GLIBC_2.99 not found'; exit 1; }\n"
STOCK = "5" * 64

# What is not here is an error: so it is seen that ./try needs no jq and no gcc.
REAL = (
    "awk basename bash cut date dirname env flock grep gzip head id mkdir mktemp mv python3 rm sed sh"
    " sha256sum sleep sort ssh-keygen tail tar tee timeout tr"
).split()

STAND_INS = {
    "uname": 'case $1 in -m) echo "$ARCH" ;; -r) echo "$KERNEL" ;; esac',
    "cat": """case ${1:-} in
/sys/devices/system/clocksource/*) echo "$CLOCK" ;;
/proc/sys/net/*) echo "$RP_FILTER" ;;
*) exec /bin/cat "$@" ;;
esac""",
    "sudo": """case "$*" in
"-n true") exit $ASKS ;;
"test -c /dev/kvm") exit $NO_KVM ;;
"test -e /var/lib/virtax" | "test -e /var/lib/virtax/installed-server-version-worker") [ -n "$HAS$SOMETHING" ] ;;
"head -n 1 /var/lib/virtax/installed-server-version-worker") [ -n "$HAS" ] && echo "$HAS" ;;
"grep -qs put_away /etc/virtax/worker.toml") exit $PUTS_NONE_AWAY ;;
"grep -qsx "*) exit $IS_FOREIGN ;;
"df -B1 --output=size "*) echo "1B-blocks"; echo "$SIZE" ;;
"df -B1 --output=avail /var/lib") echo Avail; echo "$FREE" ;;
"df -B1 --output=avail "*) echo Avail; echo "$STORAGE_FREE" ;;
"awk -v file="*) echo "$STOCK" ;;
"sha256sum /usr/local/bin/virtax-vmm") echo "$IN_PLACE  virtax-vmm" ;;
"sha256sum "*) exec "$@" ;;
"rm -f /run/virtax/skip-faults" | "-n rm -f /run/virtax/skip-faults") ;;
*) echo "sudo $*" >> "$CHANGED"; exit 99 ;;
esac""",
    "vx": """case "$*" in
"cluster version --json") echo "{\\"build\\": \\"b\\", \\"rules\\": $RULES}" ;;
"node list --json") [ -n "$NODES" ] || { echo '{"reason": "refused"}' >&2; exit 5; }; echo "$NODES" ;;
"machine list --json") echo "$MACHINES" ;;
*) echo "vx $*" >> "$CHANGED"; exit 99 ;;
esac""",
    "curl": """[ -z "$UNREACHED" ] || { echo "curl: (22) The requested URL returned error: 404" >&2; exit 22; }
while [ $# -gt 0 ] && [ "$1" != -o ]; do shift; done
[ $# = 0 ] || exec /bin/cp "$ARCHIVE" "$2"
echo "curl, for the installer" >> "$CHANGED"; exit 2""",
    "sshd": "exit 99",
    "ssh-keyscan": """echo "# $1:22 SSH-2.0" >&2; echo "$1 ssh-ed25519 AAAAhost" """,
}


def node(name, kind, **more):
    return {"name": name, "kind": kind, "health": "alive"} | more


def nodes(*workers, free=16 * GIB):
    members = [node(name, "worker", poolFree=free) for name in workers] + [node("ingress-0", "ingress")]
    return json.dumps({"controls": [node("ctl-0", "control")], "members": members})


def machines(*all_of_them):
    found = [{"id": f"mch_{name}", "name": name, "phase": phase, "wanted": wanted} for name, phase, wanted in all_of_them]
    return json.dumps({"machines": found})


FIT = {
    "ARCH": "x86_64", "KERNEL": "6.17.0-5-generic", "CLOCK": "tsc", "RP_FILTER": "2", "ASKS": "0", "NO_KVM": "0",
    "HAS": "0.1.17", "SOMETHING": "", "RULES": "9", "PUTS_NONE_AWAY": "1", "IS_FOREIGN": "1", "UNREACHED": "",
    "NODES": nodes("worker-0"), "MACHINES": machines(("web", "running", "running"), ("old", "hibernated", "hibernated")),
    "SIZE": str(100 * GIB), "FREE": str(50 * GIB), "STORAGE_FREE": str(50 * GIB), "STOCK": STOCK, "IN_PLACE": STOCK,
}
EMPTY = {"HAS": "", "NODES": ""}  # A server without virtax.


@unittest.skipIf(os.name == "nt", "Windows starts no script from a PATH, and ./try is for Linux")
class Server(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        self.repo, self.bin, self.home = (self.root / name for name in ("later", "bin", "home"))
        self.changed = self.root / "changed"
        for made in (self.repo, self.bin, self.home):
            made.mkdir()
        shutil.copytree(HERE / "prove", self.repo / "prove")
        for name in ("try", "later"):
            shutil.copy2(HERE / name, self.repo / name)
        for name in REAL:
            (self.bin / name).symlink_to(shutil.which(name))
        for name, does in STAND_INS.items():
            self.program(name, does)
        self.archive = self.root / "archive"
        self.lock(self.pack({"virtax-vmm": VMM, "ticks": b"", "reads": b""}))

    def program(self, name, does):
        (self.bin / name).write_text(f"#!/bin/bash\n{does}\n")
        (self.bin / name).chmod(0o755)

    def pack(self, files):
        """An archive as tools/pack makes them, and its sum."""
        with tarfile.open(self.archive, "w:gz") as archive:
            for name, holds in files.items():
                about = tarfile.TarInfo(f"later-vmm-x86_64/{name}")
                about.size, about.mode = len(holds), 0o755
                archive.addfile(about, io.BytesIO(holds))
        return hashlib.sha256(self.archive.read_bytes()).hexdigest()

    def lock(self, archive_sum):
        (self.repo / "vmm.lock").write_text(
            "virtax=0.1.17\narchive=https://github.com/someone/later/releases/download/vmm-1/later-vmm-x86_64.tar.gz\n"
            f"archive_sha256={archive_sum}\nvmm_sha256={hashlib.sha256(VMM).hexdigest()}\n"
        )

    def run_try(self, *words, **wrong):
        env = FIT | wrong | {
            "PATH": str(self.bin), "HOME": str(self.home), "CHANGED": str(self.changed), "ARCHIVE": str(self.archive)
        }
        return subprocess.run(
            [self.repo / "try", *words], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60
        )

    @contextlib.contextmanager
    def held(self, seconds):
        """As if a ./try ran, for so long at most."""
        ran = ["flock", "--no-fork", self.repo / "try", "sh", "-c", f"echo; exec sleep {seconds}"]
        with subprocess.Popen(ran, stdout=subprocess.PIPE) as other:
            other.stdout.readline()
            try:
                yield
            finally:
                other.kill()

    def refused(self, sentence, *words, **wrong):
        ran = self.run_try(*words, **wrong)
        self.assertEqual((ran.stderr, ran.returncode), (sentence + "\n", 2), ran.stdout)
        self.assertEqual(ran.stdout, "")
        self.assertFalse(self.changed.exists(), "it changed the server first")
        self.assertEqual(list(self.home.iterdir()), [])


class Refusals(Server):
    def test_a_program_that_is_not_here(self):
        for program in ("sudo", "curl", "python3"):
            with self.subTest(program):
                (self.bin / program).rename(self.root / program)
                self.refused(f"there is no {program} here, and ./try needs it: apt install {program}")
                (self.root / program).rename(self.bin / program)

    def test_another_processor(self):
        self.refused("this server is aarch64, and only the time of x86-64 machines can be skipped", ARCH="aarch64")

    def test_a_sudo_that_asks(self):
        self.refused("sudo asks for a password here: run sudo -v, and then ./try again", ASKS="1")

    def test_no_kvm(self):
        self.refused("there is no /dev/kvm here, and virtax runs its machines by it", NO_KVM="1")

    def test_an_old_kernel(self):
        self.refused(
            "this server runs the kernel 6.8.0-90-generic, and virtax needs 6.17 or a later one", KERNEL="6.8.0-90-generic"
        )

    def test_a_clock_that_is_not_the_tsc(self):
        self.refused(
            "this server keeps its time by hpet and not by the TSC, and then no machine's time can be skipped", CLOCK="hpet"
        )

    def test_a_strict_rp_filter(self):
        self.refused(
            "net.ipv4.conf.all.rp_filter is 1, and then this server does not reach virtax's machines:"
            " sudo sysctl -w net.ipv4.conf.all.rp_filter=2 sets it until the next restart",
            RP_FILTER="1",
        )

    def test_no_virtax(self):
        self.refused(
            "there is no virtax worker on this server: on an empty Ubuntu server, ./try --install puts virtax 0.1.17"
            " there first",
            **EMPTY,
        )

    def test_another_release_of_virtax(self):
        begins = "this server runs virtax 0.1.18; the patched virtax-vmm here is built from 0.1.17. "
        back = (
            'Set version = "0.1.17" under [release] in your cluster.toml, stop or hibernate your machines, run'
            " virtax-install up cluster.toml, then ./try again. Or use an empty server: ./try --install"
        )
        self.refused(begins + back, HAS="0.1.18")
        self.refused(begins + back, "--install", HAS="0.1.18")

    def test_a_cluster_that_cannot_go_back(self):
        self.refused(
            "this server runs virtax 0.1.20; the patched virtax-vmm here is built from 0.1.17. Use an empty server:"
            " ./try --install",
            HAS="0.1.20", RULES="10",
        )

    def test_an_installation_where_something_of_virtax_is(self):
        self.refused(
            "there is something of virtax on this server, in /var/lib/virtax, and ./try --install is for an empty one",
            "--install", **EMPTY, SOMETHING="yes",
        )

    def test_an_installation_where_no_one_can_sign_in(self):
        (self.bin / "sshd").unlink()
        self.refused(
            "there is no ssh server here, and virtax's installer signs in over ssh: apt install openssh-server",
            "--install", **EMPTY,
        )

    def test_a_virtax_that_vx_does_not_reach(self):
        self.refused(
            "vx does not reach virtax from here, and ./try does everything by it: set VIRTAX_API and VIRTAX_API_KEY so"
            " that vx node list answers",
            NODES="",
        )

    def test_two_workers(self):
        self.refused(
            "this cluster has 2 workers, and ./try is for a server that is its only one", NODES=nodes("worker-0", "worker-1")
        )

    def test_memory_that_is_put_away(self):
        self.refused(
            "this worker puts its machines' memory away (put_away), and the time of such machines cannot be skipped",
            PUTS_NONE_AWAY="0",
        )

    def test_a_machine_that_changes_its_state(self):
        self.refused(
            "a machine is changing its state, and could be given a process that ./try ends: web is stopped and is to be"
            " running",
            MACHINES=machines(("web", "stopped", "running"), ("old", "stopped", "stopped")),
        )

    def test_too_little_room(self):
        self.refused("the worker's pool has 3 GiB free, and ./try needs 4 GiB", NODES=nodes("worker-0", free=3 * GIB))
        self.refused(
            "/var/lib/virtax/storage has 23 GiB free, and ./try needs 4 GiB above the 20 GiB that virtax keeps free",
            STORAGE_FREE=str(23 * GIB),
        )
        self.refused(
            "/var/lib/virtax/storage has 50 GiB free, and ./try needs 4 GiB above the 80 GiB that virtax keeps free",
            SIZE=str(4000 * GIB),
        )
        self.refused("/var/lib has 3 GiB free, and ./try needs 4 GiB", FREE=str(3 * GIB))
        self.refused("/var/lib has 6 GiB free, and ./try needs 7 GiB", "--install", **EMPTY, FREE=str(6 * GIB))

    def test_a_virtax_vmm_in_place_that_nobody_knows(self):
        self.refused(
            "/usr/local/bin/virtax-vmm is neither the one that virtax's installer put there nor one of ours: it is left alone",
            IN_PLACE="7" * 64,
        )

    def test_one_of_ours_in_place_and_no_copy_of_virtax_s(self):
        self.refused(
            "the copy of the installed virtax-vmm, /var/lib/later/virtax-vmm.stock, is missing or is another file.\n"
            "Once no machine runs here, virtax-install up puts the release's own back.",
            IN_PLACE="7" * 64, IS_FOREIGN="0",
        )

    def test_a_virtax_vmm_that_cannot_be_fetched(self):
        where = "https://github.com/someone/later/releases/download/vmm-1/later-vmm-x86_64.tar.gz"
        self.refused(f"{where} could not be fetched: curl: (22) The requested URL returned error: 404", UNREACHED="yes")

    def test_another_archive_than_was_locked(self):
        self.lock("0" * 64)
        where = "https://github.com/someone/later/releases/download/vmm-1/later-vmm-x86_64.tar.gz"
        self.refused(f"what came from {where} is not the file that vmm.lock names")

    def test_a_folder_with_another_virtax_vmm(self):
        (self.root / "virtax-vmm").write_bytes(VMM + b"\n")
        self.refused(f"{self.root}/virtax-vmm is not the one that vmm.lock names", LATER_VMM=str(self.root))

    def test_a_folder_without_the_programs_that_look_at_clocks(self):
        (self.root / "virtax-vmm").write_bytes(VMM)
        self.refused(f"{self.root} lacks ticks or reads, which look at a machine's clocks", LATER_VMM=str(self.root))

    def test_a_virtax_vmm_that_does_not_run_here(self):
        for name in ("virtax-vmm", "ticks", "reads"):
            (self.root / name).write_bytes(VMM)
            (self.root / name).chmod(0o755)
        (self.root / "virtax-vmm.broken").touch()
        self.refused("the patched virtax-vmm does not run on this server: GLIBC_2.99 not found", LATER_VMM=str(self.root))

    def test_a_build_without_what_it_needs(self):
        ran = self.run_try("--build")
        self.assertEqual((ran.stderr, ran.returncode), ("there is no git here, and ./try --build needs it\n", 2))
        self.assertIn("takes about 7 minutes", ran.stdout)
        self.assertFalse(self.changed.exists())

    def test_a_try_that_still_runs(self):
        with self.held(30):
            self.refused("another ./try still runs here: wait until it has ended, or end it")

    def test_a_word_it_does_not_know(self):
        ran = self.run_try("redo")
        self.assertEqual(ran.returncode, 2)
        self.assertIn("./try undo ", ran.stderr)
        self.assertFalse(self.changed.exists())


class Runs(Server):
    def test_a_server_that_is_fit_is_told_what_will_be_changed(self):
        """Then the first change follows, which fails here, and it says so."""
        for words, wrong, installs in (((), {}, False), (("--install",), EMPTY, True), (("--install",), {}, False)):
            with self.subTest(words=words, installs=installs):
                ran = self.run_try(*words, **wrong)
                self.assertEqual(ran.returncode, 1, ran.stderr)
                self.assertEqual("  - install virtax 0.1.17" in ran.stdout, installs)
                for says in ("in the place of /usr/local/bin/virtax-vmm", "./try undo takes it back.", "did not come to its end"):
                    self.assertIn(says, ran.stdout)
                self.assertTrue(self.changed.exists())

    def test_gh_fetches_what_curl_may_not(self):
        self.program("gh", 'echo "$*" > "$HOME/asked"; while [ "$1" != --output ]; do shift; done; exec /bin/cp "$ARCHIVE" "$2"')
        ran = self.run_try(UNREACHED="yes")
        self.assertIn("It will now", ran.stdout, ran.stderr)
        asked = (self.home / "asked").read_text().split()
        self.assertEqual(asked[:5], ["release", "download", "vmm-1", "--repo", "https://github.com/someone/later"])

    def test_there_is_nothing_to_undo(self):
        for _ in range(2):
            ran = self.run_try("undo", **EMPTY)
            self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        self.assertFalse(self.changed.exists())

    def test_undo_waits_for_one_that_was_stopped_and_clears_up(self):
        with self.held(2):
            self.assertEqual(self.run_try("undo", **EMPTY).returncode, 0)

    def test_what_is_left_when_virtax_is_not_reached_is_not_called_undone(self):
        ran = self.run_try("undo")
        self.assertEqual(ran.returncode, 1)
        self.assertNotIn("Nothing of ./try is left", ran.stdout)


class Key(Server):
    def test_the_key_of_the_installer_goes_without_a_trace(self):
        ssh, own = self.home / ".ssh", {"authorized_keys": "ssh-ed25519 AAAAmine me@home", "known_hosts": "h ssh-rsa AAAA\n"}
        ssh.mkdir()
        for name, holds in own.items():
            (ssh / name).write_text(holds)
        does = '. "$0/prove/lib.sh"; mkdir -p "$lab"; let_in 10.0.0.1; let_in 10.0.0.1; cp -r ~/.ssh ~/then; forget_key; ls "$lab"'
        env = FIT | {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.home), "CHANGED": str(self.changed)}
        ran = subprocess.run(["bash", "-c", does, self.repo], env=env, capture_output=True, text=True, timeout=60, check=True)
        self.assertEqual(ran.stdout, "")
        for name, holds in own.items():
            self.assertEqual((ssh / name).read_text().splitlines(), holds.splitlines())
            then = (self.home / "then" / name).read_text().splitlines()
            self.assertEqual(then[:1], holds.splitlines())
            self.assertEqual(len(then), 2)
            self.assertTrue(then[1].endswith(" later-try"))


if __name__ == "__main__":
    unittest.main()
