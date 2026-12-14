# Como contribuir

O projeto é Python 3 apenas com biblioteca padrão. Não adicione dependências
externas ao build (`build.py`, `scripts/`). O mapa (`index.html`) pode usar CDN
no navegador; o coletor, não.

Antes de escrever código, leia `docs/SCHEMA.md` para o formato exato do JSON e
as regras invioláveis abaixo.

## Regras invioláveis

Estas regras não são preferências de estilo; um adaptador que as viole não
entra no repositório.

1. **Nunca burlar login, token ou paywall.** Fonte que exige autenticação,
   API com token privado, cookie de sessão pago ou contorno de bloqueio fica
   fora do inventário. Se a câmera existe mas não dá para verificar por fora,
   registre com `kind: "embed"` e `verify.unsupported` com a URL do embed; o
   motivo aparecerá em `status.reason`. Não tente engenharia reversa de token
   para "só verificar".
2. **Nunca gravar, proxiar ou restrear.** Nada de salvar frames, vídeo ou
   histórico de imagem; nada de proxy, restream, transcodificação ou cache de
   mídia. O JSON guarda apenas metadados e URLs da origem. O player aponta
   para a origem (iframe do provedor, `<img>` da CET, `youtube-nocookie`).
   Baixar a playlist/HEAD para verificar é permitido; guardar o conteúdo, não.
3. **Nunca indexar rosto ou placa.** Não rode OCR, detecção facial, reconhecimento
   de pessoas ou veículos, nem armazene recortes. O dado é de trânsito e de via
   pública, não de indivíduo (LGPD).
4. **Sempre registrar procedência e precisão geográfica.** Todo registro leva
   `source` (nome legível), `source_url` (URL pública da câmera ou do catálogo)
   e `geo_precision` quando a coordenada vier de catálogo ou geocodificação.
   Coordenada sem origem declarada não entra.
5. **Respeitar a fonte.** User-Agent identificável, volume baixo, cache em
   disco para HTML que não muda, e as políticas de cada serviço (Nominatim:
   1 req/s). Não transformar o build em crawler agressivo.

## Contrato do adaptador

Um adaptador é uma função em `build.py` (ou módulo importado por ele) que
devolve uma **lista de dicionários**. Cada registro precisa ter, no mínimo:

| Campo | Tipo | Regra |
|---|---|---|
| `id` | string | Único e estável entre builds. Use prefixo da fonte: `<fonte>:<chave>`, ex.: `dctv:itapema_centro`, `pdc:foz:<slug>`, `cet:<pasta>`, `yt:<channel_id>`. Não use índice de posição nem URL com query/token que expira. |
| `title` | string | Título da câmera como o operador publica. |
| `city` | string | Município. |
| `uf` | string | Sigla maiúscula de 2 letras. |
| `lat` | número ou `null` | Decimal WGS 84. `null` se a fonte não publica; o geocoding preenche depois. |
| `lon` | número ou `null` | Idem. |
| `source` | string | Nome legível da fonte/operador. |
| `source_url` | string | URL pública da câmera (página de onde o registro saiu). |
| `kind` | string | Um de `hls`, `cet_frames`, `embed`, `youtube_live`. |
| `play` | objeto | Como o player exibe; formato por `kind` na tabela abaixo. |

Campos adicionais aceitos e usados pelo build:

- `subtitle` (string): texto auxiliar; pode ser `""`.
- `geo_precision` (string): obrigatório quando o adaptador já traz coordenada
  da fonte (`"catalogo"`). Se `lat`/`lon` vierem `null`, deixe para o
  `geocode_missing` preencher (`"nominatim/poi"` ou `"cidade/aprox"`).
- `verify` (objeto): o que o verificador deve consultar; obrigatório porque
  `build.verify()` lê `cam["verify"][...]`. Formatos abaixo.
- Campos de procedência específicos da fonte (ex.: `category`, `partner`,
  `catalog_status`, `site_flag_ativa`). São permitidos, mas flags da fonte
  **não substituem** a verificação: grave-as com nome que deixe claro que são
  declaração do operador.

