"""Sound design for the launch film, synthesised from scratch (we own every sample).

Events are placed on the same frame numbers the picture uses (60 fps), so picture and sound cannot drift.
Usage: python scripts/sfx.py out/sfx.wav
"""
import math
import sys

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, fftconvolve, sosfilt

SR = 48000
FPS = 60
DUR = 30.0
STRIKE_F = 672
rng = np.random.default_rng(7)
L = np.zeros(int(SR * DUR) + SR)
R = np.zeros_like(L)


def t_of(frame):
    return frame / FPS


def place(sig, at_s, gain=1.0, pan=0.0):
    i = int(at_s * SR)
    n = min(len(sig), len(L) - i)
    if n <= 0:
        return
    lg, rg = math.cos((pan + 1) * math.pi / 4), math.sin((pan + 1) * math.pi / 4)
    L[i:i + n] += sig[:n] * gain * lg * 1.414
    R[i:i + n] += sig[:n] * gain * rg * 1.414


def env(n, a=0.002, d=0.2):
    t = np.arange(n) / SR
    return np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / d)


def bp(x, lo, hi, order=2):
    return sosfilt(butter(order, [lo, hi], btype="band", fs=SR, output="sos"), x)


def lp(x, hi, order=2):
    return sosfilt(butter(order, hi, btype="low", fs=SR, output="sos"), x)


def hp(x, lo, order=2):
    return sosfilt(butter(order, lo, btype="high", fs=SR, output="sos"), x)


def noise(sec):
    return rng.standard_normal(int(SR * sec))


def sine(freq, sec, phase=0.0):
    t = np.arange(int(SR * sec)) / SR
    return np.sin(2 * math.pi * freq * t + phase)


def bell(freq, sec=1.6, decay=0.5, partials=((1, 1), (2.76, 0.5), (5.4, 0.25), (8.93, 0.12))):
    n = int(SR * sec)
    t = np.arange(n) / SR
    out = sum(a * np.sin(2 * math.pi * freq * m * t) * np.exp(-t / (decay / m ** 0.6)) for m, a in partials)
    return out * env(n, 0.001, 10)


# ---------- the typing (same rhythm as the picture) ----------
def schedule():
    line = "Keep a quarter ready.|Let the rest earn."
    out, t = [], 26.0
    for i, ch in enumerate(line):
        if ch == "|":
            t += 26
            out.append((t, " "))
            continue
        out.append((t, ch))
        rnd = abs(math.fmod(math.sin(i * 12.9898) * 43758.5453, 1))
        t += 2.6 + rnd * 2.2 + (1.2 if ch == " " else 0) + (10 if ch == "." else 0)
    return out


def key(space=False):
    n = int(SR * 0.05)
    click = bp(noise(0.05), 2500, 9000) * env(n, 0.0005, 0.006)
    body = lp(noise(0.05), 900) * env(n, 0.001, 0.018) * (1.6 if space else 1)
    return click * 0.5 + body * 0.9


for k, (f, ch) in enumerate(schedule()):
    place(key(ch == " "), t_of(f), gain=0.16 * (0.75 + 0.5 * rng.random()), pan=-0.15 + 0.3 * rng.random())

# ---------- air bed: room tone that opens at the strike ----------
bed = lp(noise(DUR), 500) * 0.012
place(bed, 0)

# ---------- Stella listens: a soft rising shimmer ----------
sh = sum(sine(f0, 1.4) * 0.2 for f0 in (1320, 1760, 2217))
sh *= env(len(sh), 0.25, 0.5)
place(sh, t_of(246), 0.05)
# highlights
for f in (282, 300):
    place(bell(2093, 0.6, 0.12), t_of(f), 0.05, pan=0.2)
# 12 fps pencil scribble around "a quarter"
for k in range(7):
    s = bp(noise(0.08), 1800, 6000) * env(int(SR * 0.08), 0.004, 0.03)
    place(s, t_of(276 + k * 5), 0.09 * (0.7 + 0.5 * rng.random()), pan=-0.1)

# ---------- rule chips: four chimes, rising ----------
for i, freq in enumerate((659.25, 783.99, 987.77, 1174.66)):
    place(bell(freq, 2.0, 0.55), t_of(318 + i * 7), 0.11, pan=-0.45 + i * 0.3)
# ring locks: tiny detents
for i in range(4):
    d = bp(noise(0.03), 3000, 8000) * env(int(SR * 0.03), 0.0003, 0.004)
    place(d, t_of(510 + i * 4), 0.12, pan=-0.3 + i * 0.2)

# ---------- the descent: riser into the strike ----------
dur = t_of(STRIKE_F - 585)
n = int(SR * dur)
tt = np.arange(n) / SR
riser = np.zeros(n)
x = noise(dur)
# sweep a low-pass upward in chunks for a whoosh that gathers speed
chunks = 40
for c in range(chunks):
    a, b = c * n // chunks, (c + 1) * n // chunks
    cut = 300 + (c / chunks) ** 2 * 7000
    riser[a:b] = lp(x[max(0, a - 2000):b], cut)[-(b - a):]
riser *= (tt / dur) ** 2.2
sub = np.sin(2 * math.pi * np.cumsum(40 + 30 * (tt / dur)) / SR) * (tt / dur) ** 2
place(riser * 0.22 + sub * 0.18, t_of(585))

