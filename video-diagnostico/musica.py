#!/usr/bin/env python3
"""Compone una base musical de fondo (lo-fi / corporativa, 96 BPM, La menor: Am-F-C-G).
Sin samples ni descargas: todo sintetizado. Uso: python musica.py [segundos] [salida.wav]"""
import sys, wave
import numpy as np

SR, BPM = 48000, 96
BEAT = 60 / BPM; BAR = 4 * BEAT
dur = float(sys.argv[1]) if len(sys.argv) > 1 else 80
out = sys.argv[2] if len(sys.argv) > 2 else "musica.wav"
bars = int(np.ceil(dur / BAR)) + 1
n = int(bars * BAR * SR)
L, R = np.zeros(n, np.float32), np.zeros(n, np.float32)
rng = np.random.default_rng(3)
hz = lambda m: 440 * 2 ** ((m - 69) / 12)

# acordes (voicing medio) y bajo
PROG = [([57, 60, 64, 69], 45), ([53, 57, 60, 65], 41), ([55, 60, 64, 67], 48), ([55, 59, 62, 67], 43)]

def put(buf, t0, sig):
    i = int(t0 * SR); j = min(n, i + len(sig))
    if i < n: buf[i:j] += sig[: j - i]

def lowpass(x, a):
    y = np.empty_like(x); acc = 0.0
    for k in range(len(x)): acc += a * (x[k] - acc); y[k] = acc
    return y

def saw(f, t, harm=10):
    return sum(np.sin(2 * np.pi * f * h * t) / h for h in range(1, harm + 1) if f * h < 9000)

def pad(notes, d):
    t = np.arange(int(d * SR)) / SR
    env = np.minimum(1, t / 0.6) * np.minimum(1, (d - t) / 0.5).clip(0, 1)
    l = sum(saw(hz(m) * 0.997, t) for m in notes); r = sum(saw(hz(m) * 1.003, t) for m in notes)
    return (0.035 * l * env).astype(np.float32), (0.035 * r * env).astype(np.float32)

def keys(m, d=0.9):
    t = np.arange(int(d * SR)) / SR; f = hz(m)
    s = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t) + 0.1 * np.sin(6 * np.pi * f * t)
    return (0.09 * s * np.exp(-t * 5) * np.minimum(1, t / 0.004)).astype(np.float32)

def bass(m, d):
    t = np.arange(int(d * SR)) / SR
    s = np.tanh(1.6 * np.sin(2 * np.pi * hz(m) * t))
    env = np.minimum(1, t / 0.01) * np.exp(-t * 1.8)
    return (0.16 * s * env).astype(np.float32)

def kick():
    t = np.arange(int(0.35 * SR)) / SR
    f = 45 + 75 * np.exp(-t * 30)
    return (0.55 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)).astype(np.float32)

def clap():
    t = np.arange(int(0.25 * SR)) / SR; x = rng.standard_normal(len(t)).astype(np.float32)
    x = np.diff(x, prepend=0) * 0.5; x = lowpass(x, 0.35)
    return (0.22 * x * np.exp(-t * 16)).astype(np.float32)

def hat():
    t = np.arange(int(0.06 * SR)) / SR; x = np.diff(rng.standard_normal(len(t)).astype(np.float32), prepend=0)
    return (0.045 * x * np.exp(-t * 70)).astype(np.float32)

K, C, Hh = kick(), clap(), hat()
ARP = [0, 1, 2, 3, 2, 1, 2, 3]            # patrón de arpegio en corcheas
for b in range(bars):
    notes, root = PROG[b % 4]
    t0 = b * BAR
    pl, pr = pad(notes, BAR + 0.4); put(L, t0, pl); put(R, t0, pr)
    for e in range(8):                     # arpegio en corcheas, una octava arriba
        k = keys(notes[ARP[e]] + 12)
        put(L, t0 + e * BEAT / 2, k * (0.9 if e % 2 else 1.0)); put(R, t0 + e * BEAT / 2 + 0.012, k * 0.8)
    drums = 2 <= b < bars - 3              # sin batería al principio ni al final
    if drums:
        for beat in range(4):
            tb = t0 + beat * BEAT
            put(L, tb, bass(root, BEAT * 0.95)); put(R, tb, bass(root, BEAT * 0.95))
            if beat in (0, 2): put(L, tb, K); put(R, tb, K)
            if beat == 2 and b % 2: put(L, tb + BEAT / 2, K * 0.6); put(R, tb + BEAT / 2, K * 0.6)
            if beat in (1, 3): put(L, tb, C); put(R, tb + 0.008, C)
            for h in range(2):
                hh = Hh * (1.0 if h else 0.6); put(L, tb + h * BEAT / 2, hh * 0.8); put(R, tb + h * BEAT / 2 + 0.004, hh)
    else:
        put(L, t0, bass(root, BAR) * 0.7); put(R, t0, bass(root, BAR) * 0.7)

m = int(dur * SR)
st = np.stack([L[:m], R[:m]], 1)
fade = int(2.5 * SR); st[-fade:] *= np.linspace(1, 0, fade)[:, None]
st[: int(0.3 * SR)] *= np.linspace(0, 1, int(0.3 * SR))[:, None]
st = np.tanh(st / (np.abs(st).max() + 1e-9) * 1.2) * 0.85
with wave.open(out, "w") as f:
    f.setnchannels(2); f.setsampwidth(2); f.setframerate(SR)
    f.writeframes((st * 32767).astype(np.int16).tobytes())
print("ok", out, f"{dur:.1f}s")
