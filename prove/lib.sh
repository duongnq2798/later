# What the scripts of prove/ share; read with `.`, not run. Needs bash, curl,
# python3 and sudo.
#
# A function that fails ends the script, also when it is called as $(function).
set -Eeuo pipefail
shopt -s inherit_errexit
# Says where: a command that ran out of its time says nothing itself.
trap 'echo "failed at ${BASH_SOURCE[0]##*/}:$LINENO: $BASH_COMMAND" >&2' ERR

prove=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
installed=/usr/local/bin/virtax-vmm
# What virtax's installer wrote down of each program it put on this host: first
# the release, then a line for each file.
record=/var/lib/virtax/installed-server-version-worker
allow_faults=/run/virtax/skip-faults
# By this a script finds what it made, and takes away nothing else.
label=later.proof=$(basename "$0")
# vx is told where virtax is by the caller, or by what install_virtax left.
lab=${LAB:-$HOME/lab}
[ ! -f "$lab/env" ] || . "$lab/env"

say() { printf '\n== %s\n' "$*"; }
refuse() { printf '%s\n' "$@" >&2; exit 2; }
# In the terminal's own group, else a Ctrl-C does not reach what it runs. It
# returns, so that the trap above names the line that called it.
timeout() { command timeout --foreground "$@" || return; }

# field NAME[.NAME...]: what has this name in the JSON on standard input.
field() {
    python3 -c '
import json, sys
said = sys.stdin.read() or "nothing"
try:
    value = json.loads(said)
    for name in sys.argv[1].split("."):
        value = value[int(name) if name.isdigit() else name]
except (ValueError, LookupError):
    sys.exit(f"there is no {sys.argv[1]} in: {said}")
print(value)' "$1"
}

# object KEY=TEXT KEY:=JSON...: an object of these, on one line.
object() {
    python3 -c '
import json, sys
made = {}
for word in sys.argv[1:]:
    key, _, value = word.partition("=")
    try:
        made[key.removesuffix(":")] = json.loads(value) if key.endswith(":") else value
    except ValueError:
        sys.exit(f"{key[:-1]} is not JSON: {value!r}")
print(json.dumps(made))' "$@"
}

# soon SECONDS WHAT COMMAND...: waits until the command succeeds.
soon() {
    local latest=$((SECONDS + $1)) seconds=$1 what=$2
    shift 2
    until "$@" > /dev/null 2>&1; do
        [ $SECONDS -lt $latest ] || { echo "waited $seconds s in vain for $what" >&2; return 1; }
        sleep 0.3
    done
}

## The host's vmms

vmms() { pgrep -x virtax-vmm || true; }

# sum_of FILE: nothing when it cannot be read, as the program of a process that ended.
sum_of() { { sudo sha256sum "$1" 2> /dev/null || true; } | cut -c1-64; }

# stock_sum: of virtax's own virtax-vmm, as its installer wrote it down.
stock_sum() { sudo awk -v file="$installed" '$2 == file { print $1 }' "$record" 2> /dev/null || true; }

# holds_a_machine PID: a spare one, kept ready for the next machine, does not.
# grep reads to the end: were it to leave at the first match, ls would fail.
holds_a_machine() { { sudo ls -l "/proc/$1/fd" 2> /dev/null || true; } | grep kvm-vm > /dev/null; }

# holders: the processes that hold a machine, each on a line.
holders() {
    local pid
    for pid in $(vmms); do
        if holds_a_machine "$pid"; then echo "$pid"; fi
    done
}

# Between these the next machines run on virtax's own vmm, as those of a user who
# puts $VMM in its place later on. put_back is also for a script that is stopped.
take_out() {
    taken_out=yes
    bash "$prove/swap" out
}
put_back() {
    [ -z "${taken_out:-}" ] || bash "$prove/swap" in "$VMM"
    taken_out=
}

## Machines

# named KIND NAME: the words that give a thing its name and say whose it is.
named() { echo "--name $2 --label $label --label later.made=$1:$2"; }

network() { vx network create $(named network "$1") --json | field id; }

# filled DISK [SECONDS]: waits until what it is made from is in it. Since virtax 0.1.20
# that goes on while a registry is busy, and only the disk says so.
filled() {
    timeout "${2:-300}" vx disk wait "$1" > /dev/null || {
        echo "the disk $1 failed, or was not ready within ${2:-300} s:" >&2
        timeout 30 vx disk get "$1" >&2
        return 1
    }
}

