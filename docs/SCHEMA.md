# Esquema dos dados

Este documento descreve os campos **realmente gravados** hoje em
`data/cameras.json` e `data/conditions.json` pelo `build.py`. Os valores e
exemplos abaixo foram extraídos dos arquivos gerados em 14/12/2026
(133 câmeras, 106 no ar; 8 ocorrências abertas).

Convenções gerais:

- JSON em UTF-8, indentação de 1 espaço (`json.dumps(..., indent=1)`).
- Datas e horas em ISO 8601 com fuso UTC (`+00:00`)
  ou `null`/ausente quando não há dado.
- Idades (`*_age_s`) em segundos; distâncias (`km`) em quilômetros.
- Campos marcados como **opcional** podem estar ausentes ou `null` no
  registro. Todos os demais descritos como obrigatórios aparecem em 100%
  dos registros do arquivo atual.

## `data/cameras.json`

Inventário de câmeras com prova de vida. Estrutura de topo:

```json
{
 "generated_at": "2026-12-14T17:44:56+00:00",
 "count": 133,
 "online": 106,
 "by_uf": {"PR": 33, "SC": 91, "SP": 9},
 "cameras": []
}
```

| Campo | Tipo | Descrição |
|---|---|---|
| `generated_at` | string (ISO 8601 UTC) | Momento em que o arquivo foi escrito pelo `build.py`. |
| `count` | inteiro | `len(cameras)`. |
| `online` | inteiro | Quantas câmeras têm `status.ok == true` **no momento do build**. |
| `by_uf` | objeto `UF -> inteiro` | Contagem de câmeras por UF; chaves são apenas as UFs presentes. |
| `cameras` | lista de objetos | Registros de câmera (abaixo). |

### Registro de câmera

Exemplo real (fonte Conexão DCTV, HLS direto):

```json
{
 "id": "dctv:bc_4_av_cruzamento",
 "kind": "hls",
 "title": "4 Avenida  - Cruzamento Rua 2550",
 "subtitle": "Câmera instalada pra mostrar o Cruzamento da 4ª  Avenida com a Rua 2550",
 "city": "Balneário Camboriú",
 "uf": "SC",
 "category": "Trânsito",
 "partner": "HomeCell Assist. Técnica Celulares",
 "catalog_status": "ONLINE",
 "lat": -27.000257,
 "lon": -48.636898,
 "geo_precision": "catalogo",
 "source": "Conexão DCTV",
 "source_url": "https://stream.conexaodctv.com.br/live/bc_4_av_cruzamento",
 "play": {
  "hls": "https://stream.conexaodctv.com.br/live/bc_4_av_cruzamento/index.m3u8",
  "embed": "https://stream.conexaodctv.com.br/live/bc_4_av_cruzamento",
  "mode": "hlsjs",
  "poster": "https://portal.conexaodctv.com.br/img/thumb/bc_4_av_cruzamento.jpg"
 },
 "verify": {
  "hls": "https://stream.conexaodctv.com.br/live/bc_4_av_cruzamento/index.m3u8"
 },
 "status": {
  "ok": true,
  "http": 200,
  "segments": 7,
  "playlist_age_s": 0,
  "checked_at": "2026-12-14T17:42:29+00:00"
 }
}
```

#### Identificação e localização

| Campo | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `id` | string | sim | Chave estável no formato `<fonte>:<chave>`. Prefixos observados: `dctv:` (90), `pdc:` (32, formato `pdc:<subdominio>:<slug>`), `cet:` (9), `yt:` (2, id do canal). |
| `kind` | string | sim | Transporte do vídeo: `hls`, `cet_frames`, `embed` ou `youtube_live` (ver abaixo). |
| `title` | string | sim | Título dado pelo operador da câmera; pode repetir cidade, ponto comercial ou estar desatualizado. |
| `subtitle` | string | sim (pode ser `""`) | Texto auxiliar: descrição da DCTV, endereço, cidade ou observação. Vazio em 10 registros. |
| `city` | string | sim | Município. |
| `uf` | string | sim | Sigla de 2 letras em maiúsculas (`PR`, `SC`, `SP`). |
| `lat` | número (graus) | sim, pode ser `null` | Latitude decimal (WGS 84). No arquivo atual nenhum é `null`, mas o contrato permite. |
| `lon` | número (graus) | sim, pode ser `null` | Longitude decimal (WGS 84). Mesma observação. |
| `source` | string | sim | Nome legível da fonte/operador. Ex.: `"Conexão DCTV"`, `"Portal da Cidade Foz do Iguaçu"`, `"cetsp.com.br"`, `"canal YouTube (via camerasdomundo)"`. |
| `source_url` | string | sim | URL pública de onde o registro saiu (página da câmera, player ou catálogo). É a procedência. |

