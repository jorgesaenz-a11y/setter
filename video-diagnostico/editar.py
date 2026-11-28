#!/usr/bin/env python3
"""Arma el video vertical (1080x1920) para WhatsApp a partir de cortes.json.
Uso: python3 editar.py <carpeta_con_mp4s> <salida.mp4>"""
import json, subprocess, sys, os, tempfile
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
W, H, FPS = 1080, 1920, 30
here = os.path.dirname(os.path.abspath(__file__))
cfg = json.load(open(os.path.join(here, "cortes.json")))
src, out = sys.argv[1], sys.argv[2]
tmp = tempfile.mkdtemp()

def esc(t): return t.replace("\\", "\\\\").replace(":", "\\:").replace("'", "’").replace(",", "\\,")
def txt(t, y, size, color="white", box=0):
    size = min(size, int(960 / (0.64 * max(len(t), 1))))  # que quepa en 1080 px con margen
    b = f":box=1:boxcolor=black@0.55:boxborderw=24" if box else ""
    return f"drawtext=fontfile={FONT}:text='{esc(t)}':fontsize={size}:fontcolor={color}:x=(w-text_w)/2:y={y}{b}"
def run(args): subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], check=True)
AUD = ["-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2"]
VID = ["-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p", "-r", str(FPS)]

def card(lines, dur, name, accent="#FFD23F"):
    # líneas que empiezan con "#" van grandes y en color; el resto, en blanco
    f, y = [], 780
    for l in lines:
        big = l.startswith("#"); l = l.lstrip("# ")
        f.append(txt(l, y, 84 if big else 46, accent if big else "white")); y += 104 if big else 70
    f = ",".join(f)
    p = os.path.join(tmp, name)
    run(["-f", "lavfi", "-i", f"color=c=0x0E1116:s={W}x{H}:d={dur}:r={FPS}", "-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo",
         "-t", str(dur), "-vf", f"{f},fade=in:0:10,fade=out:st={dur-0.3}:d=0.3", *VID, *AUD, p])
    return p

parts = [card(cfg["intro"], 3, "00_intro.mp4")]
for i, c in enumerate(cfg["cortes"], 1):
    d = c["hasta"] - c["desde"]
    fc = (f"[0:v]split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2,eq=brightness=-0.15[bg];"
          f"[b]scale={W}:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,"
          f"{txt(c['titulo'], 260, 62, '#FFD23F', 1)},{txt(c['resumen'], 1560, 44, 'white', 1)},"
          f"fade=in:0:6,fade=out:st={d-0.25}:d=0.25[v];"
          f"[0:a]loudnorm=I=-16:TP=-1.5,afade=t=in:d=0.2,aresample=48000,afade=t=out:st={d-0.3}:d=0.3[au]")
    p = os.path.join(tmp, f"{i:02d}.mp4")
    run(["-ss", str(c["desde"]), "-t", str(d), "-i", os.path.join(src, c["archivo"]), "-filter_complex", fc,
         "-map", "[v]", "-map", "[au]", *VID, *AUD, p])
    parts.append(p)
parts.append(card(cfg["outro"], 6, "99_outro.mp4"))
lst = os.path.join(tmp, "lista.txt")
open(lst, "w").write("".join(f"file '{p}'\n" for p in parts))
run(["-f", "concat", "-safe", "0", "-i", lst, "-c:v", "libx264", "-crf", "23", "-preset", "medium", "-pix_fmt", "yuv420p",
     *AUD, "-movflags", "+faststart", out])
dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out], capture_output=True, text=True).stdout.strip()
print(f"Listo: {out} ({float(dur):.1f} s, {os.path.getsize(out)/1e6:.1f} MB)")