# image NAME:TAG: a disk made from it.
image() {
    local id
    id=$(vx disk from-image "docker.io/library/$1" $(named disk "${1%%:*}") --json | field id)
    filled "$id"
    echo "$id"
}

# machine NAME DISK WORDS...: a machine on a copy of the disk, by vx's words.
machine() {
    local name=$1 from=$2 disk
    shift 2
    disk=$(vx disk copy "$from" $(named disk "$name") --json | field id)
    timeout 60 vx disk wait "$disk" > /dev/null
    timeout 90 vx machine create "$disk" $(named machine "$name") --wait --json "$@" | field id
}

# id_of NAME: of the machine that is called so. vx itself takes no names.
id_of() { vx machine list --name "$1" --json | field machines.0.id; }

# capture MACHINE: a point of it as it now is.
capture() {
    local id
    id=$(vx machine capture "$1" $(named point now) --json | field id)
    timeout 90 vx point wait "$id" > /dev/null
    echo "$id"
}

# copy_of POINT NAME NETWORK: a machine that goes on from the point, with its
# net card on NETWORK and no way out, as `later` makes them.
copy_of() {
    local disk
    disk=$(vx point get "$1" --json | field disks.0.disk)
    machine "$2" "$disk" --point "$1" --net "eth0=$3" --egress eth0=none
}

# inside MACHINE COMMAND...: what the command says in it, within 15 s or $limit.
# vx passes TERM on to the command and goes on waiting for it, for ever in a
# machine that a fault has wrecked: it has to be killed.
inside() {
    local machine=$1
    shift
    timeout -k 5 "${limit:-15}" vx machine exec "$machine" -- "$@"
}

# stop MACHINE: at once. One that a fault has ended is stopped already.
stop() { timeout 40 vx machine stop "$1" --force --wait > /dev/null || true; }

# away MACHINE: removes a stopped one and then its disks. From virtax 0.1.22 on
# a disk goes only once its worker has let go of it, a moment after its machine.
away() {
    local disks disk
    disks=$(timeout 60 vx machine remove "$1" --json | python3 -c 'import json, sys; print(*json.load(sys.stdin)["left"])')
    for disk in $disks; do soon 60 "the disk $disk to go" timeout 60 vx disk remove "$disk"; done
}

# tidy: takes away what this script made, and the leave to plant faults. It
# goes on whatever fails: it is what runs when something has failed.
tidy() {
    set +e
    trap - ERR
    local pass kind id found
    end_begun
    {
        sudo rm -f "$allow_faults"
        # Twice at least: what virtax was asked for just before may be there
        # only a moment later.
        for pass in 1 2 3 4 5; do
            found=
            for kind in machine point disk network; do
                for id in $(made "$kind"); do
                    found=yes
                    if [ "$kind" = machine ]; then
                        stop "$id"
                        vx machine remove "$id" --disks all
                    else
                        vx "$kind" remove "$id"
                    fi
                done
            done
            [ "$pass" = 1 ] || [ -n "$found" ] || break
            sleep 1
        done
    } > /dev/null 2>&1
}

# end_begun: ends all that this script has begun. When it is stopped, it comes to
# its end at once, and what it was waiting for would go on and make more.
end_begun() {
    local me=$BASHPID latest=$((SECONDS + 120))
    {
        end_children "$me"
        while pgrep -P "$me" && [ $SECONDS -lt $latest ]; do sleep 0.2; done
    } > /dev/null 2>&1
}
# end_children PID: and all that these have started. Each is held first, so
# that it starts no more while its own are looked for.
end_children() {
    local child
    for child in $(pgrep -P "$1"); do
        kill -STOP "$child" && end_children "$child"
        kill -TERM "$child"
        kill -CONT "$child"
    done
}

# made KIND: the ids of what this script made. Labels pass from a thing to what
# is made from it: one that says to have been made as something else is a user's.
made() {
    vx "$1" list --label "$label" --json | python3 -c '
import json, sys
kind = sys.argv[1]
its = lambda one: f"{kind}:" + one["name"]
print(*(one["id"] for one in json.load(sys.stdin)[kind + "s"] if one["labels"].get("later.made", its(one)) == its(one)))' "$1"
}

