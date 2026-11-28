#!/usr/bin/env python3
"""Genera vista_previa/editor.html: la edición vista como un editor de video
(visor, línea de tiempo con pistas de video/texto/efectos/audio, propiedades del clip).
Uso: python editor.py   (después de editar.py)"""
import json, os, subprocess, time, hashlib

here = os.path.dirname(os.path.abspath(__file__))
cfg = json.load(open(os.path.join(here, "cortes.json"), encoding="utf-8"))
vp = os.path.join(here, "vista_previa"); clips = os.path.join(vp, "clips"); img = os.path.join(vp, "img")
os.makedirs(img, exist_ok=True)
cache_p = os.path.join(vp, "transcripciones.json")
cache = json.load(open(cache_p, encoding="utf-8")) if os.path.exists(cache_p) else {}
PPS_IMG = 40  # px por segundo con los que se dibujan miniaturas y onda

def ff(*a): subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *a], check=True)
def dur(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p], capture_output=True, text=True)
    return float(r.stdout.strip() or 0)

def transcribir(clip, key):
    if key in cache: return cache[key]
    try:
        import wave, numpy as np, tempfile
        from faster_whisper import WhisperModel
        wav = os.path.join(tempfile.mkdtemp(), "a.wav")
        ff("-i", clip, "-ac", "1", "-ar", "16000", wav)
        with wave.open(wav) as f:
            a = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32768
        global _m
        if "_m" not in globals(): _m = WhisperModel("small", device="cpu", compute_type="int8")
        t = " ".join(s.text.strip() for s in _m.transcribe(a, language="es")[0])
    except Exception as e:
        t = f"(sin transcripción: {e})"
    cache[key] = t
    return t

def tira(p, n, d):
    """Miniaturas en fila (una cada ~1.4 s) y forma de onda del clip."""
    k = max(1, round(d / 1.4))
    t_out = os.path.join(img, f"tira_{n:02d}.jpg"); w_out = os.path.join(img, f"onda_{n:02d}.png")
    ff("-i", p, "-vf", f"fps={k / d:.4f},scale=-2:100,tile={k}x1", "-frames:v", "1", "-q:v", "4", t_out)
    ff("-i", p, "-filter_complex", f"aformat=channel_layouts=mono,showwavespic=s={max(40, int(d * PPS_IMG))}x56:colors=0x46d1b8:scale=sqrt",
       "-frames:v", "1", w_out)
    return "img/" + os.path.basename(t_out), "img/" + os.path.basename(w_out)

