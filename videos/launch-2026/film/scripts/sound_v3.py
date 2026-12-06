"""v3 sound: a warm, minimal 120 bpm bed (felt-piano plucks, soft pad, light pulse) and quiet UI sound design,
all on the picture's frame grid (60 fps, one beat = 30 frames). Writes out/music_v3.wav and out/sfx_v3.wav.
Usage: python scripts/sound_v3.py
"""
import math

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, fftconvolve, sosfilt

SR, FPS, DUR = 48000, 60, 24.0
BEAT = 0.5
rng = np.random.default_rng(11)


def buf():
    return np.zeros((int(SR * (DUR + 3)), 2))


def lp(x, hi, o=2):
    return sosfilt(butter(o, hi, btype="low", fs=SR, output="sos"), x)


def hp(x, lo, o=2):
    return sosfilt(butter(o, lo, btype="high", fs=SR, output="sos"), x)


def bp(x, lo, hi, o=2):
    return sosfilt(butter(o, [lo, hi], btype="band", fs=SR, output="sos"), x)


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def add(b, sig, t, g=1.0, pan=0.0):
    i = int(t * SR)
    n = min(len(sig), len(b) - i)
    if n <= 0 or i < 0:
        return
    b[i:i + n, 0] += sig[:n] * g * math.cos((pan + 1) * math.pi / 4) * 1.414
    b[i:i + n, 1] += sig[:n] * g * math.sin((pan + 1) * math.pi / 4) * 1.414


def tt(sec):
    return np.arange(int(SR * sec)) / SR


def felt(m, sec=2.2):
    """Felt-piano-ish note: a few soft partials, a hammer thump, a quick fall-off, low-passed."""
    t = tt(sec)
    f0 = hz(m)
    s = sum(a * np.sin(2 * math.pi * f0 * k * t) * np.exp(-t * (1.6 + k * 1.2)) for k, a in ((1, 1), (2, 0.35), (3, 0.12), (4, 0.05)))
    thump = lp(rng.standard_normal(len(t)), 900) * np.exp(-t / 0.01) * 0.25
    return lp(s + thump, 2600) * np.minimum(1, t / 0.004)


def pad(notes, sec, bright=900, attack=1.0, release=1.6):
    t = tt(sec + release)
    s = np.zeros(len(t))
    for m in notes:
        for d in (-0.08, 0, 0.08):
            s += np.sin(2 * math.pi * hz(m) * (1 + d / 100 * 6) * t + rng.random() * 6)
            s += 0.3 * np.sin(2 * math.pi * hz(m) * 2 * (1 + d / 100 * 6) * t)
    e = np.minimum(1, t / attack) * np.where(t < sec, 1, np.exp(-(t - sec) / (release / 3)))
    return lp(s / len(notes) / 3, bright) * e


def kick(g=1.0):
    t = tt(0.45)
    return np.sin(2 * math.pi * (46 + 60 * np.exp(-t / 0.025)) * t) * np.exp(-t / 0.16) * g


def shaker():
    t = tt(0.07)
    return hp(rng.standard_normal(len(t)), 6000) * np.exp(-t / 0.018)


def bell(f0, sec=1.4, decay=0.45):
    t = tt(sec)
    return sum(a * np.sin(2 * math.pi * f0 * m * t) * np.exp(-t / (decay / m ** 0.6)) for m, a in ((1, 1), (2.76, 0.4), (5.4, 0.18)))


def hall(b, wet=0.22, rt=0.7):
    n = int(SR * 2.4)
    ir = lp(rng.standard_normal(n), 5000) * np.exp(-np.arange(n) / SR / rt)
    ir /= np.sqrt(np.sum(ir ** 2))
    out = b.copy()
    for c in (0, 1):
        out[:, c] += fftconvolve(b[:, c], np.roll(ir, 29 * c))[: len(b)] * wet
    return out


