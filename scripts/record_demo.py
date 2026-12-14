#!/usr/bin/env python3
"""Grava a demo do cams-br sem depender de gravador de tela do sistema.

Roteiro (≈30 s): mapa completo -> filtro PR -> acha a ocorrência na PRC-476 ->
popup com a câmera a 1,1 km -> clica -> linha tracejada + player ao vivo ->
pula para a BR-376 (obras, câmera mais perto a 126 km) -> botão (i) e contato.

Como funciona: sobe um `chromium --headless=new` com CDP, liga
`Page.startScreencast`, guarda cada frame com o timestamp do próprio Chrome e
monta o mp4 com ffmpeg (concat demuxer + fps=30). Nada de x11grab/wf-recorder:
a sessão aqui é sem display, e o screencast por CDP é determinístico.

Uso:
    python3 scripts/record_demo.py            # gera out/demo-raw.mp4 + 16x9 + 9x16
    python3 scripts/record_demo.py --keep     # mantém os frames em out/frames/
"""
from __future__ import annotations

import argparse
import base64
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"

W, H = 1440, 900


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class CDP:
    """Cliente CDP mínimo, single-thread: `call()` lê eventos enquanto espera."""

    def __init__(self, ws):
        self.ws = ws
        self.n = 0
        self.frames: list[tuple[float, str]] = []

    def _send(self, method, **params):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        return self.n

    def _read(self, timeout=20):
        msg = json.loads(self.ws.recv(timeout=timeout))
        if msg.get("method") == "Page.screencastFrame":
            p = msg["params"]
            ts = (p.get("metadata") or {}).get("timestamp") or time.time()
            self.frames.append((ts, p["data"]))
            self._send("Page.screencastFrameAck", sessionId=p["sessionId"])
        return msg

    def call(self, method, timeout=40, **params):
        i = self._send(method, **params)
        t0 = time.time()
        while time.time() - t0 < timeout:
            msg = self._read(timeout=timeout)
            if msg.get("id") == i:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})
        raise TimeoutError(method)

    def drain(self, seconds: float):
        """Segura o relógio por N segundos processando frames (senão não grava)."""
        t0 = time.time()
        while time.time() - t0 < seconds:
            try:
                self._read(timeout=max(0.05, seconds - (time.time() - t0)))
            except Exception:
                break

    def js(self, expr, timeout=30):
        r = self.call("Runtime.evaluate", timeout=timeout, expression=expr,
                      returnByValue=True, awaitPromise=True)
        if r.get("exceptionDetails"):
            raise RuntimeError(f"JS: {r['exceptionDetails'].get('text')} :: {expr[:80]}")
        return r.get("result", {}).get("value")

    def wait_js(self, expr, timeout=30, every=0.4):
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                if self.js(expr):
                    return True
            except Exception:
                pass
            self.drain(every)
        return False