def zona(c, n):
    out = os.path.join(img, f"zona_{n:02d}.jpg"); t = (c["desde"] + c["hasta"]) / 2
    chain, s = "", "[0:v]"
    for j, (x, y, w, h) in enumerate(c.get("difuminar", [])):
        r = max(2, min(40, min(w, h) // 4 - 1))
        chain += f"{s}split[m{j}][c{j}];[c{j}]crop={w}:{h}:{x}:{y},boxblur={r}:6[k{j}];[m{j}][k{j}]overlay={x}:{y}[d{j}];"
        s = f"[d{j}]"
    boxes = ",".join(f"drawbox={x}:{y}:{w}:{h}:color=red@0.9:t=4" for x, y, w, h in c.get("difuminar", [])) or "null"
    ff("-ss", str(t), "-i", os.path.join(here, c["archivo"]), "-frames:v", "1",
       "-filter_complex", f"{chain}{s}{boxes},scale=640:-2[o]", "-map", "[o]", out)
    return "img/" + os.path.basename(out)

final = os.path.join(here, "video_diagnostico.mp4")
ver = str(int(os.path.getmtime(final)))
piezas, t0 = [], 0.0
linea = json.load(open(os.path.join(vp, "linea.json"), encoding="utf-8"))
orden = [("intro", None, "00_intro.mp4")] + [("corte", c, f"{i:02d}.mp4") for i, c in enumerate(cfg["cortes"], 1)] + [("outro", None, "99_outro.mp4")]
for n, (tipo, c, f) in enumerate(orden):
    p = os.path.join(clips, f); d = dur(p); L = linea["piezas"][n]; t0 = L["inicio"]
    th, wv = tira(p, n, d)
    item = {"n": n, "tipo": tipo, "t0": round(t0, 3), "d": round(d, 3), "tira": th, "onda": wv,
            "trans": linea["transiciones"][(n - 1) % len(linea["transiciones"])] if n else None}
    if tipo == "corte":
        pal = L["palabras"]
        item.update(nombre=c["archivo"], titulo=c["titulo"], resumen=c["resumen"], desde=c["desde"], hasta=c["hasta"],
                    fathom=c["fathom"], zonas=len(c.get("difuminar", [])), zona=zona(c, n), texto=" ".join(w[2] for w in pal),
                    palabras=pal, saltos=len(L["tramos"]) - 1, original=round(c["hasta"] - c["desde"], 1))
    else:
        lines = cfg["intro" if tipo == "intro" else "outro"]
        item.update(nombre="Portada" if tipo == "intro" else "Cierre", lineas=[l.lstrip("# ") for l in lines],
                    grandes=[l.startswith("#") for l in lines])
    piezas.append(item)
t0 = linea["total"]
medios = []
for f in sorted({c["archivo"] for c in cfg["cortes"]}):
    medios.append({"nombre": f, "dur": round(dur(os.path.join(here, f)), 1), "usos": sum(c["archivo"] == f for c in cfg["cortes"])})
data = {"piezas": piezas, "total": round(t0, 3), "ver": ver, "medios": medios, "hora": time.strftime("%H:%M:%S"),
        "sfx": linea["sfx"], "T": linea["transicion"]}
json.dump(cache, open(cache_p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

HTML = r'''<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Editor · Video diagnóstico</title>
<style>
:root{--bg:#0b0d10;--p1:#14171c;--p2:#1b1f26;--p3:#232833;--ln:#2b313c;--tx:#e8ecf1;--mu:#8a93a2;--ac:#2dd4bf;--y:#ffd23f;--red:#ff4d5e;--pps:40px}
*{box-sizing:border-box}html,body{margin:0;height:100%;background:var(--bg);color:var(--tx);font:13px/1.45 system-ui,Segoe UI,sans-serif;overflow:hidden}
.app{display:grid;grid-template-rows:44px 1fr 428px;height:100vh}
.top{display:flex;align-items:center;gap:14px;padding:0 16px;background:var(--p1);border-bottom:1px solid var(--ln)}
.top b{font-size:14px}.top .dot{width:10px;height:10px;border-radius:3px;background:var(--ac)}
.top .r{margin-left:auto;color:var(--mu);font-size:12px}.top .r i{color:#3fb950;font-style:normal}
.btn{background:var(--ac);color:#06201c;border:0;border-radius:6px;padding:6px 12px;font-weight:700;cursor:pointer;text-decoration:none}
.mid{display:grid;grid-template-columns:250px 1fr 330px;min-height:0}
.panel{background:var(--p1);border-right:1px solid var(--ln);overflow:auto;padding:12px}
.panel h3{margin:4px 0 10px;font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--mu)}
.media{display:flex;gap:10px;align-items:center;padding:8px;border-radius:8px;background:var(--p2);margin-bottom:8px;border:1px solid var(--ln)}
.media .ic{width:44px;height:30px;border-radius:4px;background:linear-gradient(135deg,#2b3442,#1a2029);display:grid;place-items:center;color:var(--ac);font-size:16px}
.media small{color:var(--mu);display:block}
.viewer{display:flex;flex-direction:column;align-items:center;justify-content:center;background:#07080a;min-height:0;padding:12px}
.viewer video{height:calc(100% - 46px);max-width:100%;aspect-ratio:9/16;background:#000;border-radius:6px;box-shadow:0 0 0 1px var(--ln)}
.ctrl{display:flex;align-items:center;gap:14px;height:40px;margin-top:6px}
.ctrl button{background:var(--p3);border:1px solid var(--ln);color:var(--tx);width:34px;height:30px;border-radius:6px;cursor:pointer;font-size:14px}
.tc{font-variant-numeric:tabular-nums;color:var(--mu)}.tc b{color:var(--tx)}
.props{background:var(--p1);border-left:1px solid var(--ln);overflow:auto;padding:14px}
.props h2{margin:0 0 2px;font-size:15px}.props .sub{color:var(--mu);margin-bottom:12px}
.row{display:flex;justify-content:space-between;gap:10px;padding:6px 0;border-bottom:1px solid var(--ln)}.row span:first-child{color:var(--mu)}
.tag{display:inline-block;padding:2px 8px;border-radius:99px;background:var(--p3);border:1px solid var(--ln);margin:2px 4px 2px 0;font-size:12px}
.quote{margin:12px 0;padding:10px;border-left:3px solid var(--ac);background:var(--p2);border-radius:0 6px 6px 0;font-style:italic}
.props img{width:100%;border-radius:6px;border:1px solid var(--ln);margin-top:6px}
.cap{font-size:11px;color:var(--mu)}
.tl{background:var(--p1);border-top:1px solid var(--ln);display:grid;grid-template-columns:92px 1fr;min-height:0}
.heads{border-right:1px solid var(--ln);padding-top:28px}
.head{height:var(--h);display:flex;align-items:center;gap:6px;padding:0 10px;color:var(--mu);font-size:12px;border-bottom:1px solid var(--ln)}
.scroll{overflow-x:auto;overflow-y:hidden;position:relative}
.inner{position:relative;width:calc(var(--total) * var(--pps) + 200px)}
.ruler{height:28px;position:relative;border-bottom:1px solid var(--ln);cursor:pointer;background:var(--p2)}
.tick{position:absolute;top:0;height:100%;border-left:1px solid #39414d;font-size:10px;color:var(--mu);padding-left:3px}
.tick.s{height:30%;top:70%}
.clip.mus{background:linear-gradient(90deg,#3b2a6b,#5a3d9e);color:#e9ddff;top:4px;bottom:4px}
.track{position:relative;height:var(--h);border-bottom:1px solid var(--ln)}
.clip{position:absolute;top:4px;bottom:4px;border-radius:6px;overflow:hidden;cursor:pointer;border:2px solid transparent;transition:filter .1s}
.clip:hover{filter:brightness(1.15)}.clip.sel{border-color:#fff;box-shadow:0 0 0 2px var(--ac)}
.v .clip{background-color:#1d3a37;background-repeat:no-repeat;background-size:100% 100%}
.v .clip .lb{position:absolute;left:4px;top:3px;background:rgba(0,0,0,.65);padding:1px 6px;border-radius:4px;font-size:11px;font-weight:600;white-space:nowrap}
.v .clip .du{position:absolute;right:4px;bottom:3px;background:rgba(0,0,0,.65);padding:0 5px;border-radius:4px;font-size:10px}
.t .clip{background:#6b4fd8;padding:3px 7px;font-size:11px;white-space:nowrap;text-overflow:ellipsis}.t .clip.y{background:#a8841c}
.fx .clip{font-size:11px;padding:3px 7px;white-space:nowrap}.fx .blur{background:#b23a48}.fx .bg{background:#2f5d8a}.fx .fade{background:#566070;top:8px;bottom:8px}
.s .clip{background:#e8ecf1;color:#0b0d10;font-weight:800;font-size:10px;padding:3px 5px;white-space:nowrap;text-transform:uppercase}
.fx .zm{background:#7c5cff}.fx .tr{background:#fff;color:#000;font-weight:700;z-index:2;top:2px;bottom:2px;font-size:10px;padding:2px 3px}
.x .clip{top:6px;bottom:6px;background:#f59e0b;color:#000;font-size:10px;font-weight:700;padding:2px 4px;border-radius:10px;white-space:nowrap}.x .clip.wh{background:#38bdf8}
.a .clip{background:#123632 no-repeat center/100% 100%;border-color:#1f5c55}
.ph{position:absolute;top:0;bottom:0;width:2px;background:var(--red);pointer-events:none;z-index:5}
.ph:before{content:"";position:absolute;top:0;left:-6px;border:7px solid transparent;border-top:9px solid var(--red)}
.zoom{display:flex;align-items:center;gap:8px;color:var(--mu);font-size:12px}
</style></head><body><div class="app">
<div class="top"><div class="dot"></div><b>Video diagnóstico</b><span class="tc">1080×1920 · 30 fps</span>
 <div class="zoom">Zoom <input type="range" id="zoom" min="15" max="120" value="40"></div>
 <div class="r">Actualizado <span id="hora"></span> · <i>●</i> en vivo</div><a class="btn" href="../video_diagnostico.mp4" download>Exportado ✓</a></div>
<div class="mid">
 <div class="panel"><h3>Medios</h3><div id="medios"></div><h3 style="margin-top:18px">Atajos</h3>
  <div class="cap">Espacio: reproducir/pausar<br>← →: moverse 1 s<br>Clic en la regla: saltar a ese punto<br>Clic en un clip: ver sus propiedades</div></div>
 <div class="viewer"><video id="vid" preload="auto" playsinline></video>
  <div class="ctrl"><button id="prev" title="Clip anterior">⏮</button><button id="play" title="Reproducir">▶</button><button id="next" title="Clip siguiente">⏭</button>
  <span class="tc"><b id="cur">00:00.0</b> / <span id="tot"></span></span></div></div>
 <div class="props" id="props"></div>
</div>
<div class="tl" style="--h:52px"><div class="heads"><div class="head">T Texto</div><div class="head">≡ Subtítulos</div><div class="head">✦ Efectos</div><div class="head" style="height:76px">▣ Video</div><div class="head">♪ Audio</div><div class="head" style="height:40px">♫ Sonidos</div><div class="head" style="height:36px">♬ Música</div></div>
 <div class="scroll" id="scroll"><div class="inner" id="inner"><div class="ruler" id="ruler"></div>
  <div class="track t" id="trT"></div><div class="track s" id="trS"></div><div class="track fx" id="trF"></div><div class="track v" id="trV" style="height:76px"></div><div class="track a" id="trA"></div><div class="track x" id="trX" style="height:40px"></div><div class="track x" id="trM" style="height:36px"></div>
  <div class="ph" id="ph"></div></div></div></div>
</div>
<script>
const D=__DATA__;
const $=id=>document.getElementById(id), vid=$("vid"), root=document.documentElement;
vid.src="../video_diagnostico.mp4?v="+D.ver; vid.addEventListener("loadedmetadata",()=>{if(vid.currentTime===0)vid.currentTime=1.2},{once:true});
$("hora").textContent=D.hora; $("tot").textContent=fmt(D.total);
root.style.setProperty("--total",D.total);
function fmt(s){const m=Math.floor(s/60);return String(m).padStart(2,"0")+":"+(s%60).toFixed(1).padStart(4,"0")}
function mmss(s){return Math.floor(s/60)+":"+(s%60).toFixed(1).padStart(4,"0")}
function pps(){return +$("zoom").value}
function esc(s){return String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]))}
$("medios").innerHTML=D.medios.map(m=>`<div class="media"><div class="ic">▶</div><div><b>${esc(m.nombre)}</b><small>${mmss(m.dur)} min · usado en ${m.usos} corte${m.usos>1?"s":""}</small></div></div>`).join("")+
 `<div class="media"><div class="ic">T</div><div><b>Arial Black · Segoe UI Black</b><small>subtítulos blancos (palabra actual en amarillo) · títulos amarillo #FFD23F</small></div></div>`;
function clip(tr,t0,d,cls,html,n,style=""){const e=document.createElement("div");e.className="clip "+cls;e.dataset.n=n;e.dataset.t0=t0;e.dataset.d=d;e.style.cssText=style;e.innerHTML=html;e.title=e.textContent;$(tr).appendChild(e);return e}
function build(){
 ["trT","trS","trF","trV","trA","trX","trM","ruler"].forEach(i=>$(i).innerHTML="");
 const P=pps(); root.style.setProperty("--pps",P+"px");
 for(let s=0;s<=D.total+3;s+=1){const k=document.createElement("div");k.className="tick"+(s%5?" s":"");k.style.left=s*P+"px";if(s%5===0)k.textContent=fmt(s).slice(0,5);$("ruler").appendChild(k)}
 D.piezas.forEach(p=>{
  const L=p.t0*P, W=p.d*P, pos=`left:${L}px;width:${W}px;`;
  const nm=p.tipo==="corte"?p.titulo.replace("DIAGNÓSTICO · ",""):p.nombre;
  clip("trV",p.t0,p.d,"",`<span class="lb">${esc(p.tipo==="corte"?p.nombre+" · "+nm:nm)}</span><span class="du">${p.d.toFixed(1)}s</span>`,p.n,pos+`background-image:url(${p.tira}?v=${D.ver})`);
  clip("trA",p.t0,p.d,"","",p.n,pos+`background-image:url(${p.onda}?v=${D.ver})`);
  if(p.tipo==="corte"){
   clip("trT",p.t0,p.d*0.5,"y",esc(p.titulo),p.n,`left:${L}px;width:${W*0.5-2}px`);
   clip("trT",p.t0+p.d*0.5,p.d*0.5,"",esc(p.resumen),p.n,`left:${L+W*0.5}px;width:${W*0.5}px`);
   clip("trF",p.t0,p.d,"blur",`Difuminado ×${p.zonas} · fondo desenfocado`,p.n,`left:${L}px;width:${W*0.55-2}px`);
   clip("trF",p.t0,p.d,"zm",p.saltos?`Zoom en ${p.saltos} salto${p.saltos==1?"":"s"} + zoom lento`:"Zoom lento",p.n,`left:${L+W*0.55}px;width:${W*0.45}px`);
   let ch=[],cu=[];p.palabras.forEach(w=>{cu.push(w);if(cu.length==3||/[.,?:!;]$/.test(w[2])){ch.push(cu);cu=[]}});if(cu.length)ch.push(cu);
   ch.forEach(c=>{const a=p.t0+c[0][0],b=p.t0+c[c.length-1][1];clip("trS",a,b-a,"",esc(c.map(w=>w[2]).join(" ")),p.n,`left:${a*P}px;width:${Math.max(6,(b-a)*P-2)}px`)});
  }else{
   clip("trT",p.t0,p.d,"y",esc(p.lineas.join(" / ")),p.n,pos);
   clip("trF",p.t0,p.d,"fade","Fondo animado · textos con rebote",p.n,pos);
  }
  if(p.trans)clip("trF",p.t0,D.T,"tr","⇄ "+p.trans,p.n,`left:${L}px;width:${Math.max(18,D.T*P)}px`);
 });
 const nm={whoosh:"whoosh",pop:"pop",pop2:"pop",ding:"ding"};
 D.sfx.forEach(([t,k])=>{clip("trX",t,0.3,k==="whoosh"?"wh":"",nm[k],pieceAt(t),`left:${t*P}px`)});
 clip("trM",0,D.total,"mus","♬ Música de fondo · base lo-fi 96 BPM (Am–F–C–G) · baja sola cuando hablan · se desvanece al final",0,`left:0;width:${D.total*P}px`);
 document.querySelectorAll(".clip").forEach(e=>e.onclick=ev=>{ev.stopPropagation();vid.currentTime=+e.dataset.t0+0.05;select(+e.dataset.n)});
 select(cur, true);
}
let cur=0;
function select(n,force){if(n===cur&&!force&&document.querySelector(".clip.sel"))return;cur=n;
 document.querySelectorAll(".clip").forEach(e=>e.classList.toggle("sel",+e.dataset.n===n));
 const p=D.piezas[n];let h;
 if(p.tipo==="corte"){h=`<h2>${esc(p.titulo)}</h2><div class="sub">${esc(p.resumen)}</div>
  <div class="row"><span>Fuente</span><span>${esc(p.nombre)} · <a href="${esc(p.fathom)}?timestamp=${Math.floor(p.desde)}" target="_blank" style="color:var(--ac)">Fathom ↗</a></span></div>
  <div class="row"><span>Minuto original</span><span>${mmss(p.desde)} → ${mmss(p.hasta)}</span></div>
  <div class="row"><span>En el video final</span><span>${mmss(p.t0)} → ${mmss(p.t0+p.d)}</span></div>
  <div class="row"><span>Duración</span><span>${p.d.toFixed(1)} s</span></div>
  <div style="margin-top:10px"><span class="tag">Difuminado ×${p.zonas}</span><span class="tag">Silencios y muletillas cortados: ${p.original}s → ${(p.d-D.T-0.1).toFixed(1)}s</span><span class="tag">Zoom en ${p.saltos} salto(s)</span><span class="tag">Subtítulos palabra por palabra</span><span class="tag">Título con deslizamiento</span><span class="tag">Transición: ${p.trans}</span><span class="tag">Sonidos: whoosh + pop</span><span class="tag">Música de fondo con ducking</span><span class="tag">Volumen −15 LUFS</span></div>
  <div class="quote">“${esc(p.texto)}”</div>
  <div class="cap">Cuadro original · en rojo, las zonas difuminadas</div><img src="${p.zona}?v=${D.ver}">`}
 else{h=`<h2>${esc(p.nombre)}</h2><div class="sub">Tarjeta de texto</div>
  <div class="row"><span>En el video final</span><span>${mmss(p.t0)} → ${mmss(p.t0+p.d)}</span></div>
  <div class="row"><span>Duración</span><span>${p.d.toFixed(1)} s</span></div>
  <div class="row"><span>Fondo</span><span>#0E1116</span></div>
  <div style="margin-top:10px">${p.lineas.map((l,i)=>`<div class="row"><span>${p.grandes[i]?"Título":"Texto"}</span><span style="color:${p.grandes[i]?"var(--y)":"var(--tx)"}">${esc(l)}</span></div>`).join("")}</div>
  <div style="margin-top:10px"><span class="tag">Fundido entrada/salida</span></div>`}
 $("props").innerHTML=h;}
function pieceAt(t){let n=0;D.piezas.forEach(p=>{if(t>=p.t0)n=p.n});return n}
function loop(){const t=vid.currentTime||0,P=pps();$("ph").style.left=(t*P)+"px";$("cur").textContent=fmt(t);
 const n=pieceAt(t);if(n!==cur)select(n);
 if(!vid.paused){const sc=$("scroll"),x=t*P;if(x>sc.scrollLeft+sc.clientWidth-80||x<sc.scrollLeft)sc.scrollLeft=x-120}
 requestAnimationFrame(loop)}
function seekEv(ev){const r=$("inner").getBoundingClientRect();vid.currentTime=Math.max(0,Math.min(D.total,(ev.clientX-r.left)/pps()))}
$("ruler").onclick=seekEv; $("inner").addEventListener("click",ev=>{if(!ev.target.closest(".clip"))seekEv(ev)});
$("play").onclick=()=>vid.paused?vid.play():vid.pause();
vid.onplay=()=>$("play").textContent="❚❚"; vid.onpause=()=>$("play").textContent="▶";
$("prev").onclick=()=>{vid.currentTime=D.piezas[Math.max(0,cur-(vid.currentTime-D.piezas[cur].t0<0.5?1:0))].t0};
$("next").onclick=()=>{vid.currentTime=D.piezas[Math.min(D.piezas.length-1,cur+1)].t0+0.01};
$("zoom").oninput=build;
document.addEventListener("keydown",e=>{if(e.code==="Space"){e.preventDefault();$("play").click()}
 if(e.code==="ArrowRight")vid.currentTime+=1; if(e.code==="ArrowLeft")vid.currentTime-=1});
build(); loop();
// se recarga sola cuando vuelvo a generar la edición (si está en pausa)
setInterval(()=>{const s=document.createElement("script");s.src="estado.js?"+Date.now();
 s.onload=()=>{s.remove();if(window.EDV&&window.EDV!==D.ver&&vid.paused)location.reload()};s.onerror=()=>s.remove();document.body.appendChild(s)},4000);
</script></body></html>'''
open(os.path.join(vp, "editor.html"), "w", encoding="utf-8").write(HTML.replace("__DATA__", json.dumps(data, ensure_ascii=False)))
open(os.path.join(vp, "estado.js"), "w", encoding="utf-8").write(f'window.EDV="{ver}";')
print("Editor:", os.path.join(vp, "editor.html"))
