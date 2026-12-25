"""Makes what the film is drawn from: src/take.json and src/cut.json and the sounds in public/.

    python prepare.py TAKE [VOICE]

TAKE is the folder that has the take.jsonl of film/take. A terminal's text is played to a
terminal emulator, and each picture of it kept with its second: the film shows
these and changes none. VOICE has a sound for each scene of cut.json; without
it the film is silent, and as long as its words would take. Needs pyte."""

import json
import pathlib
import re
import subprocess
import sys

import pyte

HERE = pathlib.Path(__file__).resolve().parent
WORDS_A_SECOND = 2.2


def pictures(rows, columns, lines, known):
    """Each picture of a terminal that differs from the one before: its second, its lines, where the cursor is."""
    screen = pyte.Screen(columns, lines)
    stream, shots = pyte.Stream(screen), []
    for row in rows:
        stream.feed(row["text"])
        shown = []
        for y in range(lines):
            text = "".join(screen.buffer[y][x].data for x in range(columns)).rstrip()
            shown.append(known.setdefault(text, len(known)))
        shot = [row["t"], shown, [screen.cursor.x, screen.cursor.y]]
        if shots and row["t"] - shots[-1][0] < 0.02:
            shot[0] = shots.pop()[0]
        if not shots or shots[-1][1:] != shot[1:]:
            shots.append(shot)
    return shots


def second(word, events, scene):
    """What stands in cut.json for a second of the take: `ended:main:2+1.5`, a second and a half after the
    second command in `main` of this scene had ended. `scene` is its beginning, and `next` that of the next."""
    names = [event for event in events if event["kind"] in ("scene", "end")]
    at = next(i for i, event in enumerate(names) if event.get("name") == scene)
    begins, ends = names[at]["t"], names[at + 1]["t"]
    what, plus = re.fullmatch(r"(.+?)([+-][0-9.]+)?", word).groups()
    if what in ("scene", "next"):
        return {"scene": begins, "next": ends}[what] + float(plus or 0)
    kind, pane, which = what.split(":")
    those = [event["t"] for event in events if event["kind"] == kind and event["pane"] == pane and begins <= event["t"] <= ends]
    return those[int(which) - 1] + float(plus or 0)


def length(sound):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(sound)],
                                capture_output=True, text=True, check=True).stdout)


def pauses(sound):
    """Where the voice is silent for a moment, but for the silence at its ends, and the second at which it has said all."""
    told = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(sound), "-af", "silencedetect=n=-40dB:d=0.3", "-f", "null", "-"],
                          capture_output=True, text=True, check=True).stderr
    both = zip(re.findall(r"silence_start: (-?[0-9.]+)", told), re.findall(r"silence_end: ([0-9.]+)", told))
    whole, both = length(sound), [(float(since), float(to)) for since, to in both if float(since) > 0.05]
    return [one for one in both if one[1] < whole - 0.2], next((since for since, to in both if to >= whole - 0.2), whole)


def begins(says, spoken, silent):
    """The second at which the voice begins each of `says`. The longest pauses are the ends of sentences; what begins
    within a sentence does so after its share of the words, or at the pause that is next to there."""
    words = [one.get("aloud", one["text"]).split() for one in says]
    ends = [i + 1 for i, word in enumerate(sum(words, [])) if word[-1] in ".?!"]
    long = sorted(sorted(silent, key=lambda one: one[0] - one[1])[:len(ends) - 1])
    if len(long) < len(ends) - 1:
        sys.exit(f"{len(ends)} sentences, and {len(long)} pauses between them")
    sentences = list(zip([0, *ends], ends, [0, *(to for _, to in long)], [*(since for since, _ in long), spoken]))
    found, at = [], 0
    for one in words:
        first, last, since, to = next(sentence for sentence in sentences if sentence[0] <= at < sentence[1])
        second = since + (at - first) / (last - first) * (to - since)
        near = [end for _, end in silent if since < end < to and abs(end - second) < 1]
        found.append(min(near, key=lambda end: abs(end - second)) if at > first and near else second)
        at += len(one)
    return found


