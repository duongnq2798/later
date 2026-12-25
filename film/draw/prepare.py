"""Makes what the film is drawn from: src/take.json and src/cut.json and the sounds in public/.

    python prepare.py TAKE [VOICE]

TAKE is the folder that has the take.jsonl of film/take. A terminal's text is played to a
terminal emulator, and each picture of it kept with its second: the film shows
these and changes none. VOICE is what speak.py made with a voice; without
it the film is silent. Needs pyte and ffmpeg."""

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


def silent(says):
    """When each of `says` would begin, and all be said, where nobody reads them."""
    begins, at = [], 0.0
    for one in says:
        at = one.get("at", at)
        begins.append(round(at, 3))
        at += len(one.get("aloud", one["text"]).split()) / WORDS_A_SECOND
    return begins, round(at, 3)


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
    times = json.load(open(voice / "times.json", encoding="utf-8")) if voice else {}
    at = shown = 0.0
    for scene in cut:
        if voice:
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(voice / f"{scene['name']}.mp3"), "-ar", "44100", "-b:a", "192k",
                            str(HERE / f"public/voice/{scene['name']}.mp3")], check=True)
        scene["way"] = [[since, round(second(word, events, scene["name"]), 3)] for since, word in scene["way"]]
        if any(after[1] < before[1] for before, after in zip(scene["way"], scene["way"][1:])):
            sys.exit(f"{scene['name']}: time goes back in {scene['way']}")
        if scene["way"][0][1] < shown:
            sys.exit(f"{scene['name']}: it begins before the scene before it had ended")
        shown = scene["way"][-1][1]
        # A caption stands from where its words begin to where the next begin.
        begins, said = (times[scene["name"]][key] for key in ("begins", "said")) if voice else silent(scene["says"])
        if len(begins) != len(scene["says"]):
            sys.exit(f"{scene['name']}: the voice is not of these words")
        for one, since, to in zip(scene["says"], begins, [*begins[1:], said]):
            one |= {"from": since, "to": to}
        scene |= {"at": round(at, 3), "said": said, "heard": bool(voice)}
        if said > scene["long"]:
            print(f"{scene['name']}: its words need {said:.1f} s, and it has {scene['long']} s")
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
