"""Reads the words of cut.json aloud, with an open model on this machine: https://huggingface.co/hexgrad/Kokoro-82M

    python speak.py OUT VOICE...

Makes OUT/VOICE/SCENE.mp3, with each sentence at its second (`at` in cut.json), and OUT/VOICE/times.json, which has
the seconds at which each of the scene's `says` begins, and that at which all is said. A sentence that would run into
the next is read a little faster. Needs kokoro, numpy and ffmpeg."""

import json
import pathlib
import re
import subprocess
import sys

import numpy
from kokoro import KPipeline

HERE = pathlib.Path(__file__).resolve().parent
RATE = 24000
REST = 0.3  # what is left between two sentences, in seconds
SLOW, FAST = 0.92, 1.15
LOUDER = "volume=5.5dB,alimiter=limit=0.9:level=0"  # to some -20 LUFS, well over the music
# How a name is said, in the signs of https://github.com/hexgrad/misaki/blob/main/EN_PHONES.md
NAMES = {"virtax-vmm": "vˈɜɹtæks vˌiˌɛmˈɛm", "virtax's": "vˈɜɹtæksᵻz", "virtax": "vˈɜɹtæks", "vmm": "vˌiˌɛmˈɛm", "vx": "vˌiˈɛks",
         "HAProxy": "ˌAʧˌApɹˈɑksi", "FreeUnit": "fɹˌijˈunɪt", "NGINX": "ˌɛnʤɪnˈɛks", "TSC": "tˌiˌɛssˈi", "KVM's": "kˌAvˌiˈɛmz"}


def runs(says):
    """What is said in one breath: from an `at` to before the next."""
    found = []
    for one in says:
        if "at" in one:
            found.append((one["at"], []))
        found[-1][1].append(one.get("aloud", one["text"]))
    return found


def read(pipeline, voice, parts, speed):
    """The sound of these words, and the second in it at which each part begins."""
    text = re.sub("|".join(rf"(?<![\w-]){re.escape(name)}(?![\w'-])" for name in NAMES),
                  lambda one: f"[{one[0]}](/{NAMES[one[0]]}/)", " ".join(parts))
    sound, words = [], []
    for piece in pipeline(text, voice=voice, speed=speed, split_pattern=None):
        before, fresh = sum(map(len, sound)) / RATE, True
        for token in piece.tokens:
            if fresh and token.start_ts is not None:
                words.append(before + token.start_ts)
            fresh = bool(token.whitespace) or token.start_ts is None and fresh
        sound.append(piece.audio.numpy())
    sound, count = numpy.concatenate(sound), len(" ".join(parts).split())
    if len(words) != count:
        print(f"  {len(words)} words were timed, of {count}: {text}")
    loud = numpy.flatnonzero(abs(sound) > 0.01)
    first, last = max(loud[0] - RATE // 50, 0), min(loud[-1] + RATE // 10, len(sound))
    begins = [words[min(sum(len(part.split()) for part in parts[:i]), len(words) - 1)] - first / RATE for i in range(len(parts))]
    return sound[first:last], [0.0, *begins[1:]]


def main(out, voices):
    cut = json.load(open(HERE / "cut.json", encoding="utf-8"))
    for voice in voices:
        pipeline, times = KPipeline(lang_code=voice[0], repo_id="hexgrad/Kokoro-82M"), {}
        (out / voice).mkdir(parents=True, exist_ok=True)
        for scene in cut:
            whole, begins, said = numpy.zeros(int(scene["long"] * RATE), numpy.float32), [], 0.0
            all_runs = runs(scene["says"])
            for (at, parts), after in zip(all_runs, [*(at for at, _ in all_runs[1:]), scene["long"]]):
                room, speed = after - at - REST, SLOW
                sound, parts_at = read(pipeline, voice, parts, speed)
                if len(sound) / RATE > room:
                    speed = min(SLOW * len(sound) / RATE / room + 0.01, FAST)
                    sound, parts_at = read(pipeline, voice, parts, speed)
                said = at + len(sound) / RATE
                print(f"{voice} {scene['name']} {at}: {len(sound) / RATE:.1f} s in {room:.1f} s, speed {speed:.2f}" + (" TOO LONG" if said > after else ""))
                since = int(at * RATE)
                sound = sound[:len(whole) - since]
                whole[since:since + len(sound)] += sound
                begins += [round(at + one, 3) for one in parts_at]
            times[scene["name"]] = {"begins": begins, "said": round(said, 3)}
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(RATE), "-ac", "1", "-i", "-",
                            "-af", LOUDER, "-ar", "44100", "-b:a", "160k", str(out / voice / f"{scene['name']}.mp3")], input=whole.tobytes(), check=True)
        json.dump(times, open(out / voice / "times.json", "w", encoding="utf-8"), indent=1)


main(pathlib.Path(sys.argv[1]), sys.argv[2:])
