#!/usr/bin/env python3
"""Base musical intensa para testimonios (126 BPM, Do menor: Cm-Ab-Eb-Bb, bombo a negras,
bajo con "bombeo", sintetizador arpegiado). Todo sintetizado.
Uso: python musica_brutal.py <segundos> <salida.wav> [tiempo_del_drop]"""
import sys, wave
import numpy as np

SR, BPM = 48000, 126
BEAT = 60 / BPM; BAR = 4 * BEAT
dur = float(sys.argv[1]); out = sys.argv[2]
drop = float(sys.argv[3]) if len(sys.argv) > 3 else 2 * BAR
bars = int(np.ceil(dur / BAR)) + 2
n = int(bars * BAR * SR) + SR
L, R = np.zeros(n, np.float32), np.zeros(n, np.float32)
rng = np.random.default_rng(11)
hz = lambda m: 440 * 2 ** ((m - 69) / 12)
PROG = [([60, 63, 67, 72], 36), ([56, 60, 63, 68], 32), ([55, 58, 63, 67], 39), ([58, 62, 65, 70], 34)]

def put(buf, t0, sig, g=1.0):
    i = int(t0 * SR); j = min(n, i + len(sig))
    if 0 <= i < n: buf[i:j] += g * sig[: j - i]

def saw(f, t, harm=12):
    return sum(np.sin(2 * np.pi * f * h * t) / h for h in range(1, harm + 1) if f * h < 10000)

def pad(notes, d, det):
    t = np.arange(int(d * SR)) / SR
    env = np.minimum(1, t / 0.08) * np.clip((d - t) / 0.2, 0, 1)
    return (0.03 * sum(saw(hz(m) * det, t) for m in notes) * env).astype(np.float32)

def pluck(m, d=0.22):
    t = np.arange(int(d * SR)) / SR; f = hz(m)
    s = saw(f, t, 8) * np.exp(-t * 14)
    return (0.07 * s).astype(np.float32)

def bass(m, d):
    t = np.arange(int(d * SR)) / SR
    s = np.tanh(2.2 * (np.sin(2 * np.pi * hz(m) * t) + 0.4 * np.sin(4 * np.pi * hz(m) * t)))
    env = np.minimum(1, t / 0.005) * np.clip((d - t) / 0.02, 0, 1)
    return (0.2 * s * env).astype(np.float32)

def kick():
    t = np.arange(int(0.4 * SR)) / SR
    f = 48 + 110 * np.exp(-t * 35)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 7)
    click = rng.standard_normal(len(t)) * np.exp(-t * 400) * 0.3
    return (0.8 * np.tanh(1.5 * s) + click).astype(np.float32)

def clap():
    t = np.arange(int(0.3 * SR)) / SR; x = np.diff(rng.standard_normal(len(t)), prepend=0)
    env = np.exp(-t * 14) * (1 + 0.6 * (np.sin(2 * np.pi * 90 * t) > 0) * (t < 0.03))
    return (0.3 * x * env).astype(np.float32)

def hat(open_=False):
    d = 0.18 if open_ else 0.05
    t = np.arange(int(d * SR)) / SR; x = np.diff(np.diff(rng.standard_normal(len(t)), prepend=0), prepend=0)
    return (0.05 * x * np.exp(-t * (18 if open_ else 80))).astype(np.float32)

K, C, HC, HO = kick(), clap(), hat(), hat(True)
side = lambda tt: np.clip((tt % BEAT) / (BEAT * 0.45), 0.15, 1.0) ** 0.7   # bombeo
ARP = [0, 2, 1, 3, 2, 1, 3, 2]
for b in range(bars):
    notes, root = PROG[b % 4]
    t0 = b * BAR
    full = t0 >= drop - 1e-6
    for det, buf in ((0.995, L), (1.005, R)):
        p = pad(notes, BAR + 0.1, det)
        tt = t0 + np.arange(len(p)) / SR
        put(buf, t0, p * (side(tt) if full else 0.6))
    for e in range(16):                    # semicorcheas arpegiadas
        if not full and e % 2: continue
        pk = pluck(notes[ARP[e % 8]] + 12)
        put(L, t0 + e * BEAT / 4, pk, 0.9 if e % 4 else 1.1); put(R, t0 + e * BEAT / 4 + 0.009, pk, 0.8)
    if full:
        for beat in range(4):
            tb = t0 + beat * BEAT
            put(L, tb, K); put(R, tb, K)
            if beat in (1, 3): put(L, tb, C); put(R, tb + 0.006, C)
            put(L, tb + BEAT / 2, HO, 0.9); put(R, tb + BEAT / 2 + 0.003, HO)
            for q in (1, 3): put(L, tb + q * BEAT / 4, HC); put(R, tb + q * BEAT / 4, HC)
            for q in (1, 2, 3):            # bajo en las semicorcheas entre bombos
                bs = bass(root + (12 if q == 2 else 0), BEAT / 4 * 0.9); put(L, tb + q * BEAT / 4, bs); put(R, tb + q * BEAT / 4, bs)

m = int(dur * SR)
st = np.stack([L[:m], R[:m]], 1)
fade = int(1.5 * SR); st[-fade:] *= np.linspace(1, 0, fade)[:, None]
st = np.tanh(st / (np.abs(st).max() + 1e-9) * 1.4) * 0.9
with wave.open(out, "w") as f:
    f.setnchannels(2); f.setsampwidth(2); f.setframerate(SR)
    f.writeframes((st * 32767).astype(np.int16).tobytes())
print("ok", out, f"{dur:.1f}s")
