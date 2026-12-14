#!/usr/bin/env python3
"""cams-br — inventario de cameras publicas brasileiras, com prova de vida.

Fase 2 (Parana): a rede "Portal da Cidade" publica cameras de verdade em
`<cidade>.portaldacidade.com/cameras-ao-vivo`. Cada camera e um iframe do player
LogicaHost, e o player entrega o **HLS** por tras (1080p, CORS `*`). Isso
converte 3 cameras em ~30 sem tocar em API privada.

Cadeia medida (14/12/2026):

    /cameras-ao-vivo            -> slugs no proprio HTML (sem JS)
    /cameras-ao-vivo/<slug>     -> <iframe src="playerv.logicahost.com.br/video-ip-camera/...">
    playerv.../<...>/<canal>.stream/  -> HTML com videoNN.logicahost.com.br/<acct>/<canal>.stream/playlist.m3u8
    playlist.m3u8               -> master; main_stream.m3u8 -> segmentos .ts

Prova de vida do HLS = master 200 + segmento + HEAD no ultimo `.ts` devolvendo
video/mp2t. Esse CDN nao manda Last-Modified: o proprio segmento e a prova.

Licoes que entraram no desenho:
- `videoId` fixo apodrece (o do aeroporto virou video de aviao) -> chave duravel
  e o canal do YouTube, resolvido por frequencia de "videoId" a cada build.
- A flag `ativa` do Cam.aspx da CET mente nas duas direcoes -> mtime do frame manda.

Uso:
    python3 build.py                 # PR + SC (costa do verao)
    python3 build.py --uf PR         # so Parana
    python3 build.py --no-geo        # sem Nominatim (usa cache)
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
CACHE = ROOT / "cache"
PDC = CACHE / "pdc"
UA = "cams-br/0.2 (+https://github.com/leonardobora/cams-br; auditoria de fontes publicas)"
NOMINATIM_UA = "cams-br/0.2 (inventario de cameras publicas; contato: contatoboralabs@gmail.com)"
TIMEOUT = 25


def get(url: str, *, ua: str = UA, method: str = "GET", retries: int = 2, referer: str | None = None):
    """GET/HEAD tolerante: devolve (status, headers, body_bytes)."""
    last = None
    for attempt in range(retries + 1):
        headers = {"User-Agent": ua, "Accept-Language": "pt-BR,pt"}
        if referer:
            headers["Referer"] = referer
        req = urllib.request.Request(url, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                body = r.read() if method != "HEAD" else b""
                return r.status, dict(r.headers), body
        except urllib.error.HTTPError as e:
            last = (e.code, dict(e.headers or {}), b"")
        except Exception as e:  # timeout, dns, tls
            last = (0, {}, repr(e).encode())
        time.sleep(0.8 * (attempt + 1))
    return last


def cached_get(url: str, path: Path) -> str:
    """GET com cache em disco: a segunda execucao nao incomoda o vizinho."""
    if path.exists() and path.stat().st_size > 1000:
        return path.read_text(errors="ignore")
    status, _, body = get(url, referer="https://guaratuba.portaldacidade.com/")
    text = body.decode("utf-8", "replace") if status == 200 else ""
    if text:
        path.write_text(text)
    return text


# --------------------------------------------------------------------------- #
# Fonte 0: Conexão DCTV — rede catarinense com **catálogo público em JSON**
# (95 câmeras com latitude/longitude exatas, categoria e parceiro).
# O stream é o mesmo host que aparece nos iframes do Portal da Cidade:
#   player: https://stream.conexaodctv.com.br/live/<id>
#   HLS:    https://stream.conexaodctv.com.br/live/<id>/index.m3u8
# Medido 14/12/2026: 80 de 95 ids resolvem direto; o resto 404 no path.
# --------------------------------------------------------------------------- #
DCTV_API = "https://painel.conexaodctv.com.br/api/get-cameras.php"
DCTV_LIVE = "https://stream.conexaodctv.com.br/live/{id}"
DCTV_HLS = "https://stream.conexaodctv.com.br/live/{id}/index.m3u8"


def fetch_dctv(ufs: set[str]) -> list[dict]:
    status, _, body = get(DCTV_API)
    if status != 200:
        print(f"  ! DCTV: catalogo respondeu {status}", file=sys.stderr)
        return []
    try:
        catalogo = json.loads(body)
    except Exception as e:
        print(f"  ! DCTV: JSON invalido ({e})", file=sys.stderr)
        return []
    print(f"      catalogo: {len(catalogo)} cameras")
    out, por_uf = [], {}
    for c in catalogo:
        partes = [p.strip() for p in (c.get("cidade") or "").split(" - ") if p.strip()]
        uf = next((p for p in reversed(partes) if len(p) == 2 and p.isupper()), "")
        if uf not in ufs:
            continue
        city = partes[0] if partes else ""
        cid = c.get("id") or ""
        if not cid:
            continue
        por_uf[uf] = por_uf.get(uf, 0) + 1
        lat = c.get("latitude") or None
        lon = c.get("longitude") or None
        out.append({
            "id": f"dctv:{cid}",
            "kind": "hls",
            "title": (c.get("nome") or cid).strip(),
            "subtitle": c.get("descricao", "") or c.get("endereco", ""),
            "city": city, "uf": uf,
            "category": c.get("categoria", ""),
            "partner": c.get("parceiro", ""),
            "catalog_status": c.get("status", ""),
            "lat": float(lat) if lat else None,
            "lon": float(lon) if lon else None,
            "geo_precision": "catalogo" if (lat and lon) else None,
            "source": "Conexão DCTV",
            "source_url": DCTV_LIVE.format(id=cid),
            "play": {"hls": DCTV_HLS.format(id=cid), "embed": DCTV_LIVE.format(id=cid), "mode": "hlsjs",
                     "poster": f"https://portal.conexaodctv.com.br/{c['thumbnail']}" if c.get("thumbnail") else ""},
            "verify": {"hls": DCTV_HLS.format(id=cid)},
        })
    print(f"      {len(out)} cameras em {por_uf}")
    return out


# --------------------------------------------------------------------------- #
# Fonte 1: rede Portal da Cidade (municipal) — HLS via player LogicaHost
# --------------------------------------------------------------------------- #
PDC_INDEX = "https://www.portaldacidade.com/"


def pdc_city_cams(sub: str) -> tuple[str, str, list[str]]:
    """Devolve (cidade, uf, slugs) de um subdominio da rede."""
    page = cached_get(f"https://{sub}.portaldacidade.com/cameras-ao-vivo", PDC / f"{sub}.html")
    if not page:
        return "", "", []
    m = re.search(r"C[âa]meras ao vivo em\s+([^/<]+?)\s*/\s*([A-Z]{2})", page)
    city, uf = (m.group(1).strip(), m.group(2)) if m else ("", "")
    slugs = sorted({s for s in re.findall(r'/cameras-ao-vivo/([a-z0-9-]+)"', page) if not s.isdigit()})
    return city, uf, slugs


def pdc_cam_stream(sub: str, slug: str) -> dict | None:
    """Resolve uma camera: titulo, iframe e o transporte por tras dele.

    Medido 14/12/2026 — a mesma rede usa tres players diferentes:
      playerv.logicahost.com.br  -> HLS em videoNN.logicahost.com.br/<acct>/<canal>.stream/playlist.m3u8
      stream.conexaodctv.com.br  -> HLS direto em /live/<canal>/index.m3u8
      app.camerite.com/embed/... -> app Angular; stream vem de API com token (nao entra)
      youtube.com/embed/<id>     -> live do YouTube
    """
    det = cached_get(f"https://{sub}.portaldacidade.com/cameras-ao-vivo/{slug}", PDC / f"{sub}__{slug}.html")
    if not det:
        return None
    mt = re.search(r"<title>C[âa]mera ao vivo:\s*([^<|]+?)\s*\|\s*Portal da Cidade", det)
    title = html.unescape(mt.group(1)).strip() if mt else slug.replace("-", " ").replace("_,", ", ").title()
    mthumb = re.search(r'https://image\.portaldacidade\.com/unsafe/[^"\s]+/https://bucket\.portaldacidade\.com/[^"\s]+', det)

    iframes = [s for s in re.findall(r'<iframe[^>]+src="([^"]+)"', det) if "googletagmanager" not in s]
    if not iframes:
        return None
    src = html.unescape(iframes[0]).strip()

    base = {"title": title, "poster": mthumb.group(0) if mthumb else "", "embed": src}

    if "youtube.com/embed/" in src or "youtube-nocookie.com/embed/" in src:
        vid = re.search(r'/embed/([A-Za-z0-9_-]{11})', src)
        if not vid:
            return None
        return {**base, "kind": "youtube_live", "play": {"embed": src, "video": vid.group(1)},
                "verify": {"video": vid.group(1)}}

    if "playerv.logicahost" in src:
        pl_path = PDC / f"{sub}__{slug}.player.html"
        pl = pl_path.read_text(errors="ignore") if pl_path.exists() else cached_get(src, pl_path)
        if not pl:
            return None
        mh = re.search(r'KCcam\.tocar\(\s*v\s*,\s*"([^"]+)"', pl) or \
             re.search(r'(https?:[^"\'<>]*?playlist\.m3u8)', pl)
        if not mh:
            return None
        # o player escreve a URL com escape de JS: https:\/\/video02...\/playlist.m3u8
        hls = mh.group(1).replace("\\/", "/")
        return {**base, "kind": "hls", "play": {"hls": hls, "embed": src}, "verify": {"hls": hls}}

    if "conexaodctv" in src:
        hls = src.rstrip("/") + "/index.m3u8"
        return {**base, "kind": "hls", "play": {"hls": hls, "embed": src}, "verify": {"hls": hls}}

    if src.endswith(".m3u8"):
        return {**base, "kind": "hls", "play": {"hls": src, "embed": src}, "verify": {"hls": src}}

    # camerite e afins: app com API/token -> fica de fora (nao se burla autenticacao)
    return {**base, "kind": "embed", "play": {"embed": src}, "verify": {"unsupported": src}}


def fetch_portaldacidade(ufs: set[str]) -> list[dict]:
    index = cached_get(PDC_INDEX, PDC / "_network.html")
    subs = sorted(set(re.findall(r"https://([a-z0-9-]+)\.portaldacidade\.com", index)))
    print(f"      rede: {len(subs)} subdominios")
    out: list[dict] = []
    for sub in subs:
        city, uf, slugs = pdc_city_cams(sub)
        if not slugs or uf not in ufs:
            continue
        got = 0
        for slug in slugs:
            cam = pdc_cam_stream(sub, slug)
            if not cam:
                continue
            got += 1
            out.append({
                "id": f"pdc:{sub}:{slug}",
                "kind": cam["kind"],
                "title": cam["title"],
                "subtitle": city,
                "city": city, "uf": uf,
                "lat": None, "lon": None,
                "source": f"Portal da Cidade {city}",
                "source_url": f"https://{sub}.portaldacidade.com/cameras-ao-vivo/{slug}",
                "play": {**cam["play"], "mode": cam["play"].get("mode", "embed")},
                "verify": cam["verify"],
            })
        print(f"      {uf} {city:22s} {got:>2}/{len(slugs)} cameras resolvidas")
    return out


# --------------------------------------------------------------------------- #
# Fonte 4 (não-vídeo): ocorrências nas rodovias estaduais do PR.
# O WebGIS do DER-PR roda GeoServer com **WFS aberto** (98 camadas). A view
# `derpr:VGEOOCORRENCIA` entrega o que a câmera não vê: obra, interdição,
# desastre natural, com rodovia, km inicial/final, tipo, situação e geometria.
# Medido 14/12/2026: 8 ocorrências abertas (BR-376 km 249-254 e 349-354 entre elas).
# --------------------------------------------------------------------------- #
DER_WFS = ("https://sider.der.pr.gov.br/geoserver/ows?service=WFS&version=2.0.0"
           "&request=GetFeature&typeName=derpr:VGEOOCORRENCIA&outputFormat=application/json")


def _centroide(geom: dict) -> tuple[float | None, float | None]:
    """Point -> ele mesmo; LineString/Polygon -> média dos vértices."""
    if not geom:
        return None, None
    t, c = geom.get("type"), geom.get("coordinates")
    if not c:
        return None, None
    if t == "Point":
        pts = [c]
    elif t == "LineString":
        pts = c
    elif t == "MultiLineString":
        pts = [p for line in c for p in line]
    elif t == "Polygon":
        pts = c[0]
    else:
        return None, None
    lon = sum(p[0] for p in pts) / len(pts)
    lat = sum(p[1] for p in pts) / len(pts)
    return round(lat, 6), round(lon, 6)


def fetch_der_ocorrencias() -> dict:
    status, _, body = get(DER_WFS)
    out = {"source": "DER-PR (WebGIS/WFS)", "source_url": DER_WFS,
           "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "count": 0, "occurrences": []}
    if status != 200:
        out["error"] = f"WFS respondeu {status}"
        print(f"  ! DER-PR WFS: {status}", file=sys.stderr)
        return out
    try:
        fc = json.loads(body)
    except Exception as e:
        out["error"] = f"JSON invalido: {e}"
        return out
    for f in fc.get("features", []):
        p = f.get("properties") or {}
        lat, lon = _centroide(f.get("geometry") or {})
        out["occurrences"].append({
            "id": p.get("CDOCORRENCIA"),
            "road": (p.get("SGRODOVIA") or "").strip(),
            "stretch": (p.get("NMTRECHO") or "").strip(),
            "km_start": p.get("NUKMINI"),
            "km_end": p.get("NUKMFIM"),
            "type": (p.get("DETIPOOCORRENCIA") or "").strip(),
            "situation": (p.get("DESITUACAO") or "").strip(),
            "cause": (p.get("DECAUSA") or "").strip(),
            "condition": (p.get("DECONDICAO") or "").strip(),
            "ends_at": p.get("DTTERMINO"),
            "open": p.get("DTTERMINO") is None,
            "lat": lat, "lon": lon,
            "geometry": (f.get("geometry") or {}).get("type"),
        })
    out["count"] = len(out["occurrences"])
    out["open"] = sum(1 for o in out["occurrences"] if o["open"])
    print(f"      DER-PR: {out['count']} ocorrencias ({out['open']} abertas)")
    return out


def _hav_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distância em km (haversine) — suficiente para "a câmera mais perto é X"."""
    from math import radians, sin, cos, asin, sqrt
    dlat, dlon = radians(lat2 - lat1), radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2 * 6371.0 * asin(sqrt(a))


