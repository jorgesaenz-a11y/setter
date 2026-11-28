#!/usr/bin/env python3
"""Video corto e impactante de testimonio (vertical 1080x1920) a partir de testimonio.json.
Mezcla la toma del celular (detrás de cámaras) con la pantalla compartida de Fathom; audio de Fathom.
Uso: python testimonio.py <salida.mp4>

Efectos: gancho con golpe y destello, zoom de impacto + temblor en las frases fuertes,
separación RGB en los golpes, textos que "caen" sobre la imagen, sello AGOTADO,
subtítulos palabra por palabra (números en verde), transiciones rápidas con whoosh,
boom / golpes / riser / caja registradora, música intensa con drop y barra de progreso.
"""
import json, os, subprocess, sys, tempfile, wave
import numpy as np

W, H, FPS, SR = 1080, 1920, 30, 48000
T = 0.25
TRANS = ["zoomin", "slideleft", "fadewhite", "slideup", "circleopen", "smoothright", "zoomin", "slidedown", "fadewhite", "slideleft"]
GAP, PAD_IN, PAD_OUT = 0.28, 0.07, 0.12
YEL, WHI, GRN, RED = "&H003FD2FF&", "&H00FFFFFF&", "&H0066E85A&", "&H003C3CFF&"
here = os.path.dirname(os.path.abspath(__file__))
cfg = json.load(open(os.path.join(here, "testimonio.json"), encoding="utf-8"))
out = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "testimonio_yair.mp4")
FATHOM, CEL = os.path.join(here, cfg["video"]), cfg["celular"]
tmp = os.path.join(here, "_cache_testimonio"); os.makedirs(tmp, exist_ok=True)
import hashlib
FONTS = "C\\:/Windows/Fonts"
AUD = ["-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-ac", "2"]
VID = ["-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-r", str(FPS)]
def run(a, cwd=None): subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *a], check=True, cwd=cwd)

def tramos(c):
    words, dur = c["subtitulos"], c["hasta"] - c["desde"]
    iv = []
    for s, e, _ in words:
        a, b = max(0.0, s - PAD_IN), min(dur, e + PAD_OUT)
        if iv and a - iv[-1][1] <= GAP - PAD_IN - PAD_OUT: iv[-1][1] = max(iv[-1][1], b)
        else: iv.append([a, b])
    offs, o = [], 0.0
    for a, b in iv: offs.append(o); o += b - a
    def loc(x):                                   # tiempo relativo al corte -> tiempo ya recortado
        k = max([i for i, (a, b) in enumerate(iv) if x >= a - 1e-6] or [0])
        return offs[k] + min(max(x - iv[k][0], 0), iv[k][1] - iv[k][0])
    remap = [[loc(s), loc(min(e, iv[-1][1])), t] for s, e, t in words]
    return iv, remap, loc, o