#### `geo_precision` (opcional)

Indica como `lat`/`lon` foram obtidos. **Opcional**: ausente em 11 registros
(as 9 câmeras CET e as 2 do YouTube, cuja coordenada é fixa no código e não
foi geocodificada). Valores reais gravados pelo código:

| Valor | Origem | Registros atuais |
|---|---|---|
| `catalogo` | Latitude/longitude publicadas pela própria fonte (DCTV). | 90 |
| `nominatim/poi` | Ponto de interesse devolvido pelo Nominatim a partir do título/cidade. | 22 |
| `cidade/aprox` | Centroide da cidade (Nominatim) mais deslocamento determinístico pelo `id`; erro de alguns km. | 10 |
| ausente | Coordenada fixa no adaptador, sem geocodificação. | 11 |

Observação: os valores efetivamente gravados são os da tabela acima
(`nominatim/poi`, `cidade/aprox`). Não invente outros valores sem alterar o
`build.py`.

#### `play`

Como o player deve exibir a câmera. O conteúdo depende de `kind`:

| `kind` | Campos de `play` | Significado |
|---|---|---|
| `hls` (111) | `hls` (string, URL do master `.m3u8`), `embed` (string, URL do player/iframe), `mode` (`"hlsjs"` ou `"embed"`), `poster` (opcional, URL de miniatura) | `mode: "hlsjs"` = o navegador toca o HLS direto (CORS aberto); `mode: "embed"` = usar iframe do player, porque o CDN do HLS recusa `Origin` externo. `poster` só existe nas câmeras DCTV. |
| `embed` (11) | `embed` (string), `mode` (sempre `"embed"`) | Player de terceiro (ex.: Camerite/KingCast) com API ou token próprio. Não é verificado por fora. |
| `cet_frames` (9) | `frame_url` (string com marcador `{n}`), `frames` (inteiro), `frame_ms` (inteiro) | Sequência de frames JPEG; substituir `{n}` por 1..`frames`. `frame_ms` é o intervalo do ciclo (1040 ms na CET). |
| `youtube_live` (2) | `channel` (string, id do canal), `fallback_video` (string, id de 11 caracteres), `embed` (string) | Live do YouTube. `embed` é (re)escrito por `build.verify()` com o vídeo resolvido no momento do build, usando `youtube-nocookie.com`. `mode` não existe neste tipo. |

Exemplos reais de `play` por tipo:

```json
"play": {"hls": "https://video02.logicahost.com.br/portaldacidade/fozsentidopontedaamizade01.stream/playlist.m3u8",
         "embed": "https://playerv.logicahost.com.br/video-ip-camera/.../fozsentidopontedaamizade01.stream/",
         "mode": "embed"}
```

```json
"play": {"embed": "https://video.kingcast.com.br/cam.php?c=portaldacidade&cam=fozaduanapontedaamizade&k=...&embed=1",
         "mode": "embed"}
```

```json
"play": {"frame_url": "https://cameras.cetsp.com.br/Cams/149/{n}.jpg",
         "frames": 25, "frame_ms": 1040}
```

```json
"play": {"channel": "UCRS3VpOYLusVv9pkLNVCWGQ",
         "fallback_video": "Md8m7diJaOk",
         "embed": "https://www.youtube-nocookie.com/embed/Md8m7diJaOk?autoplay=1&mute=1&playsinline=1&rel=0"}
```

#### `verify`

Espelho do que o verificador deve consultar; é o contrato entre adaptador
e `build.verify()`. Também depende de `kind`:

| `kind` | Conteúdo de `verify` |
|---|---|
| `hls` | `{"hls": "<url do master>"}` |
| `embed` | `{"unsupported": "<url do embed>"}` |
| `cet_frames` | `{"frame_url": "<url do frame 1>", "frames": <int>}` |
| `youtube_live` | `{"channel": "<id do canal>", "video": "<último vídeo resolvido>"}` |

#### `status`

Resultado da última verificação, gravado por `build.verify(cam)`. Campos
comuns e específicos:

| Campo | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `ok` | booleano | sim | Prova de vida no momento de `checked_at`. É o que define `online` no topo. |
| `checked_at` | string (ISO 8601 UTC) | sim | Quando a verificação rodou. |
| `http` | inteiro | opcional | Código HTTP da verificação (`200`, `404`, `502`, ...; `0` = falha de rede/timeout). Presente em 120 registros: todos os `hls` e `cet_frames`. Ausente em `embed` e `youtube_live`. |
| `reason` | string | opcional | Motivo de falha, em texto legível. Ex.: `"master 404"`, `"variante m3u8 falhou"`, `"player de terceiro (API privada)"`, `"sem #EXTM3U"`, `"playlist sem segmento"`. Presente em 24 registros. |
| `segments` | inteiro | opcional | Quantidade de segmentos na playlist de mídia HLS (branch sem `PROGRAM-DATE-TIME`, isto é, validado por HEAD no segmento). Presente em 98 `hls`. |
| `playlist_age_s` | inteiro | opcional | Idade, em segundos, do último `#EXT-X-PROGRAM-DATE-TIME` da playlist de mídia. É a idade real do frame na DCTV; `ok` exige `< 300`. Acompanha `segments` nos mesmos 98 `hls`. |
| `last_segment`, `segment_http`, `segment_type` | string / inteiro / string | opcional (só no branch de HEAD) | Último segmento, status HTTP e `Content-Type` do HEAD no segmento. Ausentes no arquivo atual porque todos os HLS que passam usam `PROGRAM-DATE-TIME`; podem aparecer quando o CDN não manda PDT. |
| `content_type` | string | opcional | `Content-Type` do frame JPEG. Presente nos 9 `cet_frames` (ex.: `"image/jpeg"`). |
| `frame_age_s` | inteiro | opcional | Idade, em segundos, do frame 1 obtido pelo `Last-Modified`. `ok` exige `image/*`, HTTP 200 e idade `< 7200`. Presente nos 9 `cet_frames`; pode ser `null` se o servidor não mandar `Last-Modified`. |
| `video` | string | opcional | Id de 11 caracteres do vídeo do YouTube resolvido na hora. Presente nos 2 `youtube_live`. |
| `youtube_title` | string | opcional | Título do vídeo vivo, lido da página do YouTube. Presente nos 2 `youtube_live`. |

Não existe `playlist_age_s` em `cet_frames`/`youtube_live`, nem `frame_age_s`
em `hls`; cada verificador grava apenas os campos do seu transporte.

Semântica de `ok` por transporte, como está no `build.py`:

- `hls`: master responde 200 com `#EXTM3U`; se houver
  `#EXT-X-PROGRAM-DATE-TIME`, `ok = playlist_age_s < 300`; caso contrário,
  a variante precisa abrir e o HEAD no último segmento precisa devolver 200
  com `video/mp2t` ou `video/*`.
- `cet_frames`: HEAD no frame 1 devolve 200, `Content-Type` `image/*`, e
  `frame_age_s < 7200` (2 h de folga para o slot 1 de ciclos longos).
- `youtube_live`: o canal resolve para um vídeo e a página do vídeo contém
  `"isLiveNow":true`.
- `embed`: sempre `ok: false` com motivo `"player de terceiro (API privada)"`;
  não é falha da câmera, é ausência de verificador externo.

#### Campos de procedência específicos de fonte (opcionais)

| Campo | Tipo | Onde aparece | Descrição |
|---|---|---|---|
| `category` | string | DCTV (90) | Categoria declarada no catálogo: `Trânsito`, `Turismo`, `Praias`, `Rodovias`, `Mirantes`, `Aeroportos`, `Rios`. |
| `partner` | string | DCTV (90) | Parceiro/patrocinador declarado no catálogo. |
| `catalog_status` | string | DCTV (90) | Status declarado pelo painel da fonte (`ONLINE`, `OFFLINE`); **não é prova** e divergiu do `status.ok` medido em 14/12/2026. |
| `site_flag_ativa` | booleano | CET (9) | Flag `ativa` do `Cam.aspx`; também não é prova (divergiu nas duas direções). |

## `data/conditions.json`

Ocorrências nas rodovias estaduais do PR (fonte DER-PR, WFS aberto do
WebGIS). Estrutura de topo:

```json
{
 "source": "DER-PR (WebGIS/WFS)",
 "source_url": "https://sider.der.pr.gov.br/geoserver/ows?service=WFS&version=2.0.0&request=GetFeature&typeName=derpr:VGEOOCORRENCIA&outputFormat=application/json",
 "fetched_at": "2026-12-14T17:44:56+00:00",
 "count": 8,
 "open": 8,
 "occurrences": []
}
```

| Campo | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `source` | string | sim | Nome da fonte. |
| `source_url` | string | sim | URL da consulta WFS usada. |
| `fetched_at` | string (ISO 8601 UTC) | sim | Momento da coleta. |
| `count` | inteiro | sim | `len(occurrences)`. |
| `open` | inteiro | opcional (gravado só quando a coleta deu certo) | Quantas ocorrências têm `open == true`. |
| `error` | string | opcional (só em falha) | Mensagem se o WFS não respondeu 200 ou devolveu JSON inválido; nesse caso `occurrences` pode vir vazio e `open` ausente. |
| `occurrences` | lista de objetos | sim | Ocorrências (abaixo). |

