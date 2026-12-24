"""The Hollowlands score: eight original tracks, synthesized with the Python stdlib. CC0.

Every track hides the same eight-bar tune, the lullaby Aldren's mother hums in the
story, in its own key, tempo and instruments.

    python3 music.py            self-check, then writes WAVs to a temp folder and prints levels
"""
import math, random, wave
from array import array

SR = 22050
# The lullaby as (scale step, beats). Steps count up the scale from the root.
TUNE = [(4, 2), (2, 1), (4, 3), (5, 2), (4, 1), (2, 3), (0, 2), (1, 1), (2, 3), (1, 6),
        (4, 2), (2, 1), (4, 3), (7, 2), (5, 1), (4, 3), (2, 2), (1, 1), (-1, 3), (0, 6)]
CHORDS = [0, 5, 3, 4, 0, 5, 1, 0]  # roots (scale steps), 6 beats each
MINOR, PHRYGIAN, DORIAN = (0, 2, 3, 5, 7, 8, 10), (0, 1, 3, 5, 7, 8, 10), (0, 2, 3, 5, 7, 9, 10)

# name: root MIDI note, scale, beats per minute, lead, second voice, pad level, extra
TRACKS = {
    "camp":    (57, DORIAN, 66, "pluck", "bell", 0.5, None),
    "mine":    (45, PHRYGIAN, 50, "low", "drip", 0.8, "thud"),
    "archive": (52, MINOR, 58, "glass", "drip", 0.7, "swell"),
    "grove":   (50, DORIAN, 60, "flute", "pluck", 0.6, "wind"),
    "frost":   (59, MINOR, 54, "bell", "glass", 0.5, "wind"),
    "dunes":   (52, PHRYGIAN, 63, "flute", "pluck", 0.5, "wind"),
    "village": (55, MINOR, 60, "bell", "bell", 0.35, None),
    "spire":   (43, PHRYGIAN, 56, "choir", "low", 0.9, "thud"),
}


def hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def step(root, scale, n):
    octave, i = divmod(n, len(scale))
    return root + 12 * octave + scale[i]


# partials (ratio, level), attack s, decay rate (0 = held)
VOICES = {
    "pluck": ([(1, 1), (2, .45), (3, .22), (4.01, .1)], .006, 2.6),
    "bell":  ([(1, 1), (2.76, .35), (5.4, .14), (8.9, .05)], .004, 1.5),
    "glass": ([(1, 1), (2.0, .2), (4.2, .12)], .09, .9),
    "drip":  ([(1, 1), (3.1, .2)], .003, 7.0),
    "flute": ([(1, 1), (2, .25), (3, .06)], .12, 0),
    "low":   ([(1, 1), (2, .6), (3, .3), (4, .15)], .2, 0),
    "choir": ([(1, .8), (1.004, .8), (2, .5), (3, .35), (4, .1)], .35, 0),
    "pad":   ([(1, .7), (1.003, .7), (.5, .5), (2, .18)], 1.2, 0),
}


def note(buf, t, dur, f, amp, voice):
    partials, attack, decay = VOICES[voice]
    tail = 1.2 if decay else 0.5
    a0, n = int(t * SR), int((dur + tail) * SR)
    n = min(n, len(buf) - a0)
    two = 2 * math.pi / SR
    for ratio, level in partials:
        # A rotating vector is far cheaper than calling sin for every sample.
        w = two * f * ratio
        c, s = math.cos(w), math.sin(w)
        x, y = 1.0, 0.0
        g = amp * level
        rate = decay * (0.6 + 0.4 * ratio)
        fall = math.exp(-rate / SR) if decay else 1.0
        env, up, release = 1.0, 1.0 / (attack * SR), int(dur * SR)
        off = 1.0 / (tail * SR)
        for i in range(n):
            x, y = x * c - y * s, x * s + y * c
            e = env * min(1.0, i * up)
            if i > release:
                e *= max(0.0, 1.0 - (i - release) * off)
            buf[a0 + i] += y * g * e
            env *= fall


def noise(buf, t, dur, amp, smooth, rnd):
    a0, n, v = int(t * SR), int(dur * SR), 0.0
    for i in range(min(n, len(buf) - a0)):
        v += (rnd.uniform(-1, 1) - v) * smooth
        buf[a0 + i] += v * amp * math.sin(math.pi * i / n) ** 2