def clip(i, c):
    iv, words, loc, d = tramos(c)
    golpes = [loc(g - c["desde"]) for g in c.get("golpes", [])]
    off = cfg["desfase"][c["quien"]]
    n = len(iv)
    if c["fuente"] == "cel":
        zx, zy = c.get("zoom_a", [0.5, 0.5]); zf = 1.45 if "zoom_a" in c else 1.0
        cw, ch = round(2160 / zf / 2) * 2, round(3840 / zf / 2) * 2
        cx = min(max(zx * 2160 - cw / 2, 0), 2160 - cw); cy = min(max(zy * 3840 - ch / 2, 0), 3840 - ch)
        base = f"[0:v]crop={cw}:{ch}:{cx:.0f}:{cy:.0f},scale={W}:{H}:flags=lanczos,eq=contrast=1.08:saturation=1.18,setsar=1[b0];"
    else:
        x, y, w, h = c["recorte"]
        cwid = W - 40; chei = round(cwid * h / w / 2) * 2
        base = (f"[1:v]split[f1][f2];[f1]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2,eq=brightness=-0.3[fb];"
                f"[f2]crop={w}:{h}:{x}:{y},scale={cwid}:{chei}:flags=lanczos,unsharp=5:5:1.2,"
                f"pad={cwid+16}:{chei+16}:8:8:color=0xFFD23F[card];[fb][card]overlay=(W-w)/2:(H-h)/2+40,setsar=1[b0];")
    fc = base + f"[b0]split={n}" + "".join(f"[v{k}]" for k in range(n)) + f";[1:a]asplit={n}" + "".join(f"[a{k}]" for k in range(n)) + ";"
    for k, (a, b) in enumerate(iv):
        fc += (f"[v{k}]trim=start={a:.3f}:end={b:.3f},setpts=PTS-STARTPTS[tv{k}];"
               f"[a{k}]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.02,afade=t=out:st={b-a-0.03:.3f}:d=0.03[ta{k}];")
    fc += "".join(f"[tv{k}][ta{k}]" for k in range(n)) + f"concat=n={n}:v=1:a=1[cv][ca];"
    # zoom lento + golpe de zoom (decae) y temblor en cada "golpe"; salto de zoom en cada corte interno
    jumps = "+".join(f"between(it,{sum(b-a for a,b in iv[:k]):.3f},{sum(b-a for a,b in iv[:k+1]):.3f})" for k in range(1, n, 2)) or "0"
    pz = "+".join(f"if(gte(it,{g:.3f}),0.16*exp(-(it-{g:.3f})*5),0)" for g in golpes) or "0"
    sh = "+".join(f"between(it,{g:.3f},{g+0.35:.3f})*(1-(it-{g:.3f})/0.35)" for g in golpes) or "0"
    z = f"(1+0.05*it/{d:.3f})*(1+0.06*({jumps}))*(1+{pz})"
    xs = f"iw/2-iw/zoom/2+18*({sh})*sin(it*83)"; ys = f"ih/2-ih/zoom/2+18*({sh})*cos(it*71)"
    rgb = "+".join(f"between(t,{g:.3f},{g+0.14:.3f})" for g in golpes) or "0"
    fc += (f"[cv]scale={W*2}:{H*2},zoompan=z='{z}':x='max(0,min(iw-iw/zoom,{xs}))':y='max(0,min(ih-ih/zoom,{ys}))':d=1:s={W}x{H}:fps={FPS},"
           f"rgbashift=rh=-14:bh=14:enable='{rgb}',vignette=PI/5,format=yuv420p,setpts=N/{FPS}/TB,tpad=stop_mode=clone:stop_duration={T+0.1}[v];"
           f"[ca]loudnorm=I=-14:TP=-1.5,aresample={SR},asetpts=N/SR/TB,apad=pad_dur={T+0.1}[au]")
    key = hashlib.md5((fc + json.dumps(c, sort_keys=True)).encode()).hexdigest()[:10]
    p = os.path.join(tmp, f"{i:02d}_{key}.mp4")
    if os.environ.get("DEBUG"): open(os.path.join(tmp, f"fc_{i:02d}.txt"), "w").write(fc)
    if os.path.exists(p): return p, d + T + 0.1, words, golpes
    cel_ss = max(0, c["desde"] - off)
    run(["-ss", f"{cel_ss:.3f}", "-t", f"{c['hasta']-c['desde']+0.5:.3f}", "-i", CEL,
         "-ss", f"{c['desde']:.3f}", "-t", f"{c['hasta']-c['desde']+0.5:.3f}", "-i", FATHOM,
         "-filter_complex", fc, "-map", "[v]", "-map", "[au]", "-t", f"{d+T+0.1:.3f}", *VID, *AUD, p])
    return p, d + T + 0.1, words, golpes

def card(name, dur):
    p = os.path.join(tmp, name)
    run(["-f", "lavfi", "-i", f"gradients=s={W}x{H}:c0=0x0B0B0F:c1=0x3A0A0A:c2=0x0B0B0F:nb_colors=3:speed=0.03:d={dur}:r={FPS}",
         "-f", "lavfi", "-i", f"anullsrc=r={SR}:cl=stereo", "-t", str(dur), "-vf", "vignette=PI/4", *VID, *AUD, p])
    return p, dur

pieces = []
for i, c in enumerate(cfg["cortes"]):
    p, d, words, golpes = clip(i, c)
    print(f"  {c['id']}: {c['hasta']-c['desde']:.1f}s -> {d-T-0.1:.1f}s")
    pieces.append(dict(p=p, d=d, c=c, words=words, golpes=golpes))