def write(b, path):
    b = b[: int(SR * DUR)]
    f = int(SR * 1.0)
    b[-f:] *= np.linspace(1, 0, f)[:, None]
    b = b / np.max(np.abs(b)) * 0.89
    wavfile.write(path, SR, (b * 32767).astype(np.int16))


# ===================== MUSIC =====================
M = buf()
# D major, warm: Dmaj9 | Bm9 | Gmaj9 | Asus -> resolves to D on the hit
prog = [[50, 57, 64, 66, 69], [47, 54, 61, 62, 66], [43, 50, 57, 59, 66], [45, 52, 57, 59, 64]]
mel = [74, 73, 69, 71, 74, 76, 73, 69]
bars = int(DUR / (BEAT * 4))  # 15 bars of 4 beats
HIT_BEAT = 38  # f 1140 = 19.0 s ("rules." lands)
for bar in range(bars):
    t0 = bar * 4 * BEAT
    if t0 >= HIT_BEAT * BEAT:
        break
    ch = prog[bar % 4]
    add(M, pad(ch, 4 * BEAT, bright=700 + min(bar, 10) * 80, attack=0.6 if bar else 2.0), t0, 0.22)
    for b in range(4):
        tb = t0 + b * BEAT
        beat_i = bar * 4 + b
        if beat_i >= HIT_BEAT:
            break
        # felt piano: sparse at first, eighths after the send (beat 13)
        if beat_i < 9:
            if b in (0, 2):
                add(M, felt(ch[2 + (b // 2)] + 12), tb, 0.16, pan=-0.2)
        else:
            for e in range(2):
                m = mel[(beat_i * 2 + e) % 8] - (12 if e else 0)
                add(M, felt(m, 1.4), tb + e * BEAT / 2, 0.11 if e == 0 else 0.07, pan=math.sin(beat_i) * 0.4)
        # pulse from the rules (beat 15) to the hit, soft
        if 9 <= beat_i:
            add(M, kick(0.32), tb)
            add(M, shaker(), tb + BEAT / 2, 0.05, pan=0.3)
            if beat_i >= 16:
                add(M, shaker(), tb + BEAT / 4 * 3, 0.03, pan=-0.3)
# a breath before the hit: 1 beat of only pad (the music drops out under "keeps to")
# the hit: a resolved, open D chord, piano octaves, held to the end
add(M, pad([38, 50, 57, 62, 66, 69, 74], DUR - HIT_BEAT * BEAT, bright=1800, attack=0.02, release=2.0), HIT_BEAT * BEAT, 0.3)
for m in (50, 62, 69, 74, 78):
    add(M, felt(m, 4.0), HIT_BEAT * BEAT, 0.13)
add(M, kick(0.5), HIT_BEAT * BEAT)
write(hall(M, 0.28, 0.9), "out/music_v3.wav")

# ===================== SFX =====================
S = buf()
f2t = lambda f: f / FPS  # noqa: E731


def key(space=False, var=1.0):
    """A modern laptop key: sharp down-click, a short resonant body, a soft 'thock'; space is deeper."""
    t = tt(0.06)
    n = rng.standard_normal(len(t))
    click = bp(n, 2500 * var, 7000 * var) * np.exp(-t / 0.0018)
    body = (np.sin(2 * math.pi * 1900 * var * t) * 0.5 + np.sin(2 * math.pi * 3300 * var * t) * 0.3) * np.exp(-t / 0.005)
    thock = np.sin(2 * math.pi * (140 if space else 230) * var * t) * np.exp(-t / (0.03 if space else 0.016))
    rattle = bp(n, 800, 2500) * np.exp(-t / 0.012) * (0.25 if space else 0.0)
    return click * 0.55 + body * 0.25 + thock * (0.9 if space else 0.55) + rattle


def key_up(var=1.0):
    t = tt(0.03)
    return bp(rng.standard_normal(len(t)), 3500 * var, 9000) * np.exp(-t / 0.0015) * 0.35


def click():
    t = tt(0.05)
    return bp(rng.standard_normal(len(t)), 1500, 6000) * np.exp(-t / 0.004) + np.sin(2 * math.pi * 900 * t) * np.exp(-t / 0.01) * 0.4


def tick():
    return bell(2349, 0.5, 0.08)


def whoosh(sec, up=True):
    t = tt(sec)
    x = rng.standard_normal(len(t))
    out = np.zeros(len(t))
    for c in range(20):
        a, b = c * len(t) // 20, (c + 1) * len(t) // 20
        cut = 300 + (c / 20 if up else 1 - c / 20) ** 2 * 6000
        out[a:b] = lp(x[max(0, a - 1500):b], cut)[-(b - a):]
    return out * np.sin(np.linspace(0, math.pi, len(t))) ** 2


def scratch(sec):  # engraving: a fine stylus on metal
    t = tt(sec)
    s = bp(rng.standard_normal(len(t)), 3000, 9000) * (0.5 + 0.5 * np.abs(np.sin(2 * math.pi * 23 * t)))
    return s * np.sin(np.linspace(0, math.pi, len(t)))


# typing (same schedule as the picture: typeAt 158, faster hands)
PROMPT = "Keep a quarter ready. Let the rest earn."
t = 158.0
for i, ch in enumerate(PROMPT):
    var = 0.92 + 0.16 * rng.random()
    pan = -0.35 + 0.7 * (i % 12) / 11  # hands move across the keyboard
    add(S, key(ch == " ", var), f2t(t), 0.20 * (0.75 + 0.5 * rng.random()), pan=pan)
    add(S, key_up(var), f2t(t) + 0.07 + 0.03 * rng.random(), 0.12, pan=pan)
    j = abs(math.fmod(math.sin(i * 12.9898) * 43758.5453, 1))
    t += 1.5 + j * 1.1 + (6 if ch == "." else 0) + (0.5 if ch == " " else 0)
add(S, click(), f2t(270), 0.4)  # send (the cursor's press)
add(S, whoosh(0.5), f2t(274), 0.08)  # the input lifts away
for i, f in enumerate((315, 330, 345, 360, 375)):  # rule ticks, rising
    add(S, bell(1760 * 2 ** (i * 2 / 12), 0.7, 0.12), f2t(f), 0.07, pan=-0.4 + i * 0.2)
add(S, bell(880, 1.6, 0.6), f2t(384), 0.06)  # "Your words become rules."
add(S, scratch(1.0), f2t(426), 0.05)  # the engraving wipe
add(S, whoosh(0.7, up=False), f2t(450), 0.07)
for f in (480, 570, 660):  # sentence endings swap; row pops in; pill
    add(S, whoosh(0.3), f2t(f - 6), 0.05)
    add(S, click(), f2t(f + 16), 0.12, pan=0.2)
    add(S, tick(), f2t(f + 36), 0.05, pan=0.3)
add(S, click(), f2t(752), 0.15)  # passkey sheet
t = tt(1.6)
stamp = np.sin(2 * math.pi * (70 + 60 * np.exp(-t / 0.03)) * t) * np.exp(-t / 0.18)
add(S, stamp * 0.6 + bell(1174.66, 1.6, 0.5) * 0.15, f2t(810), 0.8)  # signed: the seal stamps
add(S, scratch(0.8), f2t(810), 0.04)
for k in range(0, 108, 3):  # the proof grid fills: a soft granular patter
    add(S, bp(rng.standard_normal(int(SR * 0.02)), 2500, 7000) * np.exp(-tt(0.02) / 0.003), f2t(916 + k), 0.03, pan=-0.5 + k / 108)
add(S, bell(415, 1.0, 0.3) * 0.6, f2t(960), 0.06)  # the drift (amber)
add(S, bell(587.33, 1.2, 0.35), f2t(1000), 0.08)  # rebalanced: settle
add(S, bell(880, 1.4, 0.45), f2t(1010), 0.08)
add(S, scratch(1.2), f2t(1212), 0.035)  # end rosette draws
write(hall(S, 0.18, 0.6), "out/sfx_v3.wav")
print("music_v3.wav + sfx_v3.wav written")