def attach_nearest(cond: dict, cams: list, k: int = 3) -> None:
    """Liga cada ocorrência às câmeras mais próximas — é a ponte texto↔imagem.

    Sem isso o losango diz "obra no km 249" e o mapa não tem o que mostrar dali.
    Com isso, o popup oferece a imagem viva mais perto daquele trecho.
    """
    cand = [c for c in cams if c.get("lat") is not None and c.get("lon") is not None]
    for o in cond.get("occurrences", []):
        if o.get("lat") is None:
            o["nearest"] = []
            continue
        dist = sorted(((_hav_km(o["lat"], o["lon"], c["lat"], c["lon"]), c) for c in cand),
                      key=lambda t: t[0])[:k]
        o["nearest"] = [{"id": c["id"], "title": c["title"], "city": c.get("city"),
                         "uf": c.get("uf"), "km": round(d, 1),
                         "online": bool((c.get("status") or {}).get("ok")),
                         "lat": c["lat"], "lon": c["lon"]} for d, c in dist]
    perto = [o["nearest"][0]["km"] for o in cond.get("occurrences", []) if o.get("nearest")]
    if perto:
        print(f"      ocorrencia->camera: mais perto {min(perto)} km, mais longe {max(perto)} km")


# --------------------------------------------------------------------------- #
# Fonte 2: CET-SP — Cam.aspx embute o array gCams com pasta/qtdeImagens/ativa.
# Frames JPEG em /Cams/<pasta>/<n>.jpg, ciclo de 1040 ms, sem auth.
# Medido: `ativa:false` NAO significa parado; o mtime do frame manda.
# --------------------------------------------------------------------------- #
CET_PAGE = "https://cameras.cetsp.com.br/View/Cam.aspx"
CET_BASE = "https://cameras.cetsp.com.br/Cams"

