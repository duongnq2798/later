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
allow_faults=/run/virtax/skip-faults
# By this a script finds what it made, and takes away nothing else.
label=later.proof=$(basename "$0")
# vx is told where virtax is by the caller, or by what install_virtax left.
lab=${LAB:-$HOME/lab}
[ ! -f "$lab/env" ] || . "$lab/env"

say() { printf '\n== %s\n' "$*"; }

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

# holds_a_machine PID: a spare one, kept ready for the next machine, does not.
# grep reads to the end: were it to leave at the first match, ls would fail.
holds_a_machine() { { sudo ls -l "/proc/$1/fd" 2> /dev/null || true; } | grep kvm-vm > /dev/null; }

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

network() { vx network create --name "$1" --label "$label" --json | field id; }

# image NAME:TAG: a disk made from it.
image() {
    local id
    id=$(vx disk from-image "docker.io/library/$1" --name "${1%%:*}" --label "$label" --json | field id)
    timeout 300 vx disk wait "$id" > /dev/null
    echo "$id"
}

# machine NAME DISK WORDS...: a machine on a copy of the disk, by vx's words.
machine() {
    local name=$1 from=$2 disk
    shift 2
    disk=$(vx disk copy "$from" --name "$name" --label "$label" --json | field id)
    timeout 60 vx disk wait "$disk" > /dev/null
    timeout 90 vx machine create "$disk" --name "$name" --label "$label" --wait --json "$@" | field id
}

# capture MACHINE: a point of it as it now is.
capture() {
    local id
    id=$(vx machine capture "$1" --name now --label "$label" --json | field id)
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

# tidy: takes away what this script made, and the leave to plant faults. It
# goes on whatever fails: it is what runs when something has failed.
tidy() {
    set +e
    trap - ERR
    local me=$BASHPID latest=$((SECONDS + 120)) pass kind id found
    {
        # A script that is stopped comes here at once, and what it was waiting
        # for would go on and make more.
        end_children "$me"
        while pgrep -P "$me" && [ $SECONDS -lt $latest ]; do sleep 0.2; done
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
made() {
    vx "$1" list --label "$label" --json |
        python3 -c 'import json, sys; print(*(one["id"] for one in json.load(sys.stdin)[sys.argv[1]]))' "$1s"
}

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

# install_virtax VERSION: the release on this host, as a single server by its
# guide, and vx. For a runner of GitHub's that is thrown away: it makes a key
# to sign in to itself with.
install_virtax() {
    local base=https://storage.googleapis.com/virtax-releases/releases/$1 file route card address key vx
    mkdir -p "$lab"
    cd "$lab"
    for file in virtax-install-linux-x86_64 vx-linux-x86_64.tar.gz SHA256SUMS; do
        curl -fsSL --retry 3 -O "$base/$file"
    done
    grep -E ' (virtax-install-linux-x86_64|vx-linux-x86_64\.tar\.gz)$' SHA256SUMS | sha256sum -c
    chmod +x virtax-install-linux-x86_64
    tar -xzf vx-linux-x86_64.tar.gz
    vx=$(find "$lab" -name vx -type f -print -quit)

    # virtax's storage server keeps 20 GiB of its file system free and holds
    # every disk's writes back below that, which is more than a runner has: a
    # machine then waits for its first write for ever. It gets a file system
    # of its own, of 64 GiB by its own account, whose file takes up only what
    # is written to it.
    local storage=/var/lib/virtax/storage room=/var/lib/virtax-room.img
    if ! mountpoint -q "$storage"; then
        sudo mkdir -p "$storage"
        sudo truncate -s 64G "$room"
        sudo mkfs.ext4 -q -F -m 0 -E lazy_itable_init=1,lazy_journal_init=1 "$room"
        sudo mount -o loop "$room" "$storage"
        sudo rmdir "$storage/lost+found"
    fi

    # The installer signs in over ssh, to this host too.
    route=$(ip route get 1.1.1.1)
    card=$(sed -n 's/.* dev \([^ ]*\).*/\1/p' <<< "$route")
    address=$(sed -n 's/.* src \([^ ]*\).*/\1/p' <<< "$route")
    mkdir -p ~/.ssh
    chmod 700 ~/.ssh
    [ -f ~/.ssh/id_ed25519 ] || ssh-keygen -q -t ed25519 -N '' -f ~/.ssh/id_ed25519
    cat ~/.ssh/id_ed25519.pub >> ~/.ssh/authorized_keys
    chmod 600 ~/.ssh/authorized_keys
    sudo ssh-keygen -A > /dev/null
    sudo systemctl start ssh
    ssh-keyscan -H "$address" >> ~/.ssh/known_hosts 2> /dev/null
    ssh -o BatchMode=yes "$USER@$address" sudo -n true

    cat > cluster.toml <<T
[release]
url = "https://storage.googleapis.com/virtax-releases"
version = "$1"

[cluster]
ssh = "$USER@$address"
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

[worker.storage.pools.local]
file = "/var/lib/virtax/pool.img"
size = "16GiB"

[[ingress]]
name = "ingress-0"
addresses = ["$address"]
T
    ./virtax-install-linux-x86_64 up cluster.toml 2>&1 | { grep -v downloading || true; } | tail -25
    key=$(cat .virtax-state/api-key)
    # GitHub then hides it in the log.
    echo "::add-mask::$key"
    (
        umask 077
        printf 'export VIRTAX_API=%s VIRTAX_API_KEY=%s PATH=%s:$PATH\n' "$address" "$key" "$(dirname "$vx")" > env
    )
    . ./env
    cd - > /dev/null
    vx node list
}
