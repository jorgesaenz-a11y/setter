#!/usr/bin/env python3
"""Arma el video vertical (1080x1920) para WhatsApp a partir de cortes.json.
Uso: python3 editar.py <carpeta_con_mp4s> <salida.mp4>

Qué hace:
- Cada corte: difumina caras/nombres de clientes ("difuminar"), quita silencios y muletillas
  usando los tiempos por palabra ("subtitulos"), y hace un zoom alternado en cada salto
  más un zoom lento continuo. Fondo: la misma imagen desenfocada.
- Une las piezas con transiciones, con sonido "whoosh" en cada una.
- Subtítulos palabra por palabra (la palabra actual en amarillo), títulos y textos animados.
- Barra de progreso abajo y sonidos "pop" al aparecer los títulos.
"""
import json, subprocess, sys, os, tempfile, shutil, wave
import numpy as np

W, H, FPS, SR = 1080, 1920, 30, 48000
T = 0.4                                  # duración de cada transición
TRANS = ["zoomin", "slideup", "circleopen", "smoothleft", "fadewhite", "slidedown"]
YELLOW, WHITE = "&H003FD2FF&", "&H00FFFFFF&"
FILLERS = {"eh", "em", "emm", "mmm", "mm", "ehh", "ajá", "aja", "este,", "eh,", "em,", "mmm,"}
GAP = 0.30                               # pausas más largas que esto se cortan
PAD_IN, PAD_OUT = 0.08, 0.14

here = os.path.dirname(os.path.abspath(__file__))
cfg = json.load(open(os.path.join(here, "cortes.json"), encoding="utf-8"))
src, out = sys.argv[1], os.path.abspath(sys.argv[2])
tmp = tempfile.mkdtemp()
FONTS = "C\\:/Windows/Fonts" if os.name == "nt" else "/usr/share/fonts"
F_CAP, F_TIT = ("Arial Black", "Segoe UI Black") if os.name == "nt" else ("DejaVu Sans", "DejaVu Sans")

def run(args, cwd=None): subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], check=True, cwd=cwd)
def probe(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p], capture_output=True, text=True)
    return float(r.stdout.strip())
AUD = ["-c:a", "aac", "-b:a", "160k", "-ar", str(SR), "-ac", "2"]
VID = ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS)]

# ---------- 1. Tramos sin silencios ni muletillas ----------
def tramos(c):
    words = [w for w in c.get("subtitulos", []) if w[2].lower().strip("¿?¡!.,") not in FILLERS and w[2].lower() not in FILLERS]
    if not words:
        return [[0.0, c["hasta"] - c["desde"]]], []
    iv = []
    for s, e, _ in words:
        a, b = max(0.0, s - PAD_IN), min(c["hasta"] - c["desde"], e + PAD_OUT)
        if iv and a - iv[-1][1] <= GAP - PAD_IN - PAD_OUT:
            iv[-1][1] = max(iv[-1][1], b)
        else:
            iv.append([a, b])
    # las palabras con su tiempo dentro del corte ya recortado
    off, offs = 0.0, []
    for a, b in iv: offs.append(off); off += b - a
    remap = []
    for s, e, t in words:
        k = max(i for i, (a, b) in enumerate(iv) if s >= a - 1e-6)
        remap.append([offs[k] + s - iv[k][0], offs[k] + min(e, iv[k][1]) - iv[k][0], t])
    return iv, remap