def hall(buf):
    """Four feedback echoes: a cheap, large, dark room."""
    wet = array("f", bytes(4 * len(buf)))
    for ms, fb in ((97, .62), (131, .58), (173, .52), (229, .46)):
        d = int(SR * ms / 1000)
        line, low = array("f", bytes(4 * len(buf))), 0.0
        for i in range(len(buf)):
            back = line[i - d] if i >= d else 0.0
            low += (back - low) * .35
            line[i] = buf[i] + low * fb
            wet[i] += low * .3
    return array("f", (a * .72 + b for a, b in zip(buf, wet)))


def render(name):
    root, scale, bpm, lead, second, pad, extra = TRACKS[name]
    rnd = random.Random(name)
    beat = 60 / bpm
    lead_in, tune_beats = 6, sum(b for _, b in TUNE)
    total = (lead_in + 2 * tune_beats // 2 + 6) * beat + 5
    buf = array("f", bytes(4 * int(total * SR)))
    # Chords underneath, from the first moment.
    for k in range(int((lead_in + tune_beats) / 6)):
        c = CHORDS[k % len(CHORDS)]
        for j, st in enumerate((c, c + 2, c + 4)):
            note(buf, k * 6 * beat, 5.6 * beat, hz(step(root, scale, st)), .07 * pad, "pad")
        note(buf, k * 6 * beat, 5 * beat, hz(step(root - 12, scale, c)), .10 * pad, "low")
    # The lullaby, a little uneven, as if remembered.
    up = 12 if lead not in ("low", "choir") else 0
    t = lead_in * beat
    for st, b in TUNE:
        note(buf, t + rnd.uniform(0, .05), b * beat * .95, hz(step(root + up, scale, st)), .17 * rnd.uniform(.85, 1.1), lead)
        t += b * beat
    # A second voice answers in the gaps with notes of the chord.
    for k in range(int((lead_in + tune_beats) / 3)):
        if rnd.random() < .6:
            c = CHORDS[(k // 2) % len(CHORDS)] + rnd.choice((0, 2, 4, 7))
            note(buf, (k * 3 + rnd.choice((1, 1.5, 2))) * beat, beat, hz(step(root + 12, scale, c)), .055, second)
    for k in range(int(total / 9)):
        at = k * 9 + rnd.uniform(0, 3)
        if extra == "wind":
            noise(buf, at, 7, .5, .02, rnd)
        elif extra == "swell":
            noise(buf, at, 5, .35, .01, rnd)
        elif extra == "thud":
            note(buf, at, .3, 41, .3, "pluck")
    out = hall(buf)
    # Soft ends, equal loudness between tracks.
    n, fade = len(out), int(3 * SR)
    peak = max(max(out), -min(out))
    rms = math.sqrt(sum(v * v for v in out) / n)
    gain = min(.11 / rms, .85 / peak)
    for i in range(n):
        out[i] *= gain * min(1.0, i / fade, (n - 1 - i) / fade)
    return out


def write_wav(samples, path):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(array("h", (int(max(-1, min(1, v)) * 32000) for v in samples)).tobytes())


def seconds(name):
    """Track length; the plugin's table (`music_secs`) must match."""
    _, _, bpm, *_ = TRACKS[name]
    return (6 + sum(b for _, b in TUNE) + 6) * 60 / bpm + 5


def _job(args):
    name, path = args
    s = render(name)
    write_wav(s, path)
    return name, len(s) / SR, max(abs(v) for v in s), math.sqrt(sum(v * v for v in s) / len(s))


def render_all(folder):
    import os
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(4) as ex:
        return list(ex.map(_job, [(n, os.path.join(folder, f"{n}.wav")) for n in TRACKS]))


if __name__ == "__main__":
    import sys, tempfile
    folder = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()
    for name, secs, peak, rms in render_all(folder):
        assert abs(secs - seconds(name)) < .1 and 30 < secs < 120, (name, secs, seconds(name))
        assert .2 < peak <= .86 and .03 < rms < .2, (name, peak, rms)
        print(f"{name:8} {secs:5.1f} s  peak {peak:.2f}  rms {rms:.3f}")
    print(folder)