CET_HINTS = {
    149: ("Candido Portinari", "R Paúva (próx. Anhanguera)", -23.5177, -46.7203),
    68: ("Clube Nacional", "Av Marquês de São Vicente", -23.5271, -46.6644),
    189: ("Exterior", "R Tabatinguera (Centro)", -23.5485, -46.6363),
    48: ("Francisco Matarazzo", "Av Pompéia x Viaduto Pompéia", -23.5262, -46.6690),
    78: ("Jose Vieira de C Mesquita", "Av Marquês de São Vicente", -23.5255, -46.6685),
    191: ("Marginal Pinheiros", "Pte Cidade Jardim", -23.5793, -46.6906),
    230: ("Nossa Senhora da Lapa", "R Clélia", -23.5251, -46.7006),
    23: ("Paulista", "Av Brigadeiro Luiz Antônio", -23.5613, -46.6558),
    58: ("Pompéia", "R Guiara x R Prof Alfonso Bovero", -23.5290, -46.6797),
}


def fetch_cet() -> list[dict]:
    status, _, body = get(CET_PAGE)
    if status != 200:
        print(f"  ! CET: pagina respondeu {status}", file=sys.stderr)
        return []
    text = body.decode("utf-8", "replace")
    cams = []
    for m in re.finditer(r"gCams\.push\(\{(.*?)\}\);", text, re.S):
        rec = {}
        for k, v in re.findall(r"(\w+):\s*('(?:[^'\\]|\\.)*'|[\w.]+)", m.group(1)):
            rec[k] = v.strip("'") if v.startswith("'") else v
        try:
            pasta = int(rec["pasta"]); qtde = int(rec.get("qtdeImagens", 25))
        except (KeyError, ValueError):
            continue
        name, sub, lat, lon = CET_HINTS.get(pasta, (rec.get("titulo", f"cam {pasta}"), rec.get("subTitulo", ""), None, None))
        cams.append({
            "id": f"cet:{pasta}", "kind": "cet_frames",
            "title": rec.get("titulo", name),
            "subtitle": ", ".join(x for x in [rec.get("subTitulo", ""), rec.get("detalhe", "")] if x),
            "city": "São Paulo", "uf": "SP", "lat": lat, "lon": lon,
            "source": "cetsp.com.br", "source_url": CET_PAGE,
            "site_flag_ativa": rec.get("ativa") == "true",
            "play": {"frame_url": f"{CET_BASE}/{pasta}/{{n}}.jpg", "frames": qtde, "frame_ms": 1040},
            "verify": {"frame_url": f"{CET_BASE}/{pasta}/1.jpg", "frames": qtde},
        })
    return cams


