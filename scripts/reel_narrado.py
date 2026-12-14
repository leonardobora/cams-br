#!/usr/bin/env python3
"""Reel narrado 9:16: voz do BORA + demo da rota + legendas queimadas.

O áudio é o mestre. O script:
  1. normaliza a voz (tira silêncio inicial, loudnorm -16 LUFS, mono 48 kHz)
  2. transcreve com faster-whisper (word timestamps, pt-BR)
  3. agrupa as palavras em legendas curtas (<= 34 chars, <= 3,2 s) e escreve um .ass
  4. ajusta o vídeo base à duração da fala (corta o que sobra ou congela o último quadro)
  5. queima as legendas com libass e muxa o áudio

Pré-requisitos (locais, não entram no CI):
  - faster-whisper no python que roda este script (o venv do Hermes tem: 1.2.1)
  - modelo `small` do faster-whisper já baixado (~/.cache/huggingface)
  - ffmpeg com libass (filtro `ass`)

Uso:
  python scripts/reel_narrado.py ~/Work/cams-br-notas/narracao.m4a
  python scripts/reel_narrado.py narracao.ogg --video out/demo-rota-limpo-9x16.mp4 \\
      --out out/reels-narrado-9x16.mp4 --model small
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"
VIDEO_PADRAO = OUT / "demo-rota-limpo-9x16.mp4"
MAX_CHARS = 34
MAX_DUR = 3.2
GAP_QUEBRA = 0.42
FIM_FRASE = ".!?:;"

# Correções de transcrição que o whisper erra com sotaque/ruído (aplicadas só na legenda).
CORRECOES = [
    (r"G\s*-?\s*Tr[uú]be\b", "GitHub"),
    (r"\bforc[oa]\b", "fork"),
    (r"\bestrinh[oa]s?\b", "stream"),
    (r"\bGit\s*Hube\b", "GitHub"),
]


def corrigir(txt: str) -> str:
    import re
    for pat, rep in CORRECOES:
        txt = re.sub(pat, rep, txt, flags=re.I)
    return txt


def rel(p: Path) -> str:
    try:
        return str(Path(p).resolve().relative_to(ROOT))
    except ValueError:
        return str(p)


def probe_dur(p: Path) -> float:
    return float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(p)], capture_output=True, text=True).stdout.strip())


def normalizar_voz(src: Path, dst: Path) -> None:
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(src),
        "-af", "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.2,"
               "loudnorm=I=-16:TP=-1.5:LRA=11",
        "-ar", "48000", "-ac", "1", str(dst)], check=True)


PROMPT_PADRAO = (
    "Mapa comunitário de câmeras públicas de rodovia e de praia no Paraná, Santa Catarina e São Paulo. "
    "Conexão DCTV, CET-SP, DER-PR, BR-101, BR-376, PR-092, Curitiba, Florianópolis, Joinville, Itajaí, Itapema. "
    "GitHub, pull request, PR, fork, código aberto."
)


def transcrever(wav: Path, modelo: str = "small", prompt: str | None = None) -> list[dict]:
    from faster_whisper import WhisperModel  # import tardio: só esta etapa precisa
    m = WhisperModel(modelo, device="cpu", compute_type="int8")
    segs, info = m.transcribe(str(wav), language="pt", word_timestamps=True, vad_filter=True,
                              initial_prompt=prompt or None, condition_on_previous_text=False)
    print(f"  whisper: idioma={info.language} ({info.language_probability:.2f})")
    palavras: list[dict] = []
    for s in segs:
        for w in (s.words or []):
            t = str(w.word).strip()
            if t:
                palavras.append({"w": t, "a": float(w.start), "b": float(w.end)})
    # junta tokens partidos pelo tokenizer (ex.: "BR" + "-101")
    juntos: list[dict] = []
    for p in palavras:
        pw: str = str(p["w"])
        if juntos and (pw.startswith("-") or str(juntos[-1]["w"]).endswith("-")):
            juntos[-1] = {"w": str(juntos[-1]["w"]) + pw, "a": juntos[-1]["a"], "b": p["b"]}
        else:
            juntos.append({"w": pw, "a": p["a"], "b": p["b"]})
    return juntos


def agrupar(palavras: list[dict]) -> list[dict]:
    """Junta palavras em cartelas curtas de legenda."""
    grupos, atual = [], []
    for p in palavras:
        if atual:
            ini = atual[0]["a"]
            dur = p["b"] - ini
            txt = " ".join(x["w"] for x in atual + [p])
            gap = p["a"] - atual[-1]["b"]
            if len(txt) > MAX_CHARS or dur > MAX_DUR or gap > GAP_QUEBRA:
                grupos.append(atual)
                atual = []
        atual.append(p)
        if p["w"][-1] in FIM_FRASE and len(" ".join(x["w"] for x in atual)) >= 16:
            grupos.append(atual)
            atual = []
    if atual:
        grupos.append(atual)
    return grupos


def ass_time(t: float) -> str:
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def escrever_ass(grupos: list[dict], dst: Path, total: float, formato: str = "9x16") -> None:
    if formato == "16x9":
        px, py, fs, mv = 1920, 1080, 46, 108
    else:
        px, py, fs, mv = 1080, 1920, 54, 430
    cab = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {px}
PlayResY: {py}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Liberation Sans,{fs},&H00FFFFFF,&H00FFFFFF,&H800E1116,&H800E1116,1,0,0,0,100,100,0,0,3,16,0,2,70,70,{mv},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    linhas = []
    for i, g in enumerate(grupos):
        t0 = max(0.0, g[0]["a"] - 0.06)
        t1 = g[-1]["b"] + 0.18
        if i + 1 < len(grupos):
            t1 = min(t1, grupos[i + 1][0]["a"] - 0.04)
        t1 = min(t1, total)
        txt = corrigir(" ".join(x["w"] for x in g)).replace("{", "(").replace("}", ")")
        if t1 - t0 < 0.2:
            continue
        linhas.append(f"Dialogue: 0,{ass_time(t0)},{ass_time(t1)},Cap,,0,0,0,,{txt}")
    dst.write_text(cab + "\n".join(linhas) + "\n", encoding="utf-8")
    print(f"  legendas: {len(linhas)} cartelas -> {dst.relative_to(ROOT)}")


def montar(video: Path, voz: Path, ass: Path, dst: Path, dur_audio: float) -> None:
    dur_video = probe_dur(video)
    ratio = dur_audio / dur_video
    vf = ""
    # Se a fala for ate ~28% mais longa que o video, desacelera o video para casar
    # (screen recording tolera; fica melhor que um ultimo quadro congelado).
    # So acima disso congela o ultimo quadro.
    if 1.03 < ratio <= 1.28:
        vf = f"setpts=PTS*{ratio:.4f},"
        print(f"  video {dur_video:.1f}s < fala {dur_audio:.1f}s: desacelera o vídeo em {ratio:.2f}x")
    elif ratio > 1.28:
        pad = dur_audio - dur_video + 0.25
        vf = f"tpad=stop_mode=clone:stop_duration={pad:.2f},"
        print(f"  video {dur_video:.1f}s << fala {dur_audio:.1f}s: congela o último quadro +{pad:.1f}s")
    else:
        print(f"  video {dur_video:.1f}s >= fala {dur_audio:.1f}s: corta no fim da fala")
    vf += f"ass={ass.relative_to(ROOT)},fps=30,format=yuv420p"
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-i", str(voz),
        "-filter_complex", f"[0:v]{vf}[v];[1:a]afade=t=out:st={max(0.0, dur_audio - 0.35):.2f}:d=0.35[a]",
        "-map", "[v]", "-map", "[a]", "-t", f"{dur_audio + 0.25:.2f}",
        "-c:v", "libx264", "-crf", "20", "-preset", "medium",
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
        "-movflags", "+faststart", str(dst)], check=True)
    print(f"  saida: {rel(dst)} ({(dst).stat().st_size / 1024:.0f} KB, {probe_dur(dst):.1f}s)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("audio", type=Path, help="gravação da narração (m4a/ogg/wav/mp3)")
    ap.add_argument("--formato", choices=["9x16", "16x9"], default="9x16",
                    help="9x16 = Reels/Shorts (default); 16x9 = horizontal (LinkedIn/YouTube)")
    ap.add_argument("--video", type=Path,
                    help="base sem legendas queimadas (default: out/demo-rota-limpo-<formato>.mp4)")
    ap.add_argument("--out", type=Path,
                    help="saida (default: out/reels-narrado-<formato>.mp4)")
    ap.add_argument("--model", default="small", help="modelo do faster-whisper (small/tiny/base)")
    ap.add_argument("--json", action="store_true", help="grava out/narracao-words.json")
    ap.add_argument("--prompt", default=PROMPT_PADRAO,
                    help="vocabulário passado ao whisper (ajuda em GitHub/fork/nomes de rodovia)")
    ap.add_argument("--roteiro", type=Path, help="arquivo com o texto lido; usa como prompt do whisper")
    args = ap.parse_args()
    if args.video is None:
        args.video = OUT / f"demo-rota-limpo-{args.formato}.mp4"
    if args.out is None:
        args.out = OUT / f"reels-narrado-{args.formato}.mp4"

    audio = args.audio.expanduser().resolve()
    if not audio.exists():
        print(f"não achei o áudio: {audio}", file=sys.stderr)
        return 1
    if not args.video.exists():
        print(f"não achei o vídeo base: {args.video}\n"
              f"gere antes: python3 scripts/record_route_demo.py --limpo", file=sys.stderr)
        return 1
    OUT.mkdir(exist_ok=True)
    args.out = args.out.expanduser().resolve()
    args.out.parent.mkdir(parents=True, exist_ok=True)

    voz = OUT / "narracao-voz.wav"
    print("[1/4] normalizando a voz")
    normalizar_voz(audio, voz)
    dur_audio = probe_dur(voz)
    print(f"  fala: {dur_audio:.1f}s")

    print("[2/4] transcrevendo (faster-whisper)")
    prompt = args.prompt
    if args.roteiro:
        prompt = args.roteiro.expanduser().read_text(encoding="utf-8")[:1200]
    palavras = transcrever(voz, args.model, prompt)
    if not palavras:
        print("whisper não achou fala no áudio", file=sys.stderr)
        return 1
    print(f"  {len(palavras)} palavras, cópia: {' '.join(p['w'] for p in palavras)[:120]}…")
    if args.json:
        (OUT / "narracao-words.json").write_text(json.dumps(palavras, ensure_ascii=False, indent=1))

    print("[3/4] legendas")
    grupos = agrupar(palavras)
    ass = OUT / "narracao.ass"
    escrever_ass(grupos, ass, dur_audio, args.formato)

    print("[4/4] mux + queima das legendas")
    montar(args.video.resolve(), voz, ass, args.out, dur_audio)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
