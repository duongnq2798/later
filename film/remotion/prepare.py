"""Makes what the film is drawn from: src/data.json and the sounds in public/.

    python prepare.py RECORDING

RECORDING is the folder that film/record wrote: terminal.jsonl, all that stood on
the terminal and when, and asked.jsonl, each request that the original got."""

import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
RATE = 44100
# What is heard, and what is read below the picture while it is: each caption
# stands from the word beside it on. LONGER is the silence after a part.
PARTS = {
    "open": (0.9, [
        ("This is", "This is HAProxy 3.5.1, the official image, with a limit on new sessions."),
        ("It works.", "It works."),
        ("But leave", "But leave it alone for 24 days, 20 hours and 31 minutes,"),
        ("and it stops", "and it stops answering."),
        ("We know", "We know, because we took it there."),
        ("In less", "In less than four minutes.")]),
    "name": (1.0, [
        ("This is later", "This is later."),
        ("It takes", "It takes copies of a running virtax machine weeks ahead,"),
        ("and finds", "and finds when its service begins to fail.")]),
    "find": (0.8, [
        ("One command", "One command: the machine, how far to look, and a check."),
        ("later forks", "later forks the machine, sends the copy one day ahead, and asks the check."),
        ("Then the next", "Then the next copy, one more day."),
        ("The original", "The original keeps serving."),
        ("During", "During this recording it was asked 5,409 times, and answered every time.")]),
    "fail": (2.4, [
        ("On day", "On day 25, the check fails."),
        ("So later", "So later goes back, and halves that day, down to a stretch of three seconds."),
        ("Then it", "Then it goes there twice more, to be sure."),
        ("Three out", "Three out of three.")]),
    "why": (1.0, [
        ("The cause", "The cause: 2^31 milliseconds."),
        ("A counter", "A counter's age overflows, and every visitor waits in vain.")]),
    "how": (1.2, [
        ("How does", "How does a day pass in five seconds?"),
        ("An idle", "An idle machine does nothing until its next timer."),
        ("So our", "So our patched VMM holds its processors for a moment,"),
        ("moves every", "moves every clock forward together, and lets go."),
        ("K V M", "KVM, the guest's kernel and the service stay unchanged.")]),
    "mend": (1.2, [("With one", "With one proposed change, the same HAProxy still answers after 25 days.")]),
    "unit": (2.0, [
        ("FreeUnit", "FreeUnit continues NGINX Unit."),
        ("Set to", "Set to end idle processes after a week, it stops answering on day 42."),
        ("We found", "We found no report of that. So we made one.")]),
    "proof": (1.6, [
        ("Why believe", "Why believe it? Because we break things on purpose."),
        ("In the rounds", "In the rounds that count, 605 times. And each time, the checks noticed."),
        ("The rounds are", "The rounds are public, also those that failed.")]),
    "end": (3.6, [
        ("Run dot", "Run ./try on your own server. It takes about three minutes."),
        ("later. See", "later. See next month's failure today.")]),
}
# Words at which something happens in the picture.
CUES = {
    "open": ["It works", "leave it", "and it stops", "We know", "In less"], "name": ["It takes", "and finds"],
    "find": ["the machine", "how far", "and a check", "later forks", "The original", "During"],
    "fail": ["fails", "goes back", "three seconds", "twice more", "Three out"], "why": ["two to", "overflows"],
    "how": ["An idle", "So our", "holds", "moves every", "lets go", "K V M", "the guest", "the service"], "mend": ["still"],
    "unit": ["Set to", "it stops", "We found", "So we"], "proof": ["Because", "In the", "six hundred", "And each", "The rounds are"],
    "end": ["It takes", "later. See", "See"],
}


def sound(*words):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *map(str, words)], check=True)


def main(recording):
    whole = json.load(open(HERE / "voice/voice.json"))
    parts, at = [], 0.6
    for name, (longer, captions) in PARTS.items():
        alone = HERE / f"voice/{name}.json"
        if alone.exists():
            took = json.load(open(alone))
            text, alignment, since, first = took["text"], took["alignment"], 0.0, 0
            source, until = f"{name}.mp3", alignment["character_end_times_seconds"][-1]
        else:
            one = next(part for part in whole["parts"] if part["name"] == name)
            source, alignment, text = "voice.mp3", whole["alignment"], whole["text"]
            # A little before the first word, and none of the part before.
            since, until = max(0.0, one["from"] - 0.06), one["to"] + 0.12
            first = min(i for i, t in enumerate(alignment["character_start_times_seconds"]) if t >= one["from"] - 0.001)
        starts = alignment["character_start_times_seconds"]
        when = lambda words: round(starts[text.index(words, first)] - since, 3)
        said = [{"at": when(word), "text": caption} for word, caption in captions]
        for one, after in zip(said, said[1:] + [{"at": until - since + min(longer, 1.2)}]):
            one["to"] = after["at"]
        long = round(until - since, 3)
        # Up to a loudness of some -16 LUFS, with nothing cut off.
        sound("-ss", since, "-to", until, "-i", HERE / "voice" / source, "-af",
              f"volume=6.2dB,alimiter=limit=0.84:level=0,afade=t=in:d=0.02,afade=t=out:st={long - 0.06}:d=0.06", "-ar", RATE,
              "-b:a", "192k", HERE / f"public/voice/{name}.mp3")
        parts.append({"name": name, "from": round(at, 3), "long": round(long + longer, 3), "voice": long, "said": said,
                      "cues": {word: when(word) for word in CUES[name]}})
        at += long + longer
    rows = [json.loads(line) for line in open(recording / "terminal.jsonl", encoding="utf-8")]
    asked = [json.loads(line) for line in open(recording / "asked.jsonl", encoding="utf-8")]
    if not all(one["ok"] for one in asked):
        sys.exit("a request got no answer: the film says that none did")
    # The music: a minute of it, one after the other, laid over each other for a
    # bar, which is 2.4 s at 100 beats a minute.
    copies = int(at // 50) + 1
    inputs = [word for _ in range(copies) for word in ("-t", 52.8, "-i", HERE / "voice/music.mp3")]
    chain, last = [], "[0]"
    for n in range(1, copies):
        chain.append(f"{last}[{n}]acrossfade=d=2.4:c1=tri:c2=tri[m{n}]")
        last = f"[m{n}]"
    chain.append(f"{last}atrim=0:{at:.2f},afade=t=in:d=1.2,afade=t=out:st={at - 3.4:.2f}:d=3.4[out]")
    sound(*inputs, "-filter_complex", ";".join(chain), "-map", "[out]", "-ar", RATE, "-b:a", "192k", HERE / "public/music.mp3")
    json.dump({"long": round(at, 3), "parts": parts, "rows": rows, "asked": len(asked), "every": 0.1},
              open(HERE / "src/data.json", "w", encoding="utf-8"), ensure_ascii=False)
    print(f"{at:.1f} s", *(f"{one['name']} {one['from']}" for one in parts), sep="\n")


main(pathlib.Path(sys.argv[1]))