# --------------------------------------------------------------------------- #
# Fonte 3: YouTube live de canal (chave duravel = channel id)
# --------------------------------------------------------------------------- #
YT_SOURCES = [
    {"channel": "UCRS3VpOYLusVv9pkLNVCWGQ", "fallback_video": "Md8m7diJaOk",
     "title": "Guaratuba — orla e centro (agregado)", "subtitle": "os 5 pontos no mesmo quadro",
     "city": "Guaratuba", "uf": "PR", "lat": -25.8828, "lon": -48.5744,
     "source": "Portal da Cidade Guaratuba (YouTube)",
     "source_url": "https://guaratuba.portaldacidade.com/cameras-ao-vivo"},
    {"channel": "UClRZWniZ39tsF-LHcevWY1Q", "fallback_video": "bLLOk8Z8-iA",
     "title": "Aeroporto Afonso Pena (CWB)", "subtitle": "Curitiba — São José dos Pinhais",
     "city": "São José dos Pinhais", "uf": "PR", "lat": -25.5285, "lon": -49.1758,
     "source": "canal YouTube (via camerasdomundo)",
     "source_url": "https://camerasdomundo.com/aeroporto-internacional-afonso-pena/"},
]


def yt_resolve_live(channel: str) -> tuple[str | None, str]:
    """A pagina /channel/<id>/live nao traz canonical nem isLiveNow no HTML
    inicial: o sinal util e a frequencia de "videoId" (o da live aparece ~17x,
    os do canal ~5x). Reconfirmado no watch page por "isLiveNow":true."""
    status, _, body = get(f"https://www.youtube.com/channel/{channel}/live")
    if status != 200:
        return None, ""
    page = body.decode("utf-8", "replace")
    ids = re.findall(r'"videoId":"([A-Za-z0-9_-]{11})"', page)
    mt = re.search(r'"title":"([^"]{3,140})","lengthSeconds"', page)
    title = html.unescape(mt.group(1)) if mt else ""
    if not ids:
        return None, title
    return max(set(ids), key=ids.count), title