def launch(w=W, h=H):
    udir = tempfile.mkdtemp(prefix="camsrec-")
    proc = subprocess.Popen(
        ["chromium", "--headless=new", "--remote-debugging-port=0",
         f"--user-data-dir={udir}", f"--window-size={w},{h}", "--hide-scrollbars",
         "--no-first-run", "--no-default-browser-check", "--disable-translate",
         "--force-device-scale-factor=1", "--autoplay-policy=no-user-gesture-required",
         "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pf = Path(udir) / "DevToolsActivePort"
    for _ in range(120):
        if pf.exists() and pf.read_text().strip():
            break
        time.sleep(0.25)
    port = int(pf.read_text().splitlines()[0])
    targets = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json").read())
    page = next(t for t in targets if t["type"] == "page")
    return proc, page["webSocketDebuggerUrl"], udir


def write_frames(frames, outdir: Path) -> Path:
    outdir.mkdir(parents=True, exist_ok=True)
    frames = sorted(frames, key=lambda t: t[0])
    lines = ["ffconcat version 1.0"]
    for k, (ts, data) in enumerate(frames):
        f = outdir / f"f{k:05d}.jpg"
        f.write_bytes(base64.b64decode(data))
        nxt = frames[k + 1][0] if k + 1 < len(frames) else ts + 0.5
        dur = min(max(nxt - ts, 0.001), 2.0)
        lines += [f"file '{f.name}'", f"duration {dur:.3f}"]
    lines.append(f"file 'f{len(frames) - 1:05d}.jpg'")
    (outdir / "list.txt").write_text("\n".join(lines) + "\n")
    return outdir / "list.txt"


def encodar(listfile: Path, raw: Path):
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
        "-i", str(listfile), "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,fps=30,format=yuv420p",
        "-c:v", "libx264", "-crf", "20", "-preset", "veryfast", str(raw)], check=True)

    # 16:9 1080p (LinkedIn)
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(raw),
        "-vf", "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=0x0e1116",
        "-c:v", "libx264", "-crf", "21", "-preset", "veryfast",
        "-movflags", "+faststart", str(OUT / "demo-16x9.mp4")], check=True)

    # 9:16 (reels): vídeo em cima, fundo desfocado da mesma cena
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(raw),
        "-filter_complex",
        "[0:v]split[a][b];"
        "[b]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,gblur=sigma=28,eq=brightness=-0.12[bg];"
        "[a]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,format=yuv420p",
        "-c:v", "libx264", "-crf", "21", "-preset", "veryfast",
        "-movflags", "+faststart", str(OUT / "demo-9x16.mp4")], check=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true", help="mantém frames em out/frames/")
    ap.add_argument("--url", default=None)
    args = ap.parse_args()

    OUT.mkdir(exist_ok=True)
    server = None
    if args.url:
        url = args.url
    else:
        port = free_port()
        url = f"http://127.0.0.1:{port}/#mapa"
        server = subprocess.Popen([sys.executable, "-m", "http.server", str(port),
                                   "--bind", "127.0.0.1"], cwd=ROOT,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.0)

    proc, ws_url, udir = launch()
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
            print("dados carregados:", ok, "| cameras:", c.js("DATA.length"), "| ocorrencias:", c.js("CONDS.length"))
            c.drain(2.5)

            # 1) filtro PR, para a câmera parar no Sul
            c.js("(()=>{[...document.querySelectorAll('.chip')].find(x=>x.dataset.f==='PR').click();return 'ok'})()")
            c.drain(2.0)

            # 2) achado 1: PR-092 com obras — câmera mais próxima a 24 km (YouTube, autoplay+mute)
            alvo = "PR092"   # obras na pista, litoral — câmera mais perto: Afonso Pena (YouTube, toca no headless)
            c.js(f"""(()=>{{
                const o = CONDS.find(x=>x.road==='{alvo}');
                map.flyTo([o.lat, o.lon], 11, {{duration: 1.6}});
                return JSON.stringify({{road:o.road, km:o.km_start, perto:o.nearest[0].km, cam:o.nearest[0].title}});
            }})()""")
            c.drain(2.6)
            print("alvo:", c.js("JSON.stringify(CONDS.find(x=>x.road==='PR092').nearest[0])")[:160])
            c.js(f"""(()=>{{
                const m = condLayer.getLayers().find(m=>(m.options.title||'').startsWith('{alvo}'));
                if (m) m.openPopup();
                return !!m;
            }})()""")
            c.drain(3.4)

            # 3) clica na câmera mais próxima -> linha tracejada + player
            c.js("(()=>{const a=document.querySelector('.leaflet-popup-content a.near'); if(a) a.click(); return !!a})()")
            c.drain(9.0)
            print("player:", c.js("document.getElementById('p-title').textContent"),
                  "|", c.js("document.getElementById('p-status').textContent"))

            # 4) achado 2: BR-376 obras, e a câmera mais perto está longe (o furo é o dado)
            c.js("(()=>{const b=document.getElementById('p-close')||document.querySelector('#player .x'); if(b) b.click(); return 'closed'})()")
            c.drain(0.6)
            c.js("""(()=>{
                const o = CONDS.find(x=>x.road==='BR376' && x.km_start===249);
                map.flyTo([o.lat, o.lon], 9, {duration: 1.8});
                return 'ok';
            })()""")
            c.drain(2.8)
            c.js("""(()=>{
                const m = condLayer.getLayers().find(m=>(m.options.title||'').startsWith('BR376'));
                if (m) m.openPopup();
                return !!m;
            })()""")
            c.drain(3.6)

            # 5) botão (i) -> contato
            c.js("(()=>{document.getElementById('infoBtn').click(); return 'ok'})()")
            c.drain(3.2)
            c.js("(()=>{document.getElementById('infoClose').click(); return 'ok'})()")
            c.drain(1.0)

            n = len(c.frames)
            print("frames capturados:", n)
            if n < 10:
                print("poucos frames — algo não renderizou", file=sys.stderr)
                return 1
            listfile = write_frames(c.frames, OUT / "frames")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
        shutil.rmtree(udir, ignore_errors=True)
        if server:
            server.terminate()

    encodar(listfile, OUT / "demo-raw.mp4")
    dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(OUT / "demo-raw.mp4")],
                         capture_output=True, text=True).stdout.strip()
    for f in ("demo-raw.mp4", "demo-16x9.mp4", "demo-9x16.mp4"):
        p = OUT / f
        print(f"  {f}: {p.stat().st_size/1024:.0f} KB")
    print("duracao:", dur, "s")
    if not args.keep:
        shutil.rmtree(OUT / "frames", ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