def corte_clip(i, c):
    iv, words = tramos(c)
    d = sum(b - a for a, b in iv)
    # difuminado de caras y nombres (coordenadas del video original)
    blur, s = "", "[0:v]"
    for j, (x, y, w, h) in enumerate(c.get("difuminar", [])):
        r = max(2, min(40, min(w, h) // 4 - 1))
        blur += f"{s}split[m{j}][c{j}];[c{j}]crop={w}:{h}:{x}:{y},boxblur={r}:6[k{j}];[m{j}][k{j}]overlay={x}:{y}[d{j}];"
        s = f"[d{j}]"
    n = len(iv)
    fc = blur + f"{s}split={n}" + "".join(f"[v{k}]" for k in range(n)) + ";"
    fc += "[0:a]asplit=" + str(n) + "".join(f"[a{k}]" for k in range(n)) + ";"
    for k, (a, b) in enumerate(iv):
        fc += f"[v{k}]trim=start={a:.3f}:end={b:.3f},setpts=PTS-STARTPTS[tv{k}];[a{k}]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.02,afade=t=out:st={b-a-0.03:.3f}:d=0.03[ta{k}];"
    fc += "".join(f"[tv{k}][ta{k}]" for k in range(n)) + f"concat=n={n}:v=1:a=1[cv][ca];"
    # zoom: lento y continuo + "golpe" de zoom en cada salto (alterna 0% / 7%)
    t0, punch = 0.0, []
    for k, (a, b) in enumerate(iv):
        if k % 2: punch.append(f"between(it,{t0:.3f},{t0 + b - a:.3f})")
        t0 += b - a
    pz = "+".join(punch) or "0"
    z = f"(1+0.04*it/{d:.3f})*(1+0.07*({pz}))"
    fh = round(W * 720 / 1280 / 2) * 2
    fc += (f"[cv]split[x][y];[x]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=28:2,eq=brightness=-0.22:saturation=1.2[bg];"
           f"[y]scale={W*2}:-2,zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{fh}:fps={FPS}[fg];"
           f"[bg][fg]overlay=(W-w)/2:(H-h)/2,fps={FPS},format=yuv420p,tpad=stop_mode=clone:stop_duration={T + 0.1}[v];"
           f"[ca]loudnorm=I=-15:TP=-1.5,aresample={SR},apad=pad_dur={T + 0.1}[au]")
    # al final queda la imagen congelada y en silencio durante la transición: no se pierde ninguna palabra
    p = os.path.join(tmp, f"{i:02d}.mp4")
    d += T + 0.1
    run(["-ss", f"{c['desde']:.3f}", "-t", f"{c['hasta'] - c['desde'] + 0.3:.3f}", "-i", os.path.join(src, c["archivo"]),
         "-filter_complex", fc, "-map", "[v]", "-map", "[au]", "-t", f"{d:.3f}", *VID, *AUD, p])
    return p, d, words, iv

def card_clip(name, dur):
    p = os.path.join(tmp, name)
    run(["-f", "lavfi", "-i", f"gradients=s={W}x{H}:c0=0x0E1116:c1=0x1A2340:c2=0x0E1116:nb_colors=3:speed=0.015:d={dur}:r={FPS}",
         "-f", "lavfi", "-i", f"anullsrc=r={SR}:cl=stereo", "-t", str(dur), *VID, *AUD, p])
    return p, dur

# ---------- 2. Piezas ----------
pieces = [("intro", *card_clip("00_intro.mp4", 3.2), None, None)]
for i, c in enumerate(cfg["cortes"], 1):
    p, d, words, iv = corte_clip(i, c)
    print(f"  corte {i}: {c['hasta']-c['desde']:.1f}s -> {d:.1f}s ({len(iv)} tramos)")
    pieces.append(("corte", p, d, c, words))
pieces.append(("outro", *card_clip("99_outro.mp4", 6.0), None, None))
starts, t = [], 0.0
for k, pc in enumerate(pieces):
    starts.append(t); t += pc[2] - T
TOTAL = starts[-1] + pieces[-1][2]

# ---------- 3. Textos animados y subtítulos (ASS) ----------
def ts(x):
    x = max(0, x); h = int(x // 3600); m = int(x % 3600 // 60); s = x % 60
    return f"{h}:{m:02d}:{s:05.2f}"
def esc(t): return t.replace("{", "(").replace("}", ")")
try:
    from PIL import ImageFont
    _f = ImageFont.truetype(os.path.join(FONTS.replace("\\:", ":"), "ariblk.ttf"), 74)
    def _w(s): return _f.getlength(s)
except Exception:
    def _w(s): return len(s) * 58
def ancho(ch):   # ancho en px del bloque, con la palabra más larga resaltada al 110 %
    tx = [x[2].upper() for x in ch]
    return _w(" ".join(tx)) + 0.1 * max(_w(t) for t in tx) + 14
ev, sfx = [], []          # sfx: (tiempo, tipo)
POP = "\\fscx30\\fscy30\\t(0,140,\\fscx112\\fscy112)\\t(140,240,\\fscx100\\fscy100)"
for k, pc in enumerate(pieces):
    tipo, st, d = pc[0], starts[k], pc[2]
    if k: sfx.append((st - 0.05, "whoosh"))
    if tipo in ("intro", "outro"):
        lines = cfg["intro" if tipo == "intro" else "outro"]
        y, delay = 760 if tipo == "intro" else 700, 0.25
        for j, l in enumerate(lines):
            big = l.startswith("#"); txt = esc(l.lstrip("# "))
            a = st + delay + j * 0.28
            if big:
                extra = ""
                if "GRATIS" in txt:
                    extra = "\\t(600,900,\\fscx116\\fscy116)\\t(900,1200,\\fscx100\\fscy100)\\t(1800,2100,\\fscx116\\fscy116)\\t(2100,2400,\\fscx100\\fscy100)"
                    sfx.append((a + 0.1, "ding"))
                else:
                    sfx.append((a, "pop"))
                ev.append(f"Dialogue: 2,{ts(a)},{ts(st + d - 0.25)},Big,,0,0,0,,{{\\pos(540,{y})\\fad(0,200){POP}{extra}}}{txt}")
                y += 120
            else:
                y += 10
                ev.append(f"Dialogue: 2,{ts(a + 0.15)},{ts(st + d - 0.25)},Small,,0,0,0,,{{\\move(540,{y + 40},540,{y},0,300)\\fad(300,200)}}{txt}")
                y += 76
        continue
    c, words = pc[3], pc[4]
    a = st + 0.15
    ev.append(f"Dialogue: 3,{ts(a)},{ts(st + d - 0.2)},Title,,0,0,0,,{{\\move(540,170,540,300,0,280)\\fad(150,200)}}{esc(c['titulo'])}")
    ev.append(f"Dialogue: 3,{ts(a + 0.45)},{ts(st + d - 0.2)},Box,,0,0,0,,{{\\move(540,1760,540,1640,0,280)\\fad(150,200)}}{esc(c['resumen'])}")
    sfx += [(a, "pop"), (a + 0.45, "pop2")]
    # subtítulos: bloques de hasta 3 palabras; la palabra que suena va en amarillo
    # bloques que caben en UNA línea (máx. 900 px, contando la palabra resaltada al 110 %)
    chunks, cur = [], []
    for w in words:
        if cur and ancho(cur + [w]) > 900:
            chunks.append(cur); cur = []
        cur.append(w)
        if len(cur) == 3 or w[2][-1:] in ".,?:!;":
            chunks.append(cur); cur = []
    if cur: chunks.append(cur)
    for n, ch in enumerate(chunks):
        sig = chunks[n + 1][0][0] if n + 1 < len(chunks) else None   # inicio del siguiente bloque
        for j, w in enumerate(ch):
            b = ch[j + 1][0] if j + 1 < len(ch) else w[1] + 0.12
            if sig is not None: b = min(b, sig)                      # nunca dos bloques a la vez
            if b <= w[0]: continue
            parts = []
            for q, x in enumerate(ch):
                tx = esc(x[2].upper())
                parts.append(f"{{\\c{YELLOW}\\fscx110\\fscy110}}{tx}{{\\r}}" if q == j else tx)
            anim = "{\\fscx80\\fscy80\\t(0,90,\\fscx100\\fscy100)}" if j == 0 else ""
            ev.append(f"Dialogue: 1,{ts(st + w[0])},{ts(st + b)},Cap,,0,0,0,,{anim}{{\\q2\\pos(540,1420)}}" + " ".join(parts))
ass = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{F_CAP},74,{WHITE},{WHITE},&H00000000&,&H90000000&,1,0,0,0,100,100,0,0,1,7,3,5,60,60,0,1
Style: Title,{F_TIT},62,{YELLOW},{YELLOW},&H50000000&,&H50000000&,1,0,0,0,100,100,1,0,3,20,0,5,40,40,0,1
Style: Box,{F_TIT},44,{WHITE},{WHITE},&H50000000&,&H50000000&,1,0,0,0,100,100,0,0,3,18,0,5,40,40,0,1
Style: Big,{F_TIT},92,{YELLOW},{YELLOW},&H00000000&,&H80000000&,1,0,0,0,100,100,0,0,1,4,4,5,40,40,0,1
Style: Small,{F_TIT},46,{WHITE},{WHITE},&H00000000&,&H80000000&,1,0,0,0,100,100,0,0,1,2,2,5,40,40,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(ev) + "\n"
open(os.path.join(tmp, "subs.ass"), "w", encoding="utf-8").write(ass)

# ---------- 4. Efectos de sonido (sintetizados) ----------
n = int((TOTAL + 1) * SR); fx = np.zeros(n, np.float32); rng = np.random.default_rng(7)
def add(t0, sig):
    i = int(max(0, t0) * SR); j = min(n, i + len(sig)); fx[i:j] += sig[: j - i]
def whoosh(d=0.55):
    m = int(d * SR); x = rng.standard_normal(m).astype(np.float32); y = np.zeros(m, np.float32); acc = 0.0
    tt = np.arange(m) / m
    cut = 0.02 + 0.25 * np.sin(np.pi * tt) ** 2        # el filtro se abre y se cierra
    for k in range(m): acc += cut[k] * (x[k] - acc); y[k] = acc
    env = np.sin(np.pi * tt) ** 1.5
    return 0.55 * y * env / (np.abs(y).max() + 1e-9)
def pop(f0=500, f1=1400, d=0.11, g=0.35):
    tt = np.arange(int(d * SR)) / SR; f = f0 + (f1 - f0) * tt / d
    return (g * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 38)).astype(np.float32)
def ding(d=1.2):
    tt = np.arange(int(d * SR)) / SR
    return (0.22 * (np.sin(2 * np.pi * 1318.5 * tt) + 0.6 * np.sin(2 * np.pi * 1975.5 * tt)) * np.exp(-tt * 3.5)).astype(np.float32)
W_SIG = whoosh()
for t0, kind in sfx:
    if kind == "whoosh": add(t0 - 0.25, W_SIG)
    elif kind == "pop": add(t0, pop())
    elif kind == "pop2": add(t0, pop(700, 1700, g=0.22))
    elif kind == "ding": add(t0, ding())
fx = np.clip(fx, -1, 1)
with wave.open(os.path.join(tmp, "sfx.wav"), "w") as f:
    f.setnchannels(1); f.setsampwidth(2); f.setframerate(SR); f.writeframes((fx * 32767).astype(np.int16).tobytes())

# ---------- 5. Unión final ----------
args, fc = [], ""
for pc in pieces: args += ["-i", pc[1]]
N = len(pieces)
args += ["-i", "sfx.wav", "-f", "lavfi", "-i", f"color=c=0xFFD23F:s={W}x12:r={FPS}:d={TOTAL:.3f}"]
# música de fondo: la de cortes.json ("musica": "archivo.mp3") o una base compuesta por musica.py
mus = cfg.get("musica")
if mus: mus = os.path.abspath(os.path.join(src, mus))
else:
    mus = os.path.join(tmp, "musica.wav")
    subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "musica.py"), f"{TOTAL + 1:.2f}", mus], check=True)