def yt_is_live(video: str) -> tuple[bool, str]:
    status, _, body = get(f"https://www.youtube.com/watch?v={video}")
    if status != 200:
        return False, ""
    page = body.decode("utf-8", "replace")
    mt = re.search(r"<title>([^<]{3,160})", page)
    title = html.unescape(mt.group(1)).replace(" - YouTube", "") if mt else ""
    return '"isLiveNow":true' in page, title


def fetch_youtube() -> list[dict]:
    out = []
    for s in YT_SOURCES:
        video, _ = yt_resolve_live(s["channel"])
        out.append({
            "id": f"yt:{s['channel']}", "kind": "youtube_live",
            "title": s["title"], "subtitle": s["subtitle"],
            "city": s["city"], "uf": s["uf"], "lat": s["lat"], "lon": s["lon"],
            "source": s["source"], "source_url": s["source_url"],
            "play": {"channel": s["channel"], "fallback_video": s["fallback_video"]},
            "verify": {"channel": s["channel"], "video": video or s["fallback_video"]},
        })
        print(f"      {s['city']:18s} live={video or '—'}")
    return out


# --------------------------------------------------------------------------- #
# Verificacao por tipo de transporte
# --------------------------------------------------------------------------- #
def verify_hls(url: str) -> dict:
    """Prova de vida de HLS, por ordem de confiabilidade:

    1. `#EXT-X-PROGRAM-DATE-TIME` na playlist de midia -> idade real do frame
       (a Conexao DCTV manda isso; e o melhor sinal que existe).
    2. senao, HEAD no ultimo segmento .ts -> 200 + video/mp2t (LogicaHost).
       Alguns CDNs (DCTV) respondem 404 a HEAD em segmento .mp4: por isso a
       ordem acima, e nao o contrario.
    """
    now_dt = datetime.now(timezone.utc)
    now = now_dt.isoformat(timespec="seconds")
    status, headers, body = get(url)
    if status != 200:
        return {"ok": False, "http": status, "reason": f"master {status}", "checked_at": now}
    text = body.decode("utf-8", "replace")
    if "#EXTM3U" not in text:
        return {"ok": False, "http": status, "reason": "sem #EXTM3U", "checked_at": now}

    base = url.rsplit("/", 1)[0] + "/"
    media_text = text
    is_var = lambda s: re.match(r"^(?:https?://)?\S*\.m3u8(?:\?\S*)?$", s) is not None
    is_seg = lambda s: re.match(r"^(?:https?://)?\S*\.(?:ts|mp4|m4s|aac)(?:\?\S*)?$", s) is not None

    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.startswith("#")]
    variants = [ln for ln in lines if is_var(ln) and not ln.startswith("http")]
    if variants and not any(is_seg(ln) for ln in lines):
        vurl = base + variants[0]
        st2, _, body2 = get(vurl)
        if st2 != 200:
            return {"ok": False, "http": st2, "reason": "variante m3u8 falhou", "checked_at": now}
        base = vurl.rsplit("/", 1)[0] + "/"
        media_text = body2.decode("utf-8", "replace")
        lines = [ln.strip() for ln in media_text.splitlines() if ln.strip() and not ln.startswith("#")]

    segs = [ln for ln in lines if is_seg(ln)]

    # 1) idade pelo PROGRAM-DATE-TIME (o CDN diz quando o frame foi capturado)
    pdts = re.findall(r"#EXT-X-PROGRAM-DATE-TIME:(\S+)", media_text)
    if pdts:
        try:
            last = pdts[-1].replace("Z", "+00:00")
            dt = datetime.fromisoformat(last)
            age = int((now_dt - dt).total_seconds())
            return {"ok": age < 300, "http": status, "segments": len(segs),
                    "playlist_age_s": age, "checked_at": now}
        except ValueError:
            pass

    if not segs:
        return {"ok": False, "reason": "playlist sem segmento", "checked_at": now}

    seg_url = segs[-1] if segs[-1].startswith("http") else base + segs[-1]
    st3, h3, _ = get(seg_url, method="HEAD")
    ctype = (h3.get("Content-Type") or "").lower()
    ok = st3 == 200 and ("mp2t" in ctype or ctype.startswith("video/"))
    return {"ok": ok, "http": status, "segments": len(segs), "last_segment": segs[-1][:70],
            "segment_http": st3, "segment_type": ctype, "checked_at": now}