pf, df = card("99_final.mp4", 4.2)
pieces.append(dict(p=pf, d=df, c=None))
starts, t = [], 0.0
for pc in pieces: starts.append(t); t += pc["d"] - T
TOTAL = starts[-1] + pieces[-1]["d"]

# ---------- textos y subtítulos ----------
def ts(x):
    x = max(0, x); return f"{int(x//3600)}:{int(x%3600//60):02d}:{x%60:05.2f}"
esc = lambda s: s.replace("{", "(").replace("}", ")")
from PIL import ImageFont
_f = ImageFont.truetype("C:/Windows/Fonts/ariblk.ttf", 84)
def ancho(ch):
    tx = [x[2].upper() for x in ch]; return _f.getlength(" ".join(tx)) + 0.12 * max(_f.getlength(t) for t in tx) + 16
SLAM = "\\fscx260\\fscy260\\alpha&HFF&\\t(0,120,\\fscx92\\fscy92\\alpha&H00&)\\t(120,220,\\fscx100\\fscy100)"
ev, sfx = [], [(0.0, "boom")]
for k, pc in enumerate(pieces):
    st, d, c = starts[k], pc["d"], pc["c"]
    if k: sfx.append((st - 0.02, "whoosh"))
    if c is None:                                     # tarjeta final
        y = 760
        for j, l in enumerate(cfg["final"]):
            a = st + 0.2 + j * 0.45; big = l.startswith("#"); tx = esc(l.lstrip("# "))
            if "GRATIS" in tx:
                ev.append(f"Dialogue: 4,{ts(a)},{ts(st+d)},Sello,,0,0,0,,{{\\pos(540,{y+40})\\frz-6{SLAM}\\t(500,800,\\fscx112\\fscy112)\\t(800,1100,\\fscx100\\fscy100)}}{tx}")
                sfx.append((a, "boom")); y += 200
            else:
                ev.append(f"Dialogue: 4,{ts(a)},{ts(st+d)},{'Big' if big else 'Small'},,0,0,0,,{{\\pos(540,{y}){SLAM if big else chr(92)+'fad(200,0)'}}}{tx}")
                sfx.append((a, "hit" if big else "pop")); y += 150 if big else 110
        continue
    words = pc["words"]
    # textos grandes
    yb = 380
    for j, (txt, est) in enumerate(c.get("texto", [])):
        a = st + 0.05 + j * 0.35
        style = {"grande": "Big", "sub": "Small", "rojo": "Rojo", "verde": "Verde", "dinero": "Dinero", "sello": "Sello"}[est]
        if est == "sello":
            g = st + (pc["golpes"][0] if pc["golpes"] else 0.3)
            ev.append(f"Dialogue: 4,{ts(g)},{ts(st+d-0.15)},Sello,,0,0,0,,{{\\pos(540,700)\\frz-12{SLAM}}}{esc(txt)}"); sfx.append((g, "stamp")); continue
        ev.append(f"Dialogue: 4,{ts(a)},{ts(st+d-0.15)},{style},,0,0,0,,{{\\pos(540,{yb}){SLAM}}}{esc(txt)}")
        sfx.append((a, "hit" if est != "sub" else "pop"))
        yb += 150 if est in ("grande", "dinero", "rojo", "verde") else 95
    for g in pc["golpes"]: sfx.append((st + g, "impact"))
    if c.get("riser"): sfx.append((st + pc["golpes"][0], "riser"))
    if c.get("cash"): sfx.append((st + pc["golpes"][0], "cash"))
    # subtítulos: bloques de una línea; palabra actual en amarillo, números en verde
    chunks, cur = [], []
    for w in words:
        if cur and ancho(cur + [w]) > 920: chunks.append(cur); cur = []
        cur.append(w)
        if len(cur) == 3 or w[2][-1:] in ".,?:!;": chunks.append(cur); cur = []
    if cur: chunks.append(cur)
    ycap = 1480
    for m, chn in enumerate(chunks):
        nxt = chunks[m+1][0][0] if m + 1 < len(chunks) else None
        for j, w in enumerate(chn):
            b = chn[j+1][0] if j + 1 < len(chn) else w[1] + 0.15
            if nxt is not None: b = min(b, nxt)
            b = min(b, d - T - 0.05)
            if b <= w[0]: continue
            parts = []
            for q, x in enumerate(chn):
                tx = esc(x[2].upper()); num = any(ch.isdigit() for ch in tx)
                if q == j: parts.append(f"{{\\c{GRN if num else YEL}\\fscx115\\fscy115}}{tx}{{\\r}}")
                elif num: parts.append(f"{{\\c{GRN}}}{tx}{{\\r}}")
                else: parts.append(tx)
            anim = "{\\fscx70\\fscy70\\t(0,80,\\fscx100\\fscy100)}" if j == 0 else ""
            ev.append(f"Dialogue: 2,{ts(st+w[0])},{ts(st+b)},Cap,,0,0,0,,{anim}{{\\q2\\pos(540,{ycap})}}" + " ".join(parts))
