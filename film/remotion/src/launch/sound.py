"""Cuts the music of the launch film to its scenes, and makes the small sounds
that go with them: sound.py MUSIC OUT. Needs numpy and ffmpeg."""
import subprocess
import sys

import numpy as np

SR, LONG = 44100, 46.5
rng = np.random.default_rng(24)


def read(name):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", name, "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, "<f4").reshape(-1, 2)


music, out = read(sys.argv[1]), np.zeros((int(LONG * SR), 2))
# From where to where in the music, and to where in the film. The beat is half a
# second, so that each cut is on one.
OFF = 0.03
for begin, end, to in [(0, 12.5, 0), (28.5, 32.5, 12.5), (32.5, 44.5, 16.5), (36.5, 44.5, 28.5), (40.5, 50.0, 36.5),
                       (16.5, 20.5, 42.5)]:
    fade = int(0.012 * SR)
    first = 0 if begin == 0 else int((begin + OFF) * SR) - fade
    piece = music[first:int((end + OFF) * SR)].astype(float).copy()
    ramp = np.linspace(0, 1, fade)[:, None]
    if begin:
        piece[:fade] *= ramp
    piece[-fade:] *= ramp[::-1]
    start = 0 if begin == 0 else int((to + OFF) * SR) - fade
    piece = piece[: len(out) - start]
    out[start:start + len(piece)] += piece
# The music begins far below the rest, too far for a telephone.
quiet = int(8.45 * SR)
out[:quiet] *= np.linspace(3.4, 2.4, quiet)[:, None]
out *= 0.82


def put(sound, at, gain=1.0, pan=0.0):
    start = int(at * SR)
    sound = sound[: max(0, len(out) - start)]
    out[start:start + len(sound), 0] += sound * gain * min(1, 1 - pan)
    out[start:start + len(sound), 1] += sound * gain * min(1, 1 + pan)


def seconds(long):
    return np.arange(int(long * SR)) / SR


def band(noise, low, high):
    spectrum, f = np.fft.rfft(noise), np.fft.rfftfreq(len(noise), 1 / SR)
    return np.fft.irfft(spectrum * np.exp(-((np.log(np.maximum(f, 1)) - np.log((low * high) ** 0.5)) / np.log(high / low)) ** 2 * 4), len(noise))


def whoosh(long, low, high, peak=0.7):
    """Air that comes near until its peak, and goes."""
    t = seconds(long) / long
    shape = np.where(t < peak, (t / peak) ** 2.5, ((1 - t) / (1 - peak)) ** 1.6)
    air = band(rng.standard_normal(len(t)), low, high)
    return air / np.abs(air).max() * shape


def hit(long=1.6, low=38):
    t = seconds(long)
    body = np.sin(2 * np.pi * (low * t + 26 * (1 - np.exp(-t * 26)) / 26 * 2.4)) * np.exp(-t * 3.1)
    return body + 0.35 * whoosh(long, 900, 5000, 0.01) * np.exp(-t * 16)


def tick(high=2600, long=0.05):
    t = seconds(long)
    return (np.sin(2 * np.pi * high * t) * 0.6 + rng.standard_normal(len(t)) * 0.4) * np.exp(-t * 130)


def note(f, long=0.5):
    t = seconds(long)
    return (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t)) * np.exp(-t * 9) * np.minimum(1, t * 400)


for i in range(3):  # visitors
    put(note([659, 784, 988][i], 0.6), 1.5 + i * 0.5, 0.10, [-0.3, 0, 0.3][i])
put(whoosh(4.1, 300, 2600, 0.985), 4.42, 0.16)  # the days go by
put(hit(2.6, 34), 8.5, 0.62)
put(hit(1.8, 40), 12.5, 0.28)
put(whoosh(1.9, 500, 7000, 0.97), 14.62, 0.20)
put(hit(2.0, 42), 16.5, 0.42)
for i in range(1, 26):  # a copy comes out of the ground
    put(tick(900 + i * 60, 0.06), 16.6 + i * 0.075, 0.09, -0.6 + i * 0.045)
put(whoosh(0.9, 400, 4000), 20.0, 0.16)
for i in range(46):  # typing
    put(tick(3200 + rng.integers(-500, 500), 0.03), 20.87 + i * 0.0228 + rng.uniform(0, 0.006), 0.05, rng.uniform(-0.2, 0.2))
put(hit(1.6, 45), 26.5, 0.60)
put(note(311, 0.8), 26.5, 0.30)  # two notes too near to each other
put(note(330, 0.8), 26.5, 0.30)
put(whoosh(0.7, 400, 5000), 27.05, 0.16)
at = 27.75
for i in range(15):  # half of it, and half of that, each sooner, as in Launch.tsx
    put(note(330 * 2 ** (i / 12), 0.22), at, 0.09, -0.25 if i % 2 else 0.25)
    at += 0.2 - 0.13 * i / 14
put(note(330 * 2 ** (15 / 12), 0.9), at, 0.18)
put(whoosh(0.8, 300, 5000), 30.95, 0.18)
for at in (34.5, 36.5):
    put(whoosh(0.5, 500, 6000, 0.5), at - 0.24, 0.13)
put(whoosh(0.7, 400, 5000), 38.0, 0.15)
put(hit(2.6, 36), 42.5, 0.42)

fade = int(1.0 * SR)
out[-fade:] *= np.linspace(1, 0, fade)[:, None] ** 1.5
out = np.tanh(out * 1.05)
out /= np.abs(out).max() / 0.89
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", "-b:a", "256k", sys.argv[2]],
               input=out.astype("<f4").tobytes(), check=True)