### `play` e `verify` por transporte

| `kind` | `play` | `verify` |
|---|---|---|
| `hls` | `{"hls": "<master .m3u8>", "embed": "<player/iframe>", "mode": "hlsjs"` ou `"embed"`, `"poster"` opcional`}` | `{"hls": "<mesmo master .m3u8>"}` |
| `cet_frames` | `{"frame_url": "<url>/{n}.jpg", "frames": <int>, "frame_ms": <int>}` | `{"frame_url": "<url do frame 1>", "frames": <int>}` |
| `youtube_live` | `{"channel": "<channel_id>", "fallback_video": "<video_id>"}` (o `embed` é escrito pelo `verify`) | `{"channel": "<channel_id>", "video": "<último video_id>"}` |
| `embed` | `{"embed": "<url do iframe>", "mode": "embed"}` | `{"unsupported": "<url do embed>"}` |

`play.mode` em HLS não é estética: `"hlsjs"` só quando o CDN entrega o `.m3u8`
com CORS aberto e toca direto no hls.js; `"embed"` quando é preciso usar o
iframe do provedor (ex.: LogicaHost recusa `Origin` externo). Meça antes de
escolher; ver README, seção "O que aprendemos medindo".

## Regra de verificação por transporte

A prova de vida é sempre medida agora, nunca copiada do painel da fonte. Use
as funções de `build.py` (`verify_hls`, `verify`, `yt_resolve_live`,
`yt_is_live`) em vez de reimplementar HTTP.

- **HLS** (`verify_hls`): GET no master precisa devolver 200 com `#EXTM3U`.
  Ordem de confiabilidade:
  1. Se a playlist de mídia tiver `#EXT-X-PROGRAM-DATE-TIME`, a idade do último
     é a idade real do frame; `ok` exige `< 300` s. Esse é o melhor sinal.
  2. Senão, resolve a primeira variante `.m3u8` e faz HEAD no último segmento
     (`.ts`/`.mp4`/`.m4s`/`.aac`): `ok` exige 200 e `Content-Type` `video/mp2t`
     ou `video/*`.
  Não use apenas HEAD no master: CDN fMP4 pode responder 404 a HEAD em
  segmento; por isso a ordem acima.
- **Frames JPEG** (`cet_frames`): HEAD no frame 1 precisa devolver 200,
  `Content-Type` `image/*` e `Last-Modified` com idade `< 7200` s (2 h de
  folga porque o slot 1 de N frames fica atrasado por construção). Flag
  `ativa` do site não é prova.
- **YouTube** (`youtube_live`): a chave durável é o canal, não o `videoId`.
  Resolva por `yt_resolve_live(channel)` (frequência de `"videoId"` na página
  `/channel/<id>/live`) e reconfirme com `yt_is_live(video)` procurando
  `"isLiveNow":true` na página do vídeo. `videoId` fixo apodrece.
- **Embed de terceiro** (`embed`): não se verifica por fora (`ok: false`,
  motivo `"player de terceiro (API privada)"`). Não tente contornar.

Se o transporte não se encaixa em nenhum dos quatro, não invente um quinto
`kind` sem atualizar `build.verify`, `docs/SCHEMA.md` e o player.

## Deduplicação por URL de HLS

O mesmo stream pode chegar por dois caminhos (ex.: Portal da Cidade e catálogo
DCTV, como Itapema). Antes de somar listas, compare a URL de HLS normalizada:

- chave = `play.get("hls", "").rstrip("/")` (sem barra final);
- o registro já presente vence, e o duplicado é descartado (o `build.py`
  mantém o do catálogo DCTV, que tem coordenada exata, categoria e parceiro);
- registre no log quantos foram descartados;
- também vale para a mesma fonte: não emita dois registros com o mesmo HLS.

Se a URL de HLS não existir (ex.: `embed`), a deduplicação cai para
`(source_url)` normalizada; não deduplique por título, que se repete entre
cidades.