def verify(cam: dict) -> dict:
    now = datetime.now(timezone.utc)
    if cam["kind"] == "hls":
        return verify_hls(cam["verify"]["hls"])
    if cam["kind"] == "embed":
        # player de terceiro com API/token propria: existe, mas nao se verifica por fora
        return {"ok": False, "reason": "player de terceiro (API privada)",
                "checked_at": now.isoformat(timespec="seconds")}
    if cam["kind"] == "cet_frames":
        status, headers, _ = get(cam["verify"]["frame_url"], method="HEAD")
        lm = headers.get("Last-Modified") or headers.get("last-modified")
        age_s = None
        if lm:
            try:
                dt = datetime.strptime(lm, "%a, %d %b %Y %H:%M:%S GMT").replace(tzinfo=timezone.utc)
                age_s = int((now - dt).total_seconds())
            except ValueError:
                pass
        ctype = (headers.get("Content-Type") or "").lower()
        # o slot 1 de N frames fica ~N*26 s atras por construcao; 2 h e folga.
        ok = status == 200 and ctype.startswith("image/") and age_s is not None and age_s < 2 * 3600
        return {"ok": ok, "http": status, "content_type": ctype, "frame_age_s": age_s,
                "checked_at": now.isoformat(timespec="seconds")}
    if cam["kind"] == "youtube_live":
        video, _ = yt_resolve_live(cam["verify"]["channel"])
        target = video or cam["verify"]["video"]
        cam["play"]["embed"] = f"https://www.youtube-nocookie.com/embed/{target}?autoplay=1&mute=1&playsinline=1&rel=0"
        live, title = yt_is_live(target)
        return {"ok": live, "video": target, "youtube_title": title,
                "checked_at": now.isoformat(timespec="seconds")}
    return {"ok": False, "reason": "sem verificador"}


