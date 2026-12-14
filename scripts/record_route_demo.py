#!/usr/bin/env python3
"""Grava a demo de ROTA: Curitiba -> Florianópolis (BR-376 + BR-101), 9:16 e 16:9.

Diferença para `record_demo.py`: aqui o roteiro usa o modo rota (chip
"rota CWB→FLN"), que ordena as câmeras por km a partir de Curitiba, e percorre
quatro pontos do corredor: saída de Curitiba (YouTube), Joinville e as duas
câmeras da BR-101 em Itajaí e Itapema (HLS direto da Conexão DCTV).

Legendas são queimadas no vídeo bruto com drawtext usando os tempos REAIS de
cada passo (marcados enquanto a gravação roda), então não dessincronizam.

Uso: python3 scripts/record_route_demo.py [--keep]
"""
from __future__ import annotations

import argparse
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from record_demo import CDP, OUT, ROOT, W, H, launch, write_frames  # noqa: E402
from websockets.sync.client import connect  # noqa: E402

FONT = "/usr/share/fonts/liberation/LiberationSans-Bold.ttf"

# ids conferidos no data/cameras.json do build de 14/12/2026
STOPS = [
    ("yt:UClRZWniZ39tsF-LHcevWY1Q", "km 13 - saindo de Curitiba - Aeroporto Afonso Pena"),
    ("dctv:joinville_indaia", "km 123 - Joinville, centro"),
    ("dctv:itajai_br101_sul", "km 194 - BR-101 sentido Sul, Itajai (Salseiros)"),
    ("dctv:itapema_br101_sul", "km 216 - Itapema, BR-101 sentido Sul"),
]


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def esc(t: str) -> str:
    """Escapa texto para o filtro drawtext do ffmpeg."""
    return (t.replace("\\", "\\\\").replace(":", "\\:").replace(",", "\\,")
             .replace("'", "").replace("%", "\\%"))


