"""A scored music bed, written to the picture: the strike (frame 672) and "Enforced." (frame 1620)
both land on a downbeat. 32 beats between them -> 116.1 bpm.

Before the strike: a held pad that breathes and rises (no drums, the sentence needs room).
After the strike: a soft pulse and a plucked arpeggio; the bridge adds air; the final hit resolves to a held chord.
Usage: python scripts/music.py out/music.wav
"""
import math
import sys

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt, fftconvolve

SR, DUR, FPS = 48000, 30.0, 60
T_STRIKE, T_HIT = 672 / FPS, 1620 / FPS
BEAT = (T_HIT - T_STRIKE) / 32
rng = np.random.default_rng(3)
L = np.zeros(int(SR * (DUR + 4)))
R = np.zeros_like(L)


def lp(x, hi):
    return sosfilt(butter(2, hi, btype="low", fs=SR, output="sos"), x)


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def add(sig, at, gl=1.0, gr=1.0):
    i = int(at * SR)
    n = min(len(sig), len(L) - i)
    if n > 0 and i >= 0:
        L[i:i + n] += sig[:n] * gl
        R[i:i + n] += sig[:n] * gr


def pad(notes, start, sec, gain, bright=1200, attack=1.2, release=1.5):
    n = int(SR * (sec + release))
    t = np.arange(n) / SR
    sig = np.zeros(n)
    for m in notes:
        for det in (-0.07, 0.0, 0.07):  # three detuned saws per note
            ph = 2 * math.pi * hz(m) * (1 + det / 100 * 12) * t + rng.random() * 6
            sig += (2 * ((ph / (2 * math.pi)) % 1) - 1) * 0.33
    e = np.minimum(1, t / attack) * np.where(t < sec, 1, np.exp(-(t - sec) / (release / 3)))
    sig = lp(sig, bright) * e / len(notes)
    add(sig, start, gain * 0.9, gain * 1.0)


def pluck(m, at, gain, pan=0.0, decay=0.996):
    p = int(SR / hz(m))
    n = int(SR * 1.2)
    buf = rng.uniform(-1, 1, p)
    out = np.zeros(n)
    for i in range(n):  # Karplus-Strong
        out[i] = buf[i % p]
        buf[i % p] = decay * 0.5 * (buf[i % p] + buf[(i + 1) % p])
    out = lp(out, 3500)
    add(out * gain, at, gain * (1 - pan) / 2 * 2, gain * (1 + pan) / 2 * 2)


def kick(at, gain):
    n = int(SR * 0.5)
    t = np.arange(n) / SR
    k = np.sin(2 * math.pi * (45 + 80 * np.exp(-t / 0.03)) * t) * np.exp(-t / 0.18)
    add(k * gain, at, gain, gain)


def air(at, gain):
    n = int(SR * 0.08)
    t = np.arange(n) / SR
    h = sosfilt(butter(2, 7000, btype="high", fs=SR, output="sos"), rng.standard_normal(n)) * np.exp(-t / 0.02)
    add(h, at, gain * 0.8, gain * 1.2)


# Harmony (D major world, calm and open): Dmaj9 -> Bm11 -> Gmaj7#11 -> Aadd9
D9 = [50, 57, 61, 64, 66]
BM = [47, 54, 57, 61, 64]
G7 = [43, 50, 54, 57, 61]
A9 = [45, 52, 57, 59, 64]

# --- before the strike: two long breaths of pad, the second brighter, swelling into the hit ---
pad(D9, 0.0, 5.6, 0.32, bright=900, attack=2.5)
pad(BM, 5.2, T_STRIKE - 5.2, 0.34, bright=1500, attack=1.5, release=0.4)
# a reversed swell: rising noise-pad into the downbeat
n = int(SR * 2.0)
sw = lp(rng.standard_normal(n), 2500) * (np.arange(n) / n) ** 3 * 0.06
add(sw, T_STRIKE - 2.0)

# --- after the strike: 32 beats in four 8-beat bars ---
prog = [D9, G7, BM, A9]
arp = [0, 2, 4, 3, 1, 3, 4, 2]
for bar in range(4):
    t0 = T_STRIKE + bar * 8 * BEAT
    chord = prog[bar]
    pad(chord, t0, 8 * BEAT, 0.28 + bar * 0.02, bright=1600 + bar * 300, attack=0.4, release=0.8)
    for b in range(8):
        tb = t0 + b * BEAT
        if b % 4 == 0:
            kick(tb, 0.35 if bar else 0.0)  # first bar: let the strike ring alone
        if bar >= 2 and b % 2 == 1:
            air(tb, 0.05)
        for e in range(2):  # eighth-note plucks from bar 2
            if bar >= 1:
                m = chord[arp[(b * 2 + e) % 8]] + 12
                pluck(m, tb + e * BEAT / 2, 0.11 if e == 0 else 0.07, pan=math.sin((b * 2 + e) * 0.8) * 0.5)

# --- the final hit: resolved D chord, held to the end ---
pad([38, 50, 57, 62, 66, 69], T_HIT, DUR - T_HIT, 0.42, bright=2200, attack=0.02, release=2.0)
kick(T_HIT, 0.5)

# hall
ir_n = int(SR * 2.8)
ir = lp(rng.standard_normal(ir_n), 5000) * np.exp(-np.arange(ir_n) / SR / 0.8)
ir /= np.sqrt(np.sum(ir ** 2))
wl, wr = fftconvolve(L, ir)[: len(L)], fftconvolve(R, np.roll(ir, 37))[: len(R)]
mix = np.stack([L + wl * 0.3, R + wr * 0.3], 1)[: int(SR * DUR)]
# 1.2 s fade at the end
f = int(SR * 1.2)
mix[-f:] *= np.linspace(1, 0, f)[:, None]
mix = mix / np.max(np.abs(mix)) * 0.89
wavfile.write(sys.argv[1] if len(sys.argv) > 1 else "out/music.wav", SR, (mix * 32767).astype(np.int16))
print(f"music written, {60 / BEAT:.2f} bpm")