def main(take, voice=None):
    rows = [json.loads(line) for line in open(take / "take.jsonl", encoding="utf-8")]
    known, panes = {}, {}
    for pane in (row for row in rows if row["kind"] == "pane"):
        said = [row for row in rows if row["kind"] == "said" and row["pane"] == pane["pane"]]
        panes[pane["pane"]] = {"columns": pane["columns"], "rows": pane["rows"],
                               "shots": pictures(said, pane["columns"], pane["rows"], known)}
    asked = [int(number) for row in rows if row.get("pane") == "asked" and row["kind"] == "said" for number in re.findall(r"answered (\d+)", row["text"])]
    if asked != list(range(1, len(asked) + 1)) or rows[-1]["t"] - max(row["t"] for row in rows if row.get("pane") == "asked") > 3:
        sys.exit("the original did not answer to the end: the film says that it did")
    events = [{key: value for key, value in row.items()} for row in rows if row["kind"] not in ("said", "pane")]
    json.dump({"lines": list(known), "panes": panes, "events": events}, open(HERE / "src/take.json", "w", encoding="utf-8"), ensure_ascii=False)
    cut = json.load(open(HERE / "cut.json", encoding="utf-8"))
    (HERE / "public/voice").mkdir(parents=True, exist_ok=True)
    at = shown = 0.0
    for scene in cut:
        words = sum(len(one.get("aloud", one["text"]).split()) for one in scene["says"])
        sound = voice and voice / f"{scene['name']}.mp3"
        spoken = length(sound) if sound else words / WORDS_A_SECOND
        if sound:
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(sound), "-ar", "44100", "-b:a", "192k",
                            str(HERE / f"public/voice/{scene['name']}.mp3")], check=True)
        scene["way"] = [[since, round(second(word, events, scene["name"]), 3)] for since, word in scene["way"]]
        if any(after[1] < before[1] for before, after in zip(scene["way"], scene["way"][1:])):
            sys.exit(f"{scene['name']}: time goes back in {scene['way']}")
        if scene["way"][0][1] < shown:
            sys.exit(f"{scene['name']}: it begins before the scene before it had ended")
        shown = scene["way"][-1][1]
        scene |= {"at": round(at, 3), "voice": round(spoken, 3), "heard": bool(sound)}
        # A caption stands from where the voice begins it to where it begins the next.
        after = scene.get("after", 0.4)
        silent, said = pauses(sound) if sound else ([], spoken)
        starts = begins(scene["says"], said, silent) if sound else [
            sum(len(one.get("aloud", one["text"]).split()) for one in scene["says"][:i]) / words * spoken for i in range(len(scene["says"]))]
        for one, since, to in zip(scene["says"], starts, [*starts[1:], said]):
            one |= {"from": round(after + since, 3), "to": round(after + to, 3)}
        if after + said > scene["long"]:
            print(f"{scene['name']}: its words need {after + said:.1f} s, and it has {scene['long']} s")
        at += scene["long"]
    # The music: a minute of it, one after the other, laid over each other for a
    # bar, which is 2.4 s at 100 beats a minute.
    copies = int(at // 50) + 1
    chain = "".join(f"[{'joined' + str(i - 1) if i > 1 else '0'}][{i}]acrossfade=d=2.4:c1=tri:c2=tri[joined{i}];" for i in range(1, copies))
    chain += f"[joined{copies - 1}]afade=t=in:d=1,atrim=end={at},afade=t=out:st={at - 4}:d=4[out]"
    inputs = [word for _ in range(copies) for word in ("-t", "52.8", "-i", str(HERE / "voice/music.mp3"))]
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *inputs, "-filter_complex", chain, "-map", "[out]",
                    "-ar", "44100", "-b:a", "192k", str(HERE / "public/music.mp3")], check=True)
    json.dump({"long": round(at, 3), "scenes": cut}, open(HERE / "src/cut.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{at:.1f} s", {name: len(pane["shots"]) for name, pane in panes.items()}, len(known), "lines")


main(*map(pathlib.Path, sys.argv[1:]))