args += ["-stream_loop", "-1", "-i", mus]
MUS_VOL = cfg.get("musica_volumen", 0.30)
pv = "[0:v]"
for k in range(1, N):
    fc += f"{pv}[{k}:v]xfade=transition={TRANS[(k - 1) % len(TRANS)]}:duration={T}:offset={starts[k]:.3f}[xv{k}];"
    pv = f"[xv{k}]"
# audio: cada pieza entra en su momento, sin mezclarse con la anterior (que termina en silencio)
for k in range(N):
    fc += f"[{k}:a]adelay=delays={int(starts[k] * 1000)}:all=1[ad{k}];"
fc += "".join(f"[ad{k}]" for k in range(N)) + f"amix=inputs={N}:duration=longest:normalize=0[voz];"
pa = "[voz]"
fc += (f"{pv}drawbox=x=0:y={H-12}:w={W}:h=12:color=black@0.45:t=fill[pb];"
       f"[pb][{N+1}:v]overlay=x='-w+w*t/{TOTAL:.3f}':y={H-12}:eval=frame:shortest=1[pv];"
       f"[pv]ass=subs.ass:fontsdir='{FONTS}',format=yuv420p[v];"
       f"[{N}:a]aformat=channel_layouts=stereo,volume=0.9[fx];"
       f"{pa}aformat=channel_layouts=stereo,asplit[voz1][vsc];"
       # la música baja sola cuando alguien habla (ducking) y se desvanece al final
       f"[{N+2}:a]aformat=sample_rates={SR}:channel_layouts=stereo,atrim=0:{TOTAL:.3f},volume={MUS_VOL},"
       f"afade=t=in:d=0.4,afade=t=out:st={TOTAL-2.5:.3f}:d=2.5[m0];"
       f"[m0][vsc]sidechaincompress=threshold=0.015:ratio=6:attack=25:release=450[mus];"
       f"[voz1][fx][mus]amix=inputs=3:duration=first:normalize=0,alimiter=limit=0.95[a]")
