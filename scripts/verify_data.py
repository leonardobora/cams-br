#!/usr/bin/env python3
"""Re-verifica na hora todas as cameras de data/cameras.json.

Le o JSON publicado, chama ``build.verify`` para cada camera e compara o
``status.ok`` gravado com o resultado medido agora. Imprime uma tabela
(UF, cidade, titulo, estado no JSON, estado medido agora, motivo) e um
resumo com a contagem de divergencias por fonte.

Reutiliza as funcoes de verificacao de ``build.py`` (import build) em vez de
duplicar logica de HTTP. Nao altera nenhum arquivo.

Uso:
    python3 scripts/verify_data.py
    python3 scripts/verify_data.py --uf PR
    python3 scripts/verify_data.py --workers 4

Saida: 0 se as divergencias nao passarem de 20% das cameras; 1 se passarem;
2 se nao for possivel importar o build.py ou ler o JSON.
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CAMERAS_JSON = ROOT / "data" / "cameras.json"


def carregar_build():
    """Importa o build.py da raiz do repositorio.

    Devolve o modulo ou encerra com mensagem clara e codigo 2, para nao
    confundir falha de ambiente com divergencia de dados (codigo 1).
    """
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    try:
        import build  # noqa: F401
    except Exception as exc:  # ImportError, SyntaxError, erro em tempo de import
        print(
            "ERRO: nao foi possivel importar build.py de "
            f"{ROOT}: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        print(
            "Verifique se o script esta em scripts/ dentro do repositorio "
            "cams-br e se build.py existe na raiz.",
            file=sys.stderr,
        )
        raise SystemExit(2)
    return build


def limpar(texto: str, largura: int) -> str:
    """Remove acentos e corta para caber na coluna da tabela."""
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFKD", str(texto))
        if not unicodedata.combining(c)
    )
    sem_acento = sem_acento.replace("\n", " ").replace("\r", " ")
    if len(sem_acento) > largura:
        return sem_acento[: largura - 1] + "~"
    return sem_acento


def detalhe_medicao(status: dict) -> str:
    """Resume o que foi medido, para a coluna de motivo."""
    if status.get("ok"):
        if "frame_age_s" in status:
            return f"frame {status.get('frame_age_s')}s"
        if "playlist_age_s" in status:
            return f"{status.get('segments')} seg, {status.get('playlist_age_s')}s"
        if "segments" in status:
            return f"{status.get('segments')} seg"
        if "video" in status:
            return f"video {status.get('video')}"
        return "ok"
    motivo = status.get("reason")
    if motivo:
        return str(motivo)
    if status.get("frame_age_s") is not None:
        return f"frame velho ({status.get('frame_age_s')}s)"
    if "frame_age_s" in status:
        return "frame sem Last-Modified"
    ctype = str(status.get("content_type") or "")
    if ctype and not ctype.startswith(("image/", "video/")):
        return f"content-type {ctype}"
    if "http" in status:
        return f"http {status.get('http')}"
    return "sem detalhe"


def verificar_uma(build, cam: dict) -> dict:
    """Roda build.verify numa copia da camera.

    A copia evita que o verificador (YouTube escreve play.embed) altere os
    dados lidos do JSON. Falha de rede dentro do verificador vira resultado
    com motivo, sem derrubar o lote.
    """
    try:
        medido = build.verify(copy.deepcopy(cam))
        if not isinstance(medido, dict):
            medido = {"ok": False, "reason": "verificador devolveu nao-dicionario"}
    except Exception as exc:
        medido = {"ok": False, "reason": f"erro no verificador: {type(exc).__name__}: {exc}"}
    return medido


def motivo_linha(gravado_ok: bool, medido: dict) -> str:
    """Texto da coluna 'motivo', deixando a divergencia explicita."""
    detalhe = detalhe_medicao(medido)
    if gravado_ok != bool(medido.get("ok")):
        if gravado_ok and not medido.get("ok"):
            return f"JSON=ONLINE, agora=FORA ({detalhe})"
        return f"JSON=FORA, agora=ONLINE ({detalhe})"
    if not gravado_ok:
        return f"ambos FORA ({detalhe})"
    return f"ambos ONLINE ({detalhe})"


def main() -> int:
    ap = argparse.ArgumentParser(description="Re-verifica data/cameras.json na hora.")
    ap.add_argument("--data", default=str(CAMERAS_JSON), help="caminho do cameras.json")
    ap.add_argument("--uf", default="", help="filtra por UF (ex.: PR)")
    ap.add_argument("--workers", type=int, default=8, help="verificacoes em paralelo (default: 8)")
    args = ap.parse_args()

    build = carregar_build()

    caminho = Path(args.data)
    if not caminho.is_absolute():
        caminho = ROOT / caminho
    try:
        payload = json.loads(caminho.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"ERRO: nao foi possivel ler {caminho}: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    cams = payload.get("cameras")
    if not isinstance(cams, list):
        print(f"ERRO: {caminho} nao tem a lista 'cameras'.", file=sys.stderr)
        return 2
    if args.uf:
        alvo = args.uf.strip().upper()
        cams = [c for c in cams if (c.get("uf") or "").upper() == alvo]
    if not cams:
        print("Nenhuma camera para verificar.", file=sys.stderr)
        return 0

    total = len(cams)
    print(f"Re-verificando {total} cameras de {caminho.relative_to(ROOT) if caminho.is_relative_to(ROOT) else caminho}")
    print(f"JSON gerado em {payload.get('generated_at')} (online declarado: {payload.get('online')})")
    print(f"workers={max(1, args.workers)}; isso pode levar alguns minutos em HLS lento.")
    print()

    workers = max(1, args.workers)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        medidos = list(pool.map(lambda c: verificar_uma(build, c), cams))

    linhas = []
    divergencias_por_fonte: dict[str, dict[str, int]] = {}
    divergentes = 0

    for cam, medido in zip(cams, medidos):
        gravado_ok = bool((cam.get("status") or {}).get("ok"))
        medido_ok = bool(medido.get("ok"))
        diverge = gravado_ok != medido_ok
        if diverge:
            divergentes += 1
        fonte = cam.get("source") or "(sem fonte)"
        cont = divergencias_por_fonte.setdefault(fonte, {"total": 0, "divergencias": 0})
        cont["total"] += 1
        if diverge:
            cont["divergencias"] += 1
        linhas.append((cam, gravado_ok, medido_ok, medido, diverge))

    cabecalho = (
        f"{'UF':2s}  {'CIDADE':18s}  {'TITULO':42s}  "
        f"{'JSON':7s}  {'AGORA':7s}  MOTIVO"
    )
    print(cabecalho)
    print("-" * len(cabecalho))
    for cam, gravado_ok, medido_ok, medido, diverge in linhas:
        uf = limpar(cam.get("uf") or "??", 2)
        cidade = limpar(cam.get("city") or "", 18)
        titulo = limpar(cam.get("title") or "", 42)
        estado_json = "ONLINE" if gravado_ok else "FORA"
        estado_agora = "ONLINE" if medido_ok else "FORA"
        motivo = motivo_linha(gravado_ok, medido)
        marca = "  <<< DIVERGENCIA" if diverge else ""
        print(f"{uf:2s}  {cidade:18s}  {titulo:42s}  {estado_json:7s}  {estado_agora:7s}  {motivo}{marca}")

    pct = (divergentes / total * 100.0) if total else 0.0
    print()
    print("Resumo")
    print(f"  cameras verificadas: {total}")
    print(f"  divergencias:        {divergentes} ({pct:.1f}%)")
    print(f"  limite:              20% (acima disso, saida 1)")
    print()
    print("Divergencias por fonte (ordenado por divergencias):")
    for fonte, cont in sorted(
        divergencias_por_fonte.items(),
        key=lambda kv: (-kv[1]["divergencias"], kv[0]),
    ):
        print(
            f"  {cont['divergencias']:>3d} de {cont['total']:>3d}  "
            f"{fonte}"
        )

    return 1 if pct > 20.0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