ass = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Arial Black,84,{WHI},{WHI},&H00000000&,&HA0000000&,1,0,0,0,100,100,0,0,1,8,4,5,40,40,0,1
Style: Big,Segoe UI Black,104,{YEL},{YEL},&H00000000&,&HA0000000&,1,0,0,0,100,100,0,0,1,9,5,5,30,30,0,1
Style: Small,Segoe UI Black,58,{WHI},{WHI},&H00000000&,&HA0000000&,1,0,0,0,100,100,1,0,1,5,3,5,30,30,0,1
Style: Dinero,Segoe UI Black,140,{GRN},{GRN},&H00000000&,&HA0000000&,1,0,0,0,100,100,0,0,1,10,6,5,30,30,0,1
Style: Rojo,Segoe UI Black,80,{WHI},{WHI},{RED},{RED},1,0,0,0,100,100,0,0,3,22,0,5,30,30,0,1
Style: Verde,Segoe UI Black,86,&H00101010&,&H00101010&,{GRN},{GRN},1,0,0,0,100,100,0,0,3,22,0,5,30,30,0,1
Style: Sello,Segoe UI Black,150,{RED},{RED},{WHI},&H00000000&,1,0,0,0,100,100,4,0,1,10,0,5,30,30,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(ev) + "\n"
open(os.path.join(tmp, "subs.ass"), "w", encoding="utf-8").write(ass)

# ---------- efectos de sonido sintetizados ----------
N = int((TOTAL + 2) * SR); fx = np.zeros(N, np.float32); rng = np.random.default_rng(5)
def add(t0, s, g=1.0):
    i = int(max(0, t0) * SR); j = min(N, i + len(s)); fx[i:j] += g * s[: j - i]
def tt(d): return np.arange(int(d * SR)) / SR
def lp(x, a):
    y = np.empty_like(x); acc = 0.0
    for k in range(len(x)): acc += a * (x[k] - acc); y[k] = acc
    return y
def boom():
    t = tt(1.6); f = 32 + 90 * np.exp(-t * 9)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 2.2)
    n = lp(rng.standard_normal(len(t)).astype(np.float32), 0.05) * np.exp(-t * 6) * 3
    return np.tanh(1.8 * (s + n)).astype(np.float32) * 0.8
def impact():
    t = tt(0.5); f = 55 + 140 * np.exp(-t * 25)
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 8)
    n = rng.standard_normal(len(t)) * np.exp(-t * 45) * 0.5
    return np.tanh(1.5 * (s + n)).astype(np.float32) * 0.6
def hit():
    t = tt(0.3); s = np.sin(2 * np.pi * (90 + 300 * np.exp(-t * 30)) * t) * np.exp(-t * 14)
    n = np.diff(rng.standard_normal(len(t)), prepend=0) * np.exp(-t * 60) * 0.3
    return (0.5 * (s + n)).astype(np.float32)
def whoosh(d=0.4):
    m = int(d * SR); x = rng.standard_normal(m).astype(np.float32); u = np.arange(m) / m
    cut = 0.03 + 0.35 * np.sin(np.pi * u) ** 2; y = np.zeros(m, np.float32); acc = 0.0
    for k in range(m): acc += cut[k] * (x[k] - acc); y[k] = acc
    return 0.6 * y * np.sin(np.pi * u) ** 1.5 / (np.abs(y).max() + 1e-9)
