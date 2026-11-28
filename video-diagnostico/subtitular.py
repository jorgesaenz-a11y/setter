#!/usr/bin/env python3
"""Transcribe cada corte con tiempos por palabra y los guarda en cortes.json ("subtitulos").
Tiempos relativos al inicio del corte. Después se pueden corregir a mano en cortes.json.
Uso: python subtitular.py [--forzar]"""
import json, os, subprocess, sys, tempfile, wave
import numpy as np
from faster_whisper import WhisperModel

here = os.path.dirname(os.path.abspath(__file__))
p = os.path.join(here, "cortes.json")
cfg = json.load(open(p, encoding="utf-8"))
m = WhisperModel("small", device="cpu", compute_type="int8")
for c in cfg["cortes"]:
    if c.get("subtitulos") and "--forzar" not in sys.argv:
        continue
    wav = os.path.join(tempfile.mkdtemp(), "a.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(c["desde"]), "-t", str(c["hasta"] - c["desde"]),
                    "-i", os.path.join(here, c["archivo"]), "-ac", "1", "-ar", "16000", wav], check=True)
    with wave.open(wav) as f:
        a = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32768
    segs, _ = m.transcribe(a, language="es", word_timestamps=True)
    c["subtitulos"] = [[round(w.start, 2), round(w.end, 2), w.word.strip()] for s in segs for w in s.words]
    print(c["archivo"], c["desde"], "->", " ".join(w[2] for w in c["subtitulos"]))
json.dump(cfg, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
