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
import signal
import subprocess
import tarfile
import tempfile
import time
import unittest

HERE = pathlib.Path(__file__).resolve().parent.parent
GIB = 1 << 30
VMM = b"#!/bin/sh\n[ ! -e $0.broken ] || { echo 'GLIBC_2.99 not found'; exit 1; }\n"
STOCK = "5" * 64

# What is not here is an error: so it is seen that ./try needs no jq and no gcc.
REAL = (
    "awk basename bash cut date dirname env flock grep gzip head id mkdir mktemp mv python3 rm sed sh"
    " seq sha256sum sleep sort ssh-keygen tail tar tee timeout tr true"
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
"-k -n true") exit $FORGETS ;;
"test -c /dev/kvm") exit $NO_KVM ;;
"test -e /var/lib/virtax" | "test -e /var/lib/virtax/installed-server-version-worker") [ -n "$HAS$SOMETHING" ] ;;
"head -n 1 /var/lib/virtax/installed-server-version-worker") [ -n "$HAS" ] && echo "$HAS" ;;
"grep -qs put_away /etc/virtax/worker.toml") exit $PUTS_NONE_AWAY ;;
"grep -qsx "*) exit $IS_FOREIGN ;;
"cat /etc/virtax/storage.toml") echo "local = \\"$STORAGE\\"" ;;
"test -d $STORAGE") [ -n "$STORAGE" ] ;;
"cat /etc/virtax/worker.env") echo "VIRTAX_WORKER_ARGS=\\"--outside eth0$WORKER_ARGS --network\\"" ;;
"test -d "*) [ "$3" = "$SCRATCH" ] ;;
"df "*) [ "${!#}" = "$STORAGE" ] || [ "${!#}" = "$SCRATCH" ] || [ "${!#}" = /var/lib ] || { echo "nobody has its disks in ${!#}" >&2; exit 1; } ;;&
"df -B1 --output=size "*) echo "1B-blocks"; echo "$SIZE" ;;
"df -B1 --output=avail /var/lib") echo Avail; echo "$FREE" ;;
"df -B1 --output=avail $SCRATCH") echo Avail; echo "$SCRATCH_FREE" ;;
"df -B1 --output=avail "*) echo Avail; echo "$STORAGE_FREE" ;;
"awk -v file="*) echo "$STOCK" ;;
"sha256sum /usr/local/bin/virtax-vmm") echo "$IN_PLACE  virtax-vmm" ;;
"sha256sum "*) exec "$@" ;;
"rm -f /run/virtax/skip-faults" | "-n rm -f /run/virtax/skip-faults") ;;
"rm -f /usr/local/bin/virtax-vmm.new" | "rm -rf /var/lib/later") ;;
*) echo "sudo $*" >> "$CHANGED"; exit 99 ;;
esac""",
    "vx": """case "$*" in
"node list --json") [ -n "$NODES" ] || { echo '{"reason": "refused"}' >&2; exit 5; }; echo "$NODES" ;;
"cluster pool --json") echo "$POOL" ;;
"machine list --json") echo "$MACHINES" ;;
"machine list --label later.proof=try --json") [ -n "$MADE" ] || exit 5; echo "$MADE" ;;
*" list --label later.proof="*) kind=$1; echo "{\\"${kind}s\\": []}" ;;
*) echo "vx $*" >> "$CHANGED"; exit 99 ;;
esac""",
    "curl": """[ -z "$UNREACHED" ] || { echo "curl: (22) The requested URL returned error: 404" >&2; exit 22; }
