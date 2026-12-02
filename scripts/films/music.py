"""A quiet generated pad for a story film: slow chords, no melody, so nothing competes with the words. Original, not sampled."""
import sys, json, wave
import numpy as np

SR = 44100
NOTE = {"C": 130.81, "D": 146.83, "E": 164.81, "F": 174.61, "G": 196.0, "A": 220.0, "B": 246.94}


def chord(root: str, quality: str) -> list[float]:
    f = NOTE[root[0]] * (2 ** (1 / 12) if root.endswith("#") else 1)
    third = 2 ** (3 / 12) if quality == "min" else 2 ** (4 / 12)
    return [f, f * third, f * 2 ** (7 / 12), f * 2]


def pad(chords: list[list], seconds: float, path: str) -> None:
    n = int(seconds * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    each = seconds / len(chords)
    for i, (root, q) in enumerate(chords):
        a, b = int(i * each * SR), int(min(n, (i + 1) * each * SR))
        seg = t[a:b] - t[a]
        env = np.minimum(1, seg / 3.0) * np.minimum(1, (each - seg) / 3.0)  # each chord breathes in and out
        for k, f in enumerate(chord(root, q)):
            wobble = 1 + 0.0025 * np.sin(2 * np.pi * (0.13 + 0.04 * k) * seg)
            out[a:b] += env * (np.sin(2 * np.pi * f * wobble * seg) + 0.35 * np.sin(2 * np.pi * 2 * f * seg)) / (k + 1.6)
    out *= np.minimum(1, t / 4) * np.minimum(1, (seconds - t) / 5)  # fade in and out
    out = 0.28 * out / np.max(np.abs(out))
    stereo = np.stack([out, np.roll(out, int(0.012 * SR))], axis=1)
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((stereo * 32767).astype("<i2").tobytes())


if __name__ == "__main__":
    spec = json.load(open(sys.argv[1]))
    pad(spec["music"]["chords"], spec["duration"], sys.argv[2])