# things: the names of all that is in the cluster, by their ids. Whose a thing
# is, is told by when it came, and not by the labels that `later` goes by.
things() {
    python3 -c '
import json, subprocess
found = {}
for kind in ("machine", "point", "disk", "network"):
    said = subprocess.run(["vx", kind, "list", "--json"], stdout=subprocess.PIPE, check=True, timeout=60).stdout
    found |= {one["id"]: one.get("name") or "" for one in json.loads(said)[kind + "s"]}
print(json.dumps(found))'
}

# taken: how much of virtax's pool is in use, in GiB.
taken() { vx cluster pool --json | python3 -c 'import json, sys; print(sum(one["used"] for one in json.load(sys.stdin)["volumes"]) / 2**30)'; }

# lives MACHINE...: the uptime of each, and this host's then. One that does not
# answer has none.
lives() {
    local one looks=()
    for one; do
        looks+=("$one:=[$(inside "$one" cut -d' ' -f1 /proc/uptime 2> /dev/null || echo null), $(cut -d' ' -f1 /proc/uptime)]")
    done
    object "${looks[@]}"
}

# A service with one timer, and what a client hears of it. Node 10.8.0 has a
# fault that 10.9.0 has not: its timers stop for good after 2^31 ms.
versions=(10.8.0 10.9.0)
service='let last = 0;
setInterval(() => last = process.uptime(), 1000);
require("http").createServer((asked, answer) => {
  const silent = process.uptime() - last;
  answer.end(silent < 5 ? "ok\n" : `its timer went off last at ${last.toFixed(0)} s, ${silent.toFixed(0)} s ago\n`);
}).listen(8080)'
check='said=$(wget -qO- 127.0.0.1:8080); echo "$said"; [ "$said" = ok ]'

## Trips

# skip MACHINE FAULT WORDS...: a trip by order.py's words; its last word. The
# host allows a fault, or 0 for none, only while it runs.
skip() {
    local machine=$1 fault=$2
    shift 2
    [ "$fault" = 0 ] || sudo touch "$allow_faults"
    python3 "$prove/order.py" "$machine" --fault "$fault" "$@" | tail -1 || true
    sudo rm -f "$allow_faults"
}

# is_going MACHINE: its vmm says that it is being skipped.
is_going() { [ "$(skip "$1" 0 | field end)" = GOING ]; }

# depart MACHINE FILE WORDS...: a trip by order.py's words that goes on beside
# the script, and each of its words in the file. $! is then its process.
depart() {
    python3 "$prove/order.py" "$1" "${@:3}" > "$2" 2> /dev/null &
}

# hang_up TRIP: kills the vx of a trip that departed, as if it had crashed.
hang_up() {
    pkill -KILL -P "$1" -x vx || true
    wait "$1" || true
}

# keep REPORT RUN SAW TOLD: adds a run to the report. Of what the program
# printed the last line counts, and one that is no JSON is kept as null.
keep() {
    python3 - "$2" "$3" "$4" >> "$1" <<'P'
import json, sys

def read(said):
    try:
        return json.loads(said.splitlines()[-1])
    except (IndexError, ValueError):
        return None

print(json.dumps({"run": sys.argv[1], "saw": read(sys.argv[2]), "told": read(sys.argv[3])}))
P
}

# judge GROUP CPUS REPORT OUT: fails when the group does.
judge() { python3 "$prove/judge.py" judge "$1" "$2" "$3" >> "$4/judged.jsonl"; }

## virtax

# By this comment the lines are known that let_in adds.
key_mark=later-try

# let_in ADDRESS: makes a key by which this user can sign in here over ssh.
let_in() {
    local kept=~/.ssh/authorized_keys
    mkdir -p -m 700 ~/.ssh
    forget_key
    ssh-keygen -q -t ed25519 -N '' -C "$key_mark" -f "$lab/key"
    # A last line that is not ended would become one with ours.
    [ ! -s "$kept" ] || [ -z "$(tail -c 1 "$kept")" ] || echo >> "$kept"
    (umask 077 && cat "$lab/key.pub" >> "$kept")
    ssh-keyscan "$1" 2> /dev/null | sed "/^#/d; s/\$/ $key_mark/" >> ~/.ssh/known_hosts
}

# forget_key: takes away the key and all that let_in wrote of it.
forget_key() {
    local file
    for file in ~/.ssh/authorized_keys ~/.ssh/known_hosts; do
        [ ! -e "$file" ] || sed -i --follow-symlinks "/ $key_mark\$/d" "$file"
    done
    rm -f "$lab/key" "$lab/key.pub"
}