while [ $# -gt 0 ] && [ "$1" != -o ]; do shift; done
[ $# = 0 ] || exec /bin/cp "$ARCHIVE" "$2"
echo "curl, for the installer" >> "$CHANGED"; exit 2""",
    "sshd": "exit 99",
    "pgrep": "exit 1",
    "ssh-keyscan": """echo "# $1:22 SSH-2.0" >&2; echo "$1 ssh-ed25519 AAAAhost" """,
}


def node(name, kind, **more):
    return {"name": name, "kind": kind, "health": "alive"} | more


def nodes(*workers):
    members = [node(name, "worker") for name in workers] + [node("ingress-0", "ingress")]
    return json.dumps({"controls": [node("ctl-0", "control")], "members": members})


def pool(used):
    volume = {"volume": "local", "size": 16 * GIB, "handed": 16 * GIB, "used": used, "by": []}
    return json.dumps({"reserve": 8 * GIB, "volumes": [volume]})


def machines(*all_of_them):
    found = [{"id": f"mch_{name}", "name": name, "phase": phase, "wanted": wanted} for name, phase, wanted in all_of_them]
    return json.dumps({"machines": found})


FIT = {
    "ARCH": "x86_64", "KERNEL": "6.17.0-5-generic", "CLOCK": "tsc", "RP_FILTER": "2", "ASKS": "0", "FORGETS": "0",
    "NO_KVM": "0", "STORAGE": "/var/lib/virtax/storage", "MADE": machines(),
    "HAS": "0.1.17", "SOMETHING": "", "PUTS_NONE_AWAY": "1", "IS_FOREIGN": "1", "UNREACHED": "",
    "NODES": nodes("worker-0"), "POOL": pool(4 * GIB), "MACHINES": machines(("web", "running", "running"), ("old", "hibernated", "hibernated")),
    "SIZE": str(100 * GIB), "FREE": str(50 * GIB), "STORAGE_FREE": str(50 * GIB), "WORKER_ARGS": "",
    "SCRATCH": "/var/lib/virtax/worker/scratch", "SCRATCH_FREE": str(50 * GIB), "STOCK": STOCK, "IN_PLACE": STOCK,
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
        for name in ("prove", "tools", "patches"):
            shutil.copytree(HERE / name, self.repo / name)
        (self.repo / "vmm").mkdir()
        for name in ("try", "later"):
            shutil.copy2(HERE / name, self.repo / name)
        self.real(*REAL)
        for name, does in STAND_INS.items():
            self.program(name, does)
        self.archive = self.root / "archive"
        self.packed = self.pack({"virtax-vmm": VMM, "ticks": b"", "reads": b""})
        self.lock(self.packed)

    def real(self, *names):
        for name in names:
            (self.bin / name).symlink_to(shutil.which(name))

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

    def lock(self, archive_sum, release="0.1.17"):
        (self.repo / "vmm" / f"{release}.lock").write_text(
            f"virtax={release}\narchive=https://github.com/someone/later/releases/download/vmm-1/later-vmm-x86_64.tar.gz\n"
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

    def installation(self, release):
        """What an installation of it by ./try, which did not come to its end, has left in its folder."""
        (self.home / "later-virtax").mkdir(exist_ok=True)
        (self.home / "later-virtax" / "cluster.toml").write_text(f'[release]\nurl = "u"\nversion = "{release}"\n')

    def builder(self, fits):
        """All that a build needs, as far as it can be stood in for, with a git that says so whether a patch fits."""
        self.real("cp", "find", "install", "touch")
        (self.home / "vmm").write_bytes(VMM)
        self.program("make", "exit 99")
        self.program("zig", "echo 0.17.1")
        self.program("cargo", '[ "$1" != build ] || { mkdir -p target/release && cp "$HOME/vmm" target/release/virtax-vmm; }')
        self.program("gcc", 'while [ "$1" != -o ]; do shift; done; echo > "$2"')
        self.program("git", f"""case "$*" in
"clone "*)
    [ ! -e "${{!#}}" ] || {{ echo "fatal: destination path '${{!#}}' already exists" >&2; exit 128; }}
    mkdir -p "${{!#}}/.git"
    sed 's/.* --branch \\([^ ]*\\) .*/\\1/' <<< "$*" > "${{!#}}/.git/at" ;;
*" describe "*) cat "$2/.git/at" ;;
*" apply --check "*) {fits} ;;
esac""")
        # Where a kernel's headers are is not for a stand-in to say.
        text = (self.repo / "try").read_text()
        (self.repo / "try").write_text(text.replace("/lib/modules/$(uname -r)/build", str(self.root)))

    def refused(self, sentence, *words, **wrong):
        there = list(self.home.iterdir())
        ran = self.run_try(*words, **wrong)
        self.assertEqual((ran.stderr, ran.returncode), (sentence + "\n", 2), ran.stdout)
        self.assertEqual(ran.stdout, "")
        self.assertFalse(self.changed.exists(), "it changed the server first")
        self.assertEqual(list(self.home.iterdir()), there)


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

    def test_a_sudo_that_asks_and_was_given_its_password(self):
        """That is enough for ./try, and not for the installer, which signs in anew."""
        name = subprocess.run(["id", "-un"], capture_output=True, text=True, check=True).stdout.strip()
        self.refused(
            "sudo asks for a password here, and virtax's installer, which signs in over ssh, cannot give one:"
            f" give {name} NOPASSWD in /etc/sudoers.d first",
            "--install", **EMPTY, FORGETS="1",
        )
        self.assertIn("It will now", self.run_try(FORGETS="1").stdout)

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

    def test_a_release_of_virtax_that_vmm_does_not_name(self):
        """A newer one, and an older one."""
        self.lock(self.packed, "0.1.9")
        for has in ("0.1.18", "0.1.1"):
            with self.subTest(has):
                self.refused(
                    f"this server runs virtax {has}, and there is a patched virtax-vmm here for virtax 0.1.9 and 0.1.17"
                    f" only: ./try --build builds one for {has} from its source, if the patches fit it",
                    HAS=has,
                )

    def test_a_virtax_that_is_not_a_release(self):
        """There is no source under its name, so that --build is no way on."""
        says = "virtax {} is not a release, and ./try is for releases only, such as 0.1.17"
        for has in ("0.0.0-preview.nets.20261222T1010.g0123456789ab", "0.0.0-20261222.g0123456789ab"):
            for words in ((), ("--build",)):
                with self.subTest(has=has, words=words):
                    self.refused(says.format(f"{has}, which this server runs,"), *words, HAS=has)
        for asked in ("latest", "v0.1.17"):
            with self.subTest(asked=asked):
                self.refused(says.format(asked), "--install", **EMPTY, VIRTAX_VERSION=asked)

    def test_an_installation_of_a_release_that_vmm_does_not_name(self):
        """Asked for, or begun by an earlier ./try --install --build."""
        says = (
            "there is a patched virtax-vmm here for virtax 0.1.17 only: ./try --install --build builds one for 0.1.18"
            " from its source, if the patches fit it"
        )
        self.refused(says, "--install", **EMPTY, VIRTAX_VERSION="0.1.18")
        self.installation("0.1.18")
        self.refused(says, "--install", HAS="0.1.18", NODES="", SOMETHING="yes")

    def test_an_installation_where_something_of_virtax_is(self):
        self.refused(
            "there is something of virtax on this server, in /var/lib/virtax, and ./try --install is for an empty one",
            "--install", **EMPTY, SOMETHING="yes",
        )

    def test_an_installation_that_did_not_come_to_its_end(self):
        """Stopped before the worker was there, or after its record was written."""
        self.installation("0.1.17")
        for has in ("", "0.1.17"):
            with self.subTest(has=has):
                self.refused(
                    "an installation of virtax was begun here and did not come to its end: ./try --install goes on with it",
                    HAS=has, NODES="", SOMETHING="yes",
                )

    def test_an_installation_where_no_one_can_sign_in(self):
        (self.bin / "sshd").unlink()
        self.refused(
            "there is no ssh server here, and virtax's installer signs in over ssh: apt install openssh-server",
            "--install", **EMPTY,
        )

    def test_no_vx(self):
        (self.bin / "vx").unlink()
        self.refused(
            "there is no vx on the PATH here, and ./try does everything by it: put it there, and set VIRTAX_API and"
            " VIRTAX_API_KEY"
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
        self.refused(
            "virtax's pool has 11 GiB free, and ./try needs 4 GiB above the 8 GiB that virtax keeps for what is new",
            POOL=pool(5 * GIB),
        )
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

    def test_disks_in_another_place(self):
        self.refused(
            "/data has 23 GiB free, and ./try needs 4 GiB above the 20 GiB that virtax keeps free",
            STORAGE="/data", STORAGE_FREE=str(23 * GIB),
        )
        self.refused("/etc/virtax/storage.toml does not say where virtax has its disks here", STORAGE="")

    def test_too_little_room_where_disks_are_made_from_images(self):
        """Virtax waits there without end for that room from 0.1.22 on."""
        few = {"SCRATCH_FREE": str(23 * GIB)}
        says = "{} has 23 GiB free, and ./try needs 4 GiB above the 20 GiB that virtax keeps free"
        for release in ("0.1.21", "0.1.22", "0.1.100"):
            self.lock(self.packed, release)
        self.assertIn("It will now", self.run_try(HAS="0.1.21", **few).stdout)
        for release in ("0.1.22", "0.1.100"):
            with self.subTest(release):
                self.assertIn("It will now", self.run_try(HAS=release).stdout)
                self.changed.unlink(missing_ok=True)
                self.refused(says.format("/var/lib/virtax/worker/scratch"), HAS=release, **few)
        self.refused(says.format("/data/made"), HAS="0.1.22", WORKER_ARGS=" --scratch /data/made", SCRATCH="/data/made", **few)
        self.refused(says.format("/data/made"), HAS="0.1.22", WORKER_ARGS=" --scratch=/data/made", SCRATCH="/data/made", **few)
        # It is made with the first disk: until then the folder counts that it will be in.
        self.refused(says.format("/data"), HAS="0.1.22", WORKER_ARGS=" --scratch /data/a/b", SCRATCH="/data", **few)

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
        self.refused(f"what came from {where} is not the file that vmm/0.1.17.lock names")

    def test_a_folder_with_another_virtax_vmm(self):
        (self.root / "virtax-vmm").write_bytes(VMM + b"\n")
        self.refused(f"{self.root}/virtax-vmm is not the one that vmm/0.1.17.lock names", LATER_VMM=str(self.root))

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

    def test_a_build_that_fails(self):
        """It gets to where the source is fetched, also in a clone that is new."""
        self.builder("true")
        self.program("git", 'echo "git $*" >&2; exit 128')
        ran = self.run_try("--build", HAS="0.1.18")
        self.assertRegex(ran.stderr, "git clone .* --branch v0.1.18 ")
        self.assertTrue(ran.stderr.endswith("the build failed, and nothing was changed on this server\n"), ran.stderr)
        self.assertEqual(ran.returncode, 2)
        self.assertFalse(self.changed.exists())

    def test_a_build_that_is_stopped(self):
        """Also where the program that runs just then ends well all the same, as one does that was about to end."""
        self.builder("true")
        self.program("cargo", """echo "$1" >> "$HOME/cargo"