run([*args, "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-t", f"{TOTAL:.3f}", *VID, *AUD, "-movflags", "+faststart", out], cwd=tmp)
print(f"Listo: {out} ({probe(out):.1f} s, {os.path.getsize(out)/1e6:.1f} MB)")

# ---------- 6. Datos para la vista de editor ----------
prev = os.path.join(os.path.dirname(out), "vista_previa", "clips"); os.makedirs(prev, exist_ok=True)
linea = []
for k, pc in enumerate(pieces):
    shutil.copy(pc[1], os.path.join(prev, os.path.basename(pc[1])))
    linea.append({"archivo": os.path.basename(pc[1]), "inicio": round(starts[k], 3), "dur": round(pc[2], 3),
                  "palabras": pc[4] if pc[0] == "corte" else None,
                  "tramos": [[round(a, 2), round(b, 2)] for a, b in tramos(pc[3])[0]] if pc[0] == "corte" else None})
json.dump({"total": round(TOTAL, 3), "transicion": T, "transiciones": TRANS, "piezas": linea, "sfx": sfx},
          open(os.path.join(os.path.dirname(prev), "linea.json"), "w", encoding="utf-8"), ensure_ascii=False)
shutil.copy(os.path.join(tmp, "subs.ass"), os.path.join(os.path.dirname(prev), "subtitulos.ass"))