# ---------- THE STRIKE ----------
n = int(SR * 4.0)
t = np.arange(n) / SR
thump = np.sin(2 * math.pi * (38 + 70 * np.exp(-t / 0.05)) * t) * np.exp(-t / 0.35)
crack = hp(noise(4.0), 1500) * np.exp(-t / 0.012)
metal = bell(392, 4.0, 1.6, ((1, 1), (2.76, 0.7), (5.4, 0.45), (8.93, 0.3), (13.3, 0.18)))
strike = thump * 0.9 + crack * 0.35 + metal * 0.35
place(strike, t_of(STRIKE_F), 0.9)
# engraving race around the rim: a glitter of ticks
for k in range(34):
    tk = bp(noise(0.02), 4000, 12000) * env(int(SR * 0.02), 0.0002, 0.003)
    place(tk, t_of(STRIKE_F + 2 + k), 0.05 * (1 - k / 40), pan=math.sin(k / 34 * 2 * math.pi) * 0.7)
# the light sweep: a shimmer swell
sw = sum(sine(f0, 1.8, rng.random() * 6) for f0 in (2637, 3136, 3951)) * 0.25
sw *= np.sin(np.linspace(0, math.pi, len(sw))) ** 2
place(sw, t_of(STRIKE_F + 16), 0.035)

# ---------- inside the token: the coin splits into three wedges ----------
for i in range(3):
    n = int(SR * 0.5)
    t = np.arange(n) / SR
    slide = bp(noise(0.5), 600, 3000) * np.sin(np.linspace(0, math.pi, n)) ** 3 * 0.5
    clack = np.sin(2 * math.pi * 180 * t) * np.exp(-t / 0.05) * (t > 0.32)
    place(slide * 0.12 + clack * 0.25, t_of(930 + i * 10), 1, pan=[-0.3, 0.35, 0.1][i])
# rows: glass ticks
for i in range(3):
    place(bell(1567.98 * (1 + i * 0.122), 0.9, 0.18), t_of(952 + i * 8), 0.07, pan=0.45)
# price check: two soft confirms
place(bell(1318.5, 0.6, 0.12), t_of(1040), 0.05, pan=0.4)
place(bell(1975.5, 0.6, 0.12), t_of(1046), 0.05, pan=0.4)
# Treasuries drift out: a slight detuned wobble; keeper pulls it back: a settling two-note
n = int(SR * 1.2)
t = np.arange(n) / SR
wob = (np.sin(2 * math.pi * 220 * t) + np.sin(2 * math.pi * 226 * t)) * env(n, 0.2, 0.5) * 0.5
place(wob, t_of(1105), 0.07, pan=0.2)
place(bell(587.33, 1.2, 0.35), t_of(1170), 0.09, pan=0.2)
place(bell(880.0, 1.4, 0.45), t_of(1180), 0.09, pan=0.2)

# ---------- from anywhere: Base -> Circle -> the coin ----------
dur = t_of(1440 - 1350)
n = int(SR * dur)
tt = np.arange(n) / SR
x = noise(dur)
wh = np.zeros(n)
for c in range(30):
    a, b = c * n // 30, (c + 1) * n // 30
    cut = 400 + math.sin(c / 30 * math.pi) * 5000
    wh[a:b] = bp(x[max(0, a - 2000):b], 150, cut)[-(b - a):]
pan_curve = np.linspace(-0.8, 0.7, n)
wh *= np.sin(np.linspace(0, math.pi, n)) ** 2
place(wh * (1 - pan_curve) * 0.5 * 0.3, t_of(1350), 1, pan=-0.6)
place(wh * (1 + pan_curve) * 0.5 * 0.3, t_of(1350), 1, pan=0.6)
n = int(SR * 1.5)
t = np.arange(n) / SR
land = np.sin(2 * math.pi * (55 + 60 * np.exp(-t / 0.04)) * t) * np.exp(-t / 0.25)
place(land * 0.5 + bell(1046.5, 1.5, 0.5) * 0.12, t_of(1440), 1, pan=0.5)

# ---------- payoff ----------
for f, g in ((1596, 0.06), (1626, 0.06)):
    n = int(SR * 0.3)
    t = np.arange(n) / SR
    place(np.sin(2 * math.pi * 140 * t) * np.exp(-t / 0.06), t_of(f), g * 2.5)
# "Enforced." lands on the hit
n = int(SR * 4.0)
t = np.arange(n) / SR
boom = np.sin(2 * math.pi * (42 + 40 * np.exp(-t / 0.06)) * t) * np.exp(-t / 0.6)
place(boom * 0.7 + bell(523.25, 4.0, 1.4) * 0.22 + bell(784, 4.0, 1.2) * 0.12, t_of(1664), 0.8)
# logo: a final soft chord
for i, fr in enumerate((523.25, 659.25, 783.99, 1046.5)):
    place(bell(fr, 3.0, 1.1), t_of(1728 + i * 2), 0.06, pan=-0.3 + i * 0.2)

# ---------- room: a synthetic hall so it all lives in one space ----------
ir_n = int(SR * 2.2)
ir_t = np.arange(ir_n) / SR
ir = lp(noise(2.2), 6000) * np.exp(-ir_t / 0.55)
ir /= np.sqrt(np.sum(ir ** 2))
wetL = fftconvolve(L, ir)[: len(L)]
wetR = fftconvolve(R, ir[::-1][::-1] * 0.98)[: len(R)]
outL, outR = L + wetL * 0.22, R + wetR * 0.22
mix = np.stack([outL, outR], 1)[: int(SR * DUR)]
peak = np.max(np.abs(mix))
mix = mix / peak * 0.89  # -1 dBFS peak
wavfile.write(sys.argv[1] if len(sys.argv) > 1 else "out/sfx.wav", SR, (mix * 32767).astype(np.int16))
print("sfx written, peak normalised from", round(float(peak), 3))