## Geocodificação

Rode apenas para registros com `lat`/`lon` nulos (os que têm coordenada de
catálogo não passam pelo Nominatim). Use o `geocode_missing` existente.

- Serviço: Nominatim/OSM (`https://nominatim.openstreetmap.org/search`), no
  máximo **1 requisição por segundo** (o código dorme 1,2 s entre chamadas;
  não economize esse sono).
- **User-Agent identificável** com nome do projeto e contato
  (`NOMINATIM_UA` no `build.py`); nunca UA genérico de navegador nem vazio.
- **Cache em disco em `cache/geo.json`**, chaveado pela consulta em minúsculas
  (`q.lower()`), com o valor `{"lat": ..., "lon": ..., "q": ...}`. Não repita
  consulta já em cache; `--no-geo` usa só o cache.
- Monte a consulta a partir do título limpo (`geo_queries` remove sufixo
  " em Cidade" e nomes de comércio) + `city` + `uf` + `Brasil`. Título cru com
  nome de comércio normalmente devolve nada.
- Se o POI não resolver, o fallback é centroide da cidade (`cache/city_centers.json`)
  mais deslocamento determinístico pelo `id`, e o registro recebe
  `geo_precision: "cidade/aprox"`. Jamais invente coordenada sem esse caminho.
- Resultado do POI: `geo_precision: "nominatim/poi"`. Coordenada do catálogo:
  `"catalogo"`.

## Passo a passo para adicionar uma fonte

1. **Sonde a fonte à mão** (curl/Python) e confirme: URL pública, sem login,
   sem token privado, e qual transporte entrega o vídeo (HLS, frames, embed,
   YouTube). Guarde as URLs medidas e a data.
2. **Escreva o adaptador** `fetch_<fonte>(ufs)` devolvendo a lista no contrato
   acima. Reaproveite `get`/`cached_get` para UA, timeout e cache; se guardar
   HTML em cache, use um subdiretório em `cache/` (ex.: `cache/pdc/`).
3. **Filtre por UF** se o catálogo for nacional (`ufs` vem de `--uf`), e não
   emita registro sem `id`, `kind`, `title`, `city`, `uf`, `source`,
   `source_url`, `play` e `verify`.
4. **Deduplique** pela URL de HLS contra as listas já montadas no `main()`.
5. **Inclua o adaptador no `main()`** na ordem das fontes (catálogo com
   coordenada boa primeiro, para ganhar a deduplicação), antes de
   `geocode_missing` e da etapa de verificação.
6. **Verifique de verdade**: rode `python3 build.py --uf XX` (sem `--no-geo`
   quando houver coordenada nova) e depois `python3 scripts/verify_data.py`
   para re-verificar o JSON publicado. Divergência acima de 20% indica fonte
   instável ou verificador errado, não "sorte".
7. **Atualize a documentação**: `docs/SCHEMA.md` se houver campo/valor novo
   (ex.: `kind`, `play.mode`, `geo_precision`); `README.md` na tabela de fontes
   com UF, transporte, acesso e resultado medido.
8. **Nada de commit de segredo**: chaves e tokens ficam fora do repositório.
   O repositório é público na parte de dados (CC-BY-4.0) e código (MIT); não
   inclua nome de pessoa, placa, imagem ou captura de tela com indivíduo
   identificável.

## Checklist de revisão

- [ ] Só biblioteca padrão no build.
- [ ] Sem login/token/paywall contornado; sem gravação, proxy ou restream.
- [ ] Sem OCR/detecção facial/placa.
- [ ] `source`, `source_url` e `geo_precision` presentes e corretos.
- [ ] `verify` preenchido no formato do `kind`; `verify_data.py` roda.
- [ ] Deduplicação por HLS aplicada.
- [ ] Nominatim respeitado (1 req/s, UA identificável, cache).
- [ ] Docs atualizados.

Dúvida sobre uma fonte: abra uma issue com a URL pública, o transporte
observado e a data da medição, antes de mandar o código.