def riser(d=1.6):
    m = int(d * SR); x = rng.standard_normal(m).astype(np.float32); u = np.arange(m) / m
    cut = 0.01 + 0.5 * u ** 2; y = np.zeros(m, np.float32); acc = 0.0
    for k in range(m): acc += cut[k] * (x[k] - acc); y[k] = acc
    tone = np.sin(2 * np.pi * np.cumsum(200 + 900 * u ** 2) / SR) * 0.25
    return ((y / (np.abs(y).max() + 1e-9) + tone) * u ** 2 * 0.5).astype(np.float32)
def cash():
    t = tt(1.0)
    bell = sum(a * np.sin(2 * np.pi * f * t) for f, a in ((2093, 0.5), (2637, 0.35), (3136, 0.25))) * np.exp(-t * 4)
    clk = np.zeros(len(t)); k = int(0.0 * SR); clk[k:k + 900] = rng.standard_normal(900) * np.exp(-np.arange(900) / 120)
    return (0.3 * bell * (t > 0.06) + 0.5 * clk).astype(np.float32)
def pop():
    t = tt(0.1); return (0.35 * np.sin(2 * np.pi * np.cumsum(500 + 9000 * t) / SR) * np.exp(-t * 40)).astype(np.float32)
def stamp():
    a, b = impact() * 1.2, hit() * 0.6; a[:len(b)] += b; return a
S = dict(boom=boom(), impact=impact(), hit=hit(), whoosh=whoosh(), riser=riser(), cash=cash(), pop=pop(), stamp=stamp())
for t0, k in sfx:
    if k == "whoosh": add(t0 - 0.2, S[k])
    elif k == "riser": add(t0 - 1.6, S[k], 0.8)
    else: add(t0, S[k], {"impact": 0.8, "hit": 0.7}.get(k, 1.0))
fx = np.tanh(fx * 1.1) * 0.9
with wave.open(os.path.join(tmp, "sfx.wav"), "w") as f:
    f.setnchannels(1); f.setsampwidth(2); f.setframerate(SR); f.writeframes((fx * 32767).astype(np.int16).tobytes())
mus = os.path.join(tmp, "musica.wav")
subprocess.run([sys.executable, os.path.join(here, "musica_brutal.py"), f"{TOTAL+1:.2f}", mus, f"{starts[1]:.3f}"], check=True)

# ---------- unión final ----------
args, fc = [], ""
for pc in pieces: args += ["-i", pc["p"]]
K = len(pieces)
args += ["-i", "sfx.wav", "-i", "musica.wav", "-f", "lavfi", "-i", f"color=c=0xFFD23F:s={W}x14:r={FPS}:d={TOTAL:.3f}"]
pv = "[0:v]"
for k in range(1, K):
    fc += f"{pv}[{k}:v]xfade=transition={TRANS[(k-1) % len(TRANS)]}:duration={T}:offset={starts[k]:.3f}[x{k}];"; pv = f"[x{k}]"
for k in range(K): fc += f"[{k}:a]adelay=delays={int(starts[k]*1000)}:all=1[d{k}];"
fc += "".join(f"[d{k}]" for k in range(K)) + f"amix=inputs={K}:duration=longest:normalize=0,aformat=channel_layouts=stereo,asplit[voz][vsc];"
fc += (f"{pv}eq=brightness=0.6:enable='between(t,0,0.07)',drawbox=x=0:y={H-14}:w={W}:h=14:color=black@0.5:t=fill[pb];"
       f"[pb][{K+2}:v]overlay=x='-w+w*t/{TOTAL:.3f}':y={H-14}:eval=frame:shortest=1,ass=subs.ass:fontsdir='{FONTS}',format=yuv420p[v];"
       f"[{K}:a]aformat=channel_layouts=stereo,volume=0.95[fx];"
       f"[{K+1}:a]aformat=sample_rates={SR}:channel_layouts=stereo,atrim=0:{TOTAL:.3f},volume=0.33[m0];"
       f"[m0][vsc]sidechaincompress=threshold=0.02:ratio=5:attack=20:release=350[mus];"
       f"[voz][fx][mus]amix=inputs=3:duration=first:normalize=0,alimiter=limit=0.95[a]")
run([*args, "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-t", f"{TOTAL:.3f}", *VID, *AUD, "-movflags", "+faststart", out], cwd=tmp)
print(f"Listo: {out} ({TOTAL:.1f} s, {os.path.getsize(out)/1e6:.1f} MB)")