### Registro de ocorrência

Exemplo real:

```json
{
 "id": 6032,
 "road": "PR180",
 "stretch": "ENTR. PR-566 (P/ ITAPEJARA DO OESTE) - ENTR.PR-483/892 (FCO. BELTRÃO)",
 "km_start": 493.481,
 "km_end": 494.881,
 "type": "DER - Situação de Engenharia Adversa",
 "situation": "Em fase de Licitação",
 "cause": "Chuvas prolongadas",
 "condition": "Tráfego normal",
 "ends_at": null,
 "open": true,
 "lat": -26.070431,
 "lon": -53.02975,
 "geometry": "LineString",
 "nearest": [
  {
   "id": "dctv:chapeco_centro",
   "title": "PANORÂMICA CENTRO CHAPECÓ",
   "city": "Chapecó",
   "uf": "SC",
   "km": 119.9,
   "online": true,
   "lat": -27.083591,
   "lon": -52.617967
  }
 ]
}
```

| Campo | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `id` | inteiro | sim | `CDOCORRENCIA` no WFS. |
| `road` | string | sim | Rodovia (`SGRODOVIA`), ex.: `"PR180"`, `"BR376"`. Sem espaços nas pontas; pode ser `""`. |
| `stretch` | string | sim | Trecho (`NMTRECHO`), em maiúsculas como vem da fonte; pode ser `""`. |
| `km_start` | número | sim, pode ser `null` | Km inicial (`NUKMINI`). A fonte às vezes manda inteiro, às vezes decimal. |
| `km_end` | número | sim, pode ser `null` | Km final (`NUKMFIM`). |
| `type` | string | sim | Tipo (`DETIPOOCORRENCIA`). Ex.: `"DER - Obras na Pista"`, `"DC - Desastre Naturais"`, `"DER - Situação de Engenharia Adversa"`. |
| `situation` | string | sim | Situação (`DESITUACAO`), ex.: `"Em fase de Licitação"`. |
| `cause` | string | sim | Causa (`DECAUSA`), ex.: `"Chuvas prolongadas"`. |
| `condition` | string | sim | Condição de tráfego (`DECONDICAO`), ex.: `"Tráfego normal"`. |
| `ends_at` | string ou `null` | sim | `DTTERMINO`; `null` quando não há término previsto. |
| `open` | booleano | sim | `ends_at is None`. No arquivo atual, 8 de 8 abertas. |
| `lat` | número ou `null` | sim | Centroide da geometria (média dos vértices; Point = ele mesmo). |
| `lon` | número ou `null` | sim | Centroide da geometria. |
| `geometry` | string ou `null` | sim | Tipo GeoJSON original: `Point`, `LineString`, `MultiLineString`, `Polygon` (ou `null`). `Polygon` usa o anel externo; `MultiPolygon` não é tratado e resulta em `null`. |
| `nearest` | lista de objetos | opcional (só após `attach_nearest`) | Até 3 câmeras mais próximas por haversine, ordenadas por `km` crescente. Lista vazia quando a ocorrência não tem coordenada. No arquivo atual todas têm 3. |

### `nearest[]`

| Campo | Tipo | Descrição |
|---|---|---|
| `id` | string | `id` da câmera em `cameras.json`. |
| `title` | string | `title` da câmera. |
| `city` | string ou `null` | `city` da câmera. |
| `uf` | string ou `null` | `uf` da câmera. |
| `km` | número | Distância haversine em km, arredondada a 1 casa decimal. No arquivo atual varia de 1,1 a 217,8 km. |
| `online` | booleano | `bool(status.ok)` da câmera no build. |
| `lat` | número | Latitude da câmera. |
| `lon` | número | Longitude da câmera. |

## Relação entre os dois arquivos

`data/cameras.json` e `data/conditions.json` são gerados no mesmo run do
`build.py`, mas em momentos distintos: `cameras.json` primeiro, com
`status` de cada câmera; depois o DER-PR é coletado e `attach_nearest` usa a
lista de câmeras já verificada. Assim, `nearest[].online` reflete o mesmo
`status.ok` gravado em `cameras.json` (a não ser que os arquivos tenham sido
regenerados separadamente por edição manual).

Consumidor de referência: `index.html` (Leaflet + hls.js) lê os dois arquivos.
Para re-verificar sem regerar tudo, use `scripts/verify_data.py`.