trap '' INT
sleep 1
[ "$1" != build ] || { mkdir -p target/release && cp "$HOME/vmm" target/release/virtax-vmm; }""")
        env = FIT | {"PATH": str(self.bin), "HOME": str(self.home), "CHANGED": str(self.changed)}
        with subprocess.Popen(
            [self.repo / "try", "--build"], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, start_new_session=True,
        ) as ran:
            until = time.monotonic() + 30
            while not (self.home / "cargo").exists() and time.monotonic() < until:
                time.sleep(0.05)
            time.sleep(0.2)
            os.killpg(ran.pid, signal.SIGINT)
            said = ran.communicate(timeout=60)[0]
        self.assertEqual((ran.returncode, (self.home / "cargo").read_text()), (130, "clean\n"), said)
        self.assertFalse(self.changed.exists(), said)

    def test_a_build_for_a_release_that_the_patches_do_not_fit(self):
        """The second one must not stumble over what the first has left."""
        self.builder("exit 1")
        for _ in range(2):
            ran = self.run_try("--build", HAS="0.1.99")
            self.assertEqual(ran.returncode, 2)
            self.assertEqual(
                ran.stderr.splitlines(),
                ["it does not fit v0.1.99", "the patches do not fit virtax 0.1.99, and nothing was changed on this server:"
                 " ./try --install puts 0.1.17 on an empty one"],
            )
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
        begun = {"NODES": "", "SOMETHING": "yes"}
        for words, wrong, installs in (
            ((), {}, False), (("--install",), EMPTY, True), (("--install",), {}, False), (("--install",), begun, True)
        ):
            if wrong is begun:
                self.installation("0.1.17")
            with self.subTest(words=words, installs=installs):
                ran = self.run_try(*words, **wrong)
                self.assertEqual(ran.returncode, 1, ran.stderr)
                self.assertEqual("  - install virtax 0.1.17" in ran.stdout, installs)
                for says in ("in the place of /usr/local/bin/virtax-vmm", "./try undo takes it back.", "did not come to its end"):
                    self.assertIn(says, ran.stdout)
                self.assertTrue(self.changed.exists())

    def test_each_release_has_a_virtax_vmm_of_its_own(self):
        self.lock(self.packed, "0.1.18")
        self.lock("0" * 64, "0.1.17")
        self.assertIn("is not the file that vmm/0.1.17.lock names", self.run_try(HAS="0.1.17").stderr)
        self.assertIn("virtax 0.1.18, ", self.run_try(HAS="0.1.18").stdout)

    def test_which_release_is_installed(self):
        """The newest, or the one that is asked for; and the one that was begun, whatever has come since."""
        for release in ("0.1.9", "0.1.18"):
            self.lock(self.packed, release)
        for release, wrong in (("0.1.18", {}), ("0.1.18", {"VIRTAX_VERSION": ""}), ("0.1.9", {"VIRTAX_VERSION": "0.1.9"})):
            with self.subTest(wrong=wrong):
                self.assertIn(f"  - install virtax {release} by ", self.run_try("--install", **EMPTY, **wrong).stdout)
        self.installation("0.1.17")
        ran = self.run_try("--install", **EMPTY, VIRTAX_VERSION="0.1.18", SOMETHING="yes")
        self.assertIn("  - install virtax 0.1.17 by ", ran.stdout, ran.stderr)

    def test_an_installation_by_somebody_else_after_ours_failed(self):
        self.lock(self.packed, "0.1.18")
        self.installation("0.1.17")
        self.assertIn("virtax 0.1.18, ", self.run_try(HAS="0.1.18").stdout)
        said = self.run_try("undo", HAS="0.1.18").stdout
        self.assertIn("Nothing of ./try is left in virtax", said)
        self.assertNotIn("What ./try --install put here", said)

    def test_a_build_is_for_the_release_that_is_here(self):
        self.builder("true")
        for has in ("0.1.17", "0.1.18"):
            ran = self.run_try("--build", HAS=has)
            self.assertIn(f"virtax {has}, ", ran.stdout, ran.stderr)
            self.assertEqual((self.repo / ".target" / f"built-{has}" / "release").read_text(), f"{has}\n")
            [tree] = (self.repo / ".target").glob(f"virtax-{has}-????????")
            self.assertEqual((tree / ".git" / "at").read_text(), f"v{has}\n")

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

    def test_undo_after_virtax_was_upgraded(self):
        """Then its installer has put its own virtax-vmm in place, and vmm/ may not name the release."""
        self.installation("0.1.17")
        (self.home / "later-virtax" / "env").touch()
        ran = self.run_try("undo", HAS="0.1.99", STOCK="9" * 64, IN_PLACE="9" * 64, IS_FOREIGN="0")
        self.assertEqual((ran.returncode, ran.stderr), (0, ""))
        self.assertIn("in place: 9999999999999999, as virtax's installer put it there", ran.stdout)
        self.assertIn("  - virtax 0.1.99: its programs", ran.stdout)
        self.assertFalse(self.changed.exists())

    def test_undo_waits_for_one_that_was_stopped_and_clears_up(self):
        with self.held(2):
            self.assertEqual(self.run_try("undo", **EMPTY).returncode, 0)

    def test_undo_says_that_an_installation_did_not_come_to_its_end(self):
        self.installation("0.1.17")
        for has in ("", "0.1.17"):
            ran = self.run_try("undo", HAS=has, NODES="", SOMETHING="yes")
            self.assertEqual((ran.returncode, ran.stderr), (0, ""))
            self.assertIn("did not come to its end: ./try --install goes on with it.", ran.stdout)
            self.assertIn("  - virtax 0.1.17, as far as it came: ", ran.stdout)
        self.assertFalse(self.changed.exists())

    def test_virtax_s_own_vmm_is_given_back_whatever_else_stays(self):
        """When vx does not answer, and when `later rm` fails: then the machine
        is let be too, by which what later made of it is found again."""
        made = {"id": "mch_1", "name": "node-10.8.0", "labels": {"later.made": "machine:node-10.8.0"}}
        (self.repo / "later").write_text("#!/bin/sh\necho \"its net is in use: $*\"\nexit 3\n")
        for listed, says in (("", "all that ./try made"), (json.dumps({"machines": [made]}), "what later made from mch_1")):
            with self.subTest(says):
                ran = self.run_try("undo", MADE=listed)
                self.assertEqual(ran.returncode, 1)
                self.assertIn(f"this stays in virtax: {says}", ran.stderr)
                self.assertIn("in place: 5555555555555555, as virtax's installer put it there", ran.stdout)
                self.assertNotIn("Nothing of ./try is left", ran.stdout)
        self.assertIn("its net is in use: rm mch_1", ran.stderr)
        self.assertFalse(self.changed.exists())


class Shared(Server):
    """What ./try has from prove/lib.sh."""

    def by_lib(self, does, **more):
        env = FIT | {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.home), "CHANGED": str(self.changed)} | more
        words = ["bash", "-c", f'. "$0/prove/lib.sh"; {does}', self.repo]
        return subprocess.Popen(words, env=env, stdout=subprocess.PIPE, text=True, start_new_session=True)

    def test_what_a_user_made_of_a_thing_of_ours_is_not_ours(self):
        found = [
            {"id": "mch_1", "name": "node", "labels": {"later.made": "machine:node"}},
            # From a point of it, and from a point of that one.
            {"id": "mch_2", "name": "web", "labels": {"later.made": "machine:node"}},
            {"id": "mch_3", "name": "", "labels": {"later.made": "point:node"}},
            # Made by a group without lib.sh.
            {"id": "mch_4", "name": "look", "labels": {}},
        ]
        with self.by_lib("label=later.proof=try; made machine", MADE=json.dumps({"machines": found})) as ran:
            self.assertEqual(ran.communicate(timeout=60)[0], "mch_1 mch_4\n")

    def test_what_has_a_limit_heeds_a_ctrl_c_too(self):
        """A terminal sends it to the group of processes that is in front."""
        with self.by_lib("trap 'exit 130' INT; echo; timeout 60 sleep 60") as ran:
            ran.stdout.readline()
            time.sleep(1)
            began = time.monotonic()
            os.killpg(ran.pid, signal.SIGINT)
            self.assertEqual(ran.wait(timeout=90), 130)
            self.assertLess(time.monotonic() - began, 30)

    def test_a_build_is_proved_on_the_release_that_it_is_for(self):
        """On no other, and on none when it does not say which one that is."""
        vmm, release = self.root / "virtax-vmm", self.root / "release"

        def proved():
            does = f'cd "$HOME"; exec "$0/prove/on-ci" clocks 1 "{vmm}" 2>&1'
            with self.by_lib(does, VIRTAX_VERSION="0.1.17") as ran:
                return ran.communicate(timeout=60)[0], ran.returncode

        self.assertEqual(
            proved(), (f"{release} is missing, which says for which release of virtax {vmm} was built\n", 2)
        )
        release.write_text("0.1.18\n")
        self.assertEqual(proved(), (f"{vmm} is for virtax 0.1.18, and not for 0.1.17\n", 2))
        self.assertFalse(self.changed.exists())
        release.write_text("0.1.17\n")
        self.assertIn("== virtax\n", proved()[0])
        self.assertIn("curl, for the installer", self.changed.read_text())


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


class Locks(unittest.TestCase):
    def test_each_is_called_by_the_release_that_it_is_for(self):
        locks = sorted((HERE / "vmm").iterdir())
        self.assertTrue(locks)
        for lock in locks:
            with self.subTest(lock.name):
                lines = lock.read_text(encoding="utf-8").splitlines()
                says = dict(line.split("=", 1) for line in lines if not line.startswith("#"))
                self.assertEqual(lock.name, says["virtax"] + ".lock")
                self.assertRegex(says["archive"], f"^https://.*/vmm-{says['archive_sha256'][:8]}/later-vmm-x86_64.tar.gz$")
                for name in ("archive_sha256", "vmm_sha256"):
                    self.assertRegex(says[name], "^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