# --------------------------------------------------------------------------- #
# Geocodificacao (Nominatim, 1 req/s, cache em cache/geo.json)
# --------------------------------------------------------------------------- #
def nominatim(q: str) -> dict | None:
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"q": q, "format": "json", "limit": 1})
    status, _, body = get(url, ua=NOMINATIM_UA)
    time.sleep(1.2)  # politica do Nominatim: max 1 req/s
    try:
        js = json.loads(body)
    except Exception:
        return None
    return {"lat": float(js[0]["lat"]), "lon": float(js[0]["lon"])} if js else None


def geo_queries(cam: dict) -> list[str]:
    """Titulo do operador inclui o municipio ("... em Guaratuba") e nomes de
    comercio: limpar antes de consultar, senao o Nominatim devolve nada."""
    t = re.sub(r"\s+em\s+[^-]+$", "", cam["title"]).strip(" -")
    qs = [f"{t}, {cam['city']}, {cam['uf']}, Brasil"]
    head = re.split(r"\s+-\s+|\s+x\s+", t)[0].strip()
    if head and head != t:
        qs.append(f"{head}, {cam['city']}, {cam['uf']}, Brasil")
    return qs


def geocode_missing(cams: list[dict], enable: bool) -> None:
    cache_file = CACHE / "geo.json"
    cache = json.loads(cache_file.read_text()) if cache_file.exists() else {}
    cc_file = CACHE / "city_centers.json"
    centers = json.loads(cc_file.read_text()) if cc_file.exists() else {}

    for cam in cams:
        if cam.get("lat") and cam.get("lon"):
            continue
        hit = None
        for q in geo_queries(cam):
            key = q.lower()
            if key not in cache:
                if not enable:
                    continue
                cache[key] = nominatim(q)
                if cache[key]:
                    cache[key]["q"] = q
            if cache.get(key):
                hit = cache[key]
                break
        if hit:
            cam["lat"], cam["lon"] = hit["lat"], hit["lon"]
            cam["geo_precision"] = "nominatim/poi"
            continue
        # fallback honesto: centroide da cidade + deslocamento deterministico
        ck = f"{cam['city']}/{cam['uf']}"
        if ck not in centers and enable:
            centers[ck] = nominatim(f"{cam['city']}, {cam['uf']}, Brasil")
        c = centers.get(ck)
        if c:
            h = sum(map(ord, cam["id"]))
            cam["lat"] = round(c["lat"] + ((h % 13) - 6) * 0.006, 5)
            cam["lon"] = round(c["lon"] + ((h % 17) - 8) * 0.007, 5)
            cam["geo_precision"] = "cidade/aprox"

    cache_file.parent.mkdir(exist_ok=True)
    cache_file.write_text(json.dumps(cache, ensure_ascii=False, indent=1))
    cc_file.write_text(json.dumps(centers, ensure_ascii=False, indent=1))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-geo", action="store_true", help="nao consulta Nominatim")
    ap.add_argument("--uf", default="PR,SC", help="UFs a incluir (default: PR,SC)")
    args = ap.parse_args()
    ufs = {u.strip().upper() for u in args.uf.split(",") if u.strip()}

    PDC.mkdir(parents=True, exist_ok=True)

    print("[0/5] Conexão DCTV (catálogo JSON publico) ...")
    cams = fetch_dctv(ufs)

    print("[1/5] Portal da Cidade ...")
    pdc = fetch_portaldacidade(ufs)
    # dedupe: o mesmo stream pode chegar pelos dois caminhos (Itapema, por ex.)
    ja = {c["play"].get("hls", "").rstrip("/") for c in cams if c.get("play")}
    dup = [c for c in pdc if c["play"].get("hls", "").rstrip("/") in ja]
    pdc = [c for c in pdc if c["play"].get("hls", "").rstrip("/") not in ja]
    if dup:
        print(f"      {len(dup)} do Portal da Cidade ja estavam no catalogo DCTV (deduplicadas)")
    cams += pdc
    print(f"      {len(cams)} cameras no total")

    print("[2/5] CET-SP ...")
    cams += fetch_cet()

    print("[3/5] YouTube ...")
    cams += fetch_youtube()

    geocode_missing(cams, enable=not args.no_geo)

    print("[4/5] verificando ...")
    for cam in cams:
        cam["status"] = verify(cam)
        st = cam["status"]
        flag = "OK  " if st.get("ok") else "FORA"
        if "frame_age_s" in st:
            extra = f"frame={st['frame_age_s']}s"
        elif "segments" in st:
            extra = f"{st['segments']} seg · {st.get('segment_type','')}"
        elif "video" in st:
            extra = st["video"]
        else:
            extra = st.get("reason", "")
        print(f"      {flag} {cam['uf']} {cam['city'][:16]:16s} {cam['title'][:46]:46s} {extra}")

    cams.sort(key=lambda c: (c["uf"] != "PR", c["uf"], c["city"], c["title"]))
    DATA.mkdir(exist_ok=True)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "count": len(cams),
        "online": sum(1 for c in cams if c["status"].get("ok")),
        "by_uf": {uf: sum(1 for c in cams if c["uf"] == uf) for uf in sorted({c["uf"] for c in cams})},
        "cameras": cams,
    }
    (DATA / "cameras.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1))
    print(f"[5/5] data/cameras.json — {payload['count']} cameras, {payload['online']} no ar {payload['by_uf']}")

    cond = fetch_der_ocorrencias()
    attach_nearest(cond, cams)
    (DATA / "conditions.json").write_text(json.dumps(cond, ensure_ascii=False, indent=1))
    print(f"      data/conditions.json — {cond['count']} ocorrencias ({cond.get('open', 0)} abertas) em rodovias do PR")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