# With so much free, virtax's disks need no file system of their own.
enough=$((40 << 30))
# free_at PLACE: the bytes that are free there.
free_at() { sudo df -B1 --output=avail "$1" | tail -1 | tr -d ' '; }

# install_virtax VERSION: the release on this host, as a single server by its
# guide, and vx. Goes on where one that was stopped left off. $lab/cluster.toml
# is there from its first change to this host on, and $lab/env from its end on.
install_virtax() {
    local base=https://storage.googleapis.com/virtax-releases/releases/$1 file route card address key vx
    mkdir -p "$lab"
    cd "$lab"
    rm -f env
    for file in virtax-install-linux-x86_64 vx-linux-x86_64.tar.gz SHA256SUMS; do
        curl -fsSL --retry 3 --max-time 300 -O "$base/$file"
    done
    grep -E ' (virtax-install-linux-x86_64|vx-linux-x86_64\.tar\.gz)$' SHA256SUMS | sha256sum -c
    chmod +x virtax-install-linux-x86_64
    tar -xzf vx-linux-x86_64.tar.gz
    vx=$(find "$lab" -name vx -type f -print -quit)

    route=$(ip route get 1.1.1.1)
    card=$(sed -n 's/.* dev \([^ ]*\).*/\1/p' <<< "$route")
    address=$(sed -n 's/.* src \([^ ]*\).*/\1/p' <<< "$route")
    cat > cluster.toml <<T
[release]
url = "https://storage.googleapis.com/virtax-releases"
version = "$1"

[cluster]
ssh = "$(id -un)@$address"
at = "$address"
name_servers = ["1.1.1.1", "8.8.8.8"]

[[cluster.ranges]]
name = "ports"
use = "ports"
blocks = ["$address/32"]
only = [{ from = 30000, to = 32767 }]

[[cluster.ranges]]
name = "hosts"
use = "hosts"
blocks = ["$address/32"]

[cluster.worker]
outside = "$card"

[[control]]
name = "ctl-0"

[[worker]]
name = "worker-0"
scratch = "/var/lib/virtax/storage/scratch"

[worker.storage.pools.local]
file = "/var/lib/virtax/pool.img"
size = "${POOL:-32GiB}"

[[ingress]]
name = "ingress-0"
addresses = ["$address"]
T

    # The installer signs in over ssh, to this host too, and runs sudo there.
    # Whether it can is seen before anything of virtax is made.
    sudo ssh-keygen -A > /dev/null
    sudo systemctl start ssh
    let_in "$address"
    timeout 30 ssh -n -i key -o IdentitiesOnly=yes -o BatchMode=yes "$(id -un)@$address" sudo -n true

    # virtax's storage server keeps 20 GiB of its file system free and holds
    # every disk's writes back below that: a machine then waits for its first
    # write for ever. Where there is less, as on a runner of GitHub's, it gets
    # a file system of its own, of 64 GiB by its own account, whose file takes
    # up only what is written to it. A restart of the host unmounts it. From
    # 0.1.22 on the worker waits likewise where it makes disks from images, and
    # so its scratch is there too.
    local storage=/var/lib/virtax/storage room=/var/lib/virtax-room.img
    sudo mkdir -p "$storage"
    if ! mountpoint -q "$storage" && [ "$(free_at "$storage")" -lt $enough ]; then
        if [ ! -e "$room" ]; then
            sudo truncate -s 64G "$room.new"
            sudo mkfs.ext4 -q -F -m 0 -E lazy_itable_init=1,lazy_journal_init=1 "$room.new"
            sudo mv "$room.new" "$room"
        fi
        sudo mount -o loop "$room" "$storage"
        if [ -d "$storage/lost+found" ]; then sudo rmdir "$storage/lost+found"; fi
    fi

    # An agent holds the key for as long as the installer runs.
    timeout 900 ssh-agent bash -euc 'ssh-add -q key; exec ./virtax-install-linux-x86_64 up cluster.toml' 2>&1 |
        { grep --line-buffered -v downloading || true; }
    key=$(cat .virtax-state/api-key)
    # GitHub then hides it in the log.
    [ -z "${GITHUB_ACTIONS:-}" ] || echo "::add-mask::$key"
    (
        umask 077
        printf 'export VIRTAX_API=%s VIRTAX_API_KEY=%s PATH=%s:$PATH\n' "$address" "$key" "$(dirname "$vx")" > env.new
    )
    . ./env.new
    vx node list
    mv env.new env
    cd - > /dev/null
}