def encodar_com_legendas(listfile: Path, marks: list[tuple[float, str]], raw: Path,
                         legendas: bool = True):
    # legendas: cada marca vale ate a proxima; a ultima fica ate o fim.
    # primeiro passo: sem legenda, so para medir a duracao real
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", str(listfile), "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,fps=30,format=yuv420p",
                    "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
                    str(OUT / "demo-rota-silent.mp4")], check=True)
    dur_total = float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(OUT / "demo-rota-silent.mp4")],
        capture_output=True, text=True).stdout.strip())

    partes = []
    for i, (t0, texto) in enumerate(marks):
        t1 = marks[i + 1][0] if i + 1 < len(marks) else dur_total
        if t1 - t0 < 0.4:
            continue
        partes.append(
            f"drawtext=fontfile={FONT}:text='{esc(texto)}':fontcolor=white:fontsize=30:"
            f"box=1:boxcolor=0x0e1116@0.85:boxborderw=14:x=(w-text_w)/2:y=h-120:"
            f"enable='between(t,{t0:.2f},{t1:.2f})'")

    if legendas:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(OUT / "demo-rota-silent.mp4"),
                        "-vf", ",".join(partes), "-c:v", "libx264", "-crf", "20",
                        "-preset", "veryfast", str(raw)], check=True)
    else:
        # base limpa: sem legenda queimada, para receber narração + legendas via ASS
        raw = OUT / "demo-rota-silent.mp4"
        print("  base limpa (sem legendas queimadas)")

    base = "demo-rota" if legendas else "demo-rota-limpo"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw),
                    "-vf", "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=0x0e1116",
                    "-c:v", "libx264", "-crf", "21", "-preset", "veryfast",
                    "-movflags", "+faststart", str(OUT / f"{base}-16x9.mp4")], check=True)

    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw),
                    "-filter_complex",
                    "[0:v]split[a][b];"
                    "[b]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,gblur=sigma=28,eq=brightness=-0.12[bg];"
                    "[a]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,format=yuv420p",
                    "-c:v", "libx264", "-crf", "21", "-preset", "veryfast",
                    "-movflags", "+faststart", str(OUT / f"{base}-9x16.mp4")], check=True)

    for f in (f"{base}-16x9.mp4", f"{base}-9x16.mp4"):
        print(f"  {f}: {(OUT / f).stat().st_size / 1024:.0f} KB")
    print("duracao:", round(dur_total, 1), "s")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--limpo", action="store_true",
                    help="sem legendas queimadas: gera a base para a versão com narração")
    ap.add_argument("--splash", type=float, default=0.0,
                    help="segundos parado na tela de entrada antes de clicar (0 = abre direto no mapa)")
    ap.add_argument("--inicio", type=float, default=2.2, help="segundos no mapa antes de ligar a rota")
    ap.add_argument("--rota", type=float, default=3.4, help="segundos com a rota ligada antes da 1a parada")
    ap.add_argument("--parada", type=float, default=5.8, help="segundos em cada parada com o player aberto")
    ap.add_argument("--fim", type=float, default=3.0, help="segundos no modal (i) no fim")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)

    port = free_port()
    url = f"http://127.0.0.1:{port}/" + ("" if args.splash > 0 else "#mapa")
    server = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                              cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.0)

    proc, ws_url, udir = launch()
    marks: list[tuple[float, str]] = []
    w_first = None
    try:
        with connect(ws_url, max_size=None) as ws:
            c = CDP(ws)
            c.call("Page.enable")
            c.call("Runtime.enable")
            c.call("Emulation.setDeviceMetricsOverride", width=W, height=H,
                   deviceScaleFactor=1, mobile=False)
            c.call("Page.startScreencast", format="jpeg", quality=82,
                   maxWidth=W, maxHeight=H, everyNthFrame=1)
            c.drain(0.4)
            c.call("Page.navigate", url=url)
            ok = c.wait_js("typeof DATA!=='undefined' && DATA.length>0 && CONDS.length>0", timeout=45)
            w_first = time.time() - 0.6   # primeira navegacao ja gerou frames
            print("dados carregados:", ok, "| cams:", c.js("DATA.length"))

            def mark(txt):
                marks.append((time.time() - w_first, txt))

            if args.splash > 0:
                mark("cams-br - camaras publicas com prova de vida")
                c.drain(args.splash)
                c.js("(()=>{document.getElementById('splash').click(); return 'entrou'})()")
                c.drain(0.5)

            n_ok = c.js("DATA.filter(x=>stateOf(x)==='ok').length")
            n_all = c.js("DATA.length")
            mark(f"{n_all} camaras publicas - {n_ok} no ar - PR, SC e SP")
            c.drain(args.inicio)

            # modo rota
            c.js("(()=>{document.getElementById('routeChip').click(); return 'rota'})()")
            mark("rota Curitiba > Florianopolis - BR-376 + BR-101")
            c.drain(args.rota)
            print("rota:", c.js("JSON.stringify({on:ROUTE_ON, cams:DATA.filter(passes).length})"))

            for cid, texto in STOPS:
                c.js(f"""(()=>{{const c=DATA.find(x=>x.id==='{cid}');
                    if(!c) return 'sem camera';
                    const m=routeMetrics(c.lat,c.lon);
                    flyToOffset(c.lat, c.lon, 11);
                    return JSON.stringify({{km:Math.round(m.km), dev:+m.dev.toFixed(1)}});}})()""")
                c.drain(1.7)
                c.js(f"""(()=>{{const c=DATA.find(x=>x.id==='{cid}');
                    if(c) openCam(c); return 'abriu';}})()""")
                mark(texto)
                c.drain(args.parada)
                print("  ", texto, "->", c.js("document.getElementById('p-status').textContent"))
                c.js("(()=>{closePlayer(); return 'fechou'})()")
                c.drain(0.4)

            c.js("(()=>{document.getElementById('infoBtn').click(); return 'info'})()")
            mark("contato no (i) - contatoboralabs@gmail.com")
            c.drain(args.fim)
            n = len(c.frames)
            print("frames:", n)
            if n < 10:
                return 1
            listfile = write_frames(c.frames, OUT / "frames-rota")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
        shutil.rmtree(udir, ignore_errors=True)
        server.terminate()

    print("marcas:", [(round(t, 1), s[:28]) for t, s in marks])
    encodar_com_legendas(listfile, marks, OUT / "demo-rota-raw.mp4", legendas=not args.limpo)
    if not args.keep:
        shutil.rmtree(OUT / "frames-rota", ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
