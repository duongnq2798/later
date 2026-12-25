"""Writes down what a listener hears in the voice, and which words of cut.json were not among them.

    python heard.py FOLDER...

FOLDER has a sound for each scene, from speak.py. The listener is an open model on this machine. Needs faster-whisper."""

import json
import pathlib
import re
import sys

from faster_whisper import WhisperModel

words = lambda text: re.findall(r"[a-z0-9]+", text.lower())
model = WhisperModel("small.en", device="cpu", compute_type="int8")
for folder in map(pathlib.Path, sys.argv[1:]):
    for scene in json.load(open(pathlib.Path(__file__).parent / "cut.json", encoding="utf-8")):
        heard = " ".join(part.text.strip() for part in model.transcribe(str(folder / f"{scene['name']}.mp3"))[0])
        said = " ".join(one.get("aloud", one["text"]) for one in scene["says"])
        print(f"{folder.name} {scene['name']}: {heard}\n    not heard: {[word for word in words(said) if word not in words(heard)]}")
