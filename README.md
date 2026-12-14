# cams-br

**No ar:** https://leonardobora.github.io/cams-br/ — a entrada é uma tela simples
(📷🇧🇷 **CAMS-BR** pulsando); o clique abre o mapa. Tudo em PT-BR.

Inventário de câmeras públicas brasileiras com **prova de vida**. Não é um clone
do World Watcher: é a camada que falta antes dele — saber **quais** fontes públicas
existem, **como** se fala com cada uma e **se estão no ar agora**.

Estado no snapshot de 14/12/2026 (22:34 UTC): **136 câmeras inventariadas, 105 no ar**
(PR 33 · SC 91 · SP 12) e **8 ocorrências abertas** em rodovias estaduais do PR.
O CI refaz o inventário 1×/dia e versiona o resultado; a contagem viva está em
`data/cameras.json` (`count`, `online`, `generated_at`).

### Modo rota (Curitiba → Florianópolis)

Chip **rota CWB→FLN** no cabeçalho: desenha o corredor (BR-376 + BR-101), mantém só as
câmeras a até 25 km do traçado (74 das 136) e ordena a lista por **km a partir de
Curitiba** — km 13 (saída de Curitiba), 123 (Joinville), 194 (BR-101 em Itajaí), 216
(Itapema). O traçado é aproximado por waypoints; o que vale é a ordenação e o filtro.
`scripts/record_route_demo.py` grava a demo de rota (9:16 e 16:9, com legendas
queimadas nos tempos reais de cada passo).

## O que este projeto é — e o que não é

Projeto **comunitário**. Não compete com Google, Waze, nem com as redes de câmera que
ele inventaria: o dado é delas. O que falta — e é o que ninguém faz — é **dizer quais
fontes estão no ar agora, de quem são, e o que existe sem ninguém mostrar**.

- **Não é vigilância.** Nenhuma imagem é gravada, nenhum rosto ou placa é indexado,
  nenhum stream é reprocessado pelo nosso servidor. As imagens saem da origem.
- **Não é agregador de SEO.** Cada câmera carrega `source` e `source_url`; quando não
  dá para provar que está no ar, o estado é `externa` e o motivo fica escrito no JSON.
- **É argumento.** O achado publicável é a assimetria e a mentira do status: SC publica
  catálogo com coordenada, SP publica frames crus, o PR não publica nada — e os painéis
  não correspondem ao que servem (DCTV: 89 marcadas online, 78 respondem; CET: a flag
  `ativa` marca 1 de 9 câmeras e 6 estão no ar). Contagens oscilam ±2 entre builds —
  o número vale sempre com o `generated_at` do JSON.
- **É convite.** Prefeitura, portal ou concessionária que quiser entrar: uma URL
  pública por câmera basta. O adaptador já cobre HLS, frames JPEG e YouTube.

```
build.py            # adaptadores + verificador + geocodificação -> data/cameras.json
index.html          # mapa (Leaflet + hls.js) lendo data/cameras.json
serve.sh            # http.server em 127.0.0.1:8777
data/cameras.json   # o produto: inventário com status e coordenada
cache/pdc/          # HTML bruto da rede Portal da Cidade (evita re-raspar)
cache/geo.json      # cache do Nominatim
docs/               # screenshots de verificação + SCHEMA.md
.github/workflows/  # CI: build + deploy no GitHub Pages
```

## Como rodar

```bash
cd cams-br                 # ou o caminho onde você clonou
python3 build.py --uf PR,SC,SP   # ~5 min (mais de 100 verificações HLS)
python3 build.py --uf PR         # só Paraná
python3 build.py --uf SC         # só Santa Catarina
python3 build.py --no-geo        # sem Nominatim
./serve.sh                       # http://127.0.0.1:8777
```

O site publicado fica em **https://leonardobora.github.io/cams-br/** e é regerado pelo
GitHub Actions (`.github/workflows/pages.yml`): **push em `main`** publica exatamente o
`data/` versionado; **schedule** (1×/dia, 09:17 UTC) e **workflow_dispatch** rodam o
`build.py --uf PR,SC,SP`, committam o `data/` atualizado com `[skip ci]` e publicam.
Há uma guarda de sanidade: se o build do runner trouxer menos de 90% das câmeras do
repo (já aconteceu de o catálogo DCTV responder 502 para o runner), o deploy cai nos
dados versionados. Para forçar uma atualização sem esperar o horário:
`gh workflow run pages.yml`.

## Contribua — PRs e forks

O projeto é aberto justamente para ser melhorado por quem está lendo. Código MIT,
dados CC-BY-4.0 com atribuição por fonte (`LICENSE`, `LICENSE-DATA`).

- **Abra uma PR** com: fonte nova (um adaptador em `build.py` + a linha dela na
  tabela de fontes acima), coordenada corrigida, município faltando, ou melhoria de UI.
  Uma fonte por PR, com a URL pública e o resultado medido por
  `python3 scripts/verify_data.py --uf UF`. Detalhes em [`CONTRIBUTING.md`](CONTRIBUTING.md).
- **Abra uma issue** para câmera que não abre, fonte que mudou de endereço, erro de
  coordenada ou ideia de camada nova (rodovia, ônibus, nível de rio).
- **Forke e faça a sua versão.** É o caminho esperado: `python3 build.py --uf SUA_UF`,
  `./serve.sh` e o seu fork no ar pelo seu GitHub Pages. Se o seu fork cobrir outra
  região ou souber mais de SC que este repo, ótimo — o dado é aberto.
- **Regra única:** nada de proxy, restream, gravação ou indexação de rosto/placa, e
  nada de contornar login/token. O resto é conversa na PR.

## Fontes — medido em 14/12/2026

| Fonte | UF | Transporte | Acesso | Resultado |
|---|---|---|---|---|
| **Conexão DCTV** (`painel.conexaodctv.com.br/api/get-cameras.php`) | SC | catálogo JSON público → HLS `stream.conexaodctv.com.br/live/<id>/index.m3u8` | aberto | **78 de 90 no ar** (14/12 17:44 UTC) |
| **Rede Portal da Cidade** (7 municípios PR + 2 SC) | PR/SC | iframe LogicaHost → HLS `videoNN.logicahost.com.br/<acct>/<canal>.stream/playlist.m3u8` | aberto | 22 de 34 |
| Loanda / 3 pontes de Foz / Guaratuba 1 / Umuarama 1 | PR | embed `app.camerite.com` (app Angular, API com token) | **não integrado** | 11 externas, não verificáveis por fora |
| CET-SP `cameras.cetsp.com.br` | SP | frames JPEG `/Cams/<pasta>/<n>.jpg`, ciclo 1040 ms | aberto | **6 de 9 no ar** |
| Canal YouTube (Guaratuba agregado, Afonso Pena/CWB) | PR | YouTube live | embed | 2 de 2 |
| CCR / Motiva RodoNorte (BR-376, PR-151) | PR | SPA, dados por API própria | engenharia reversa | não integrado |
| Arteris Litoral Sul (BR-101/SC) | SC | página "Em tempo real" | a sondar | não integrado |
| EPR Litoral Pioneiro (BR-277 litoral) | PR | — | 404 em `/cameras/` | não existe |
| **DER-PR WebGIS** (`sider.der.pr.gov.br/geoserver`) | PR | **WFS aberto** → ocorrências com rodovia/km/tipo | aberto | **8 ocorrências abertas hoje** |

### Conexão DCTV — a melhor fonte do país até agora

Catálogo público em JSON, **sem auth**, com 95 câmeras e **latitude/longitude
exatas** (mais categoria, parceiro, endereço e thumbnail):

```
GET https://painel.conexaodctv.com.br/api/get-cameras.php
    -> [{id, nome, cidade:"Balneário Camboriú - SC", categoria:"Trânsito",
         parceiro, status:"ONLINE", latitude:"-27.000257", longitude:"-48.636898"}]

player:  https://stream.conexaodctv.com.br/live/<id>
HLS:     https://stream.conexaodctv.com.br/live/<id>/index.m3u8   (fMP4, LL-HLS)
```

Cobertura em SC: Balneário Camboriú 25, Camboriú 10, Itapema 8, Itajaí 7, Ilhota 4,
Laguna 4, Porto Belo 3, Navegantes 3, Imbituba 2, Florianópolis 1, + Blumenau,
Gaspar, Joinville, Pomerode, Chapecó, Tubarão, Correia Pinto, Gov. Celso Ramos.

### A camada que a câmera não vê (DER-PR, WFS)

O WebGIS do DER-PR é um GeoServer com **98 camadas e WFS aberto**. A view certa:

```
https://sider.der.pr.gov.br/geoserver/ows?service=WFS&version=2.0.0
  &request=GetFeature&typeName=derpr:VGEOOCORRENCIA&outputFormat=application/json
```

Campos que importam: `SGRODOVIA` (BR376), `NUKMINI`/`NUKMFIM` (km), `DETIPOOCORRENCIA`
("DER - Obras na Pista", "DC - Desastre Naturais"), `DESITUACAO`, `DECAUSA`, e a
geometria (Point ou LineString — vira centroide para o mapa). `DTTERMINO == null`
significa ocorrência aberta. Isso vai para `data/conditions.json`, e o mapa desenha
como losango laranja, ligado por padrão no chip **ocorrências**.

Medido em 14/12/2026: 8 abertas, incluindo **BR-376 km 249–254 e 349–354 (obras na
pista)** — a estrada que desce para SC.

### A cadeia da rede Portal da Cidade (3 players diferentes)

```
/cameras-ao-vivo                        -> slugs no HTML (sem JS)
/cameras-ao-vivo/<slug>                 -> <iframe src="...">  ← o transporte está aqui
   playerv.logicahost.com.br/.../<canal>.stream/   -> HLS em videoNN.logicahost.com.br
   stream.conexaodctv.com.br/live/<canal>          -> HLS em /index.m3u8 (as de Itapema)
   app.camerite.com/embed/<id>/...                 -> app Angular, API com token
   youtube.com/embed/<id>                          -> live do YouTube
```

O nome do canal no fim da URL do player (`brisadomar1.stream`) é o identificador
real; os tokens base64 no meio decodificam para `video02.logicahost.com.br+N`.

**Deduplicação:** Itapema aparece nas duas fontes. O build compara a URL de HLS e
descarta a duplicata, ficando com o registro do catálogo DCTV (coordenada exata,
categoria, parceiro).

## O que aprendemos medindo

1. **Listado ≠ no ar, e a fonte mente de forma estruturada.** Das 90 câmeras DCTV que
   este projeto usa, o catálogo marca **89 como `ONLINE`** — e **78 respondem** com
   playlist fresca; **11 mentem**. O `status` é do painel, não do stream. A prova é a
   playlist + `PROGRAM-DATE-TIME`.
2. **HLS não é um protocolo, é um contrato por CDN.** A DCTV toca **direto** no
   hls.js (CORS `*`, 1080p, `readyState 4`); o LogicaHost devolve **403** para
   `Origin` local e serve segmento com sessão. Por isso o JSON carrega
   `play.mode` (`hlsjs` | `embed`) e o player respeita. Verificar é uma coisa,
   exibir é outra.
3. **`PROGRAM-DATE-TIME` é o melhor verificador de HLS** — a DCTV manda a hora de
   captura: idade real do frame, sem baixar segmento. Sem ele, HEAD no último `.ts`
   (`video/mp2t`); fMP4 responde **404** a HEAD, então HEAD-sozinho não serve.
4. **A flag do site não é prova (CET).** `ativa:true|false` divergiu nas duas
   direções do `Last-Modified`. Frame parado é o modo de falha normal: das 9 câmeras
   da CET, 6 ficaram 4–5 dias sem atualizar (uma com 4,7 anos).
5. **`videoId` fixo apodrece.** O ID que o agregador usava para o aeroporto hoje
   resolve para "POUSO DE EMERGÊNCIA (PAN PAN) DO AVIANCA CARGO". A chave durável é
   o **canal** (`/channel/<id>/live`), resolvido pela frequência de `"videoId"` e
   reconfirmado por `"isLiveNow":true`.
6. **Título de câmera vem com o município embutido** ("… em Guaratuba") e nome de
   comércio. Consultar o Nominatim assim devolve nada: limpar o sufixo e cair para
   o primeiro termo antes do `-`. Sem isso, tudo vira "centro da cidade".
7. **CARTO virou pago** (`API KEY REQUIRED` no próprio PNG). OSM cru funciona; em
   produção, tiles próprios.
8. **PR não tem feed de câmera de operador; SC tem um catálogo.** A CET-SP publica
   frames, o DER-PR publica ocorrências, as concessionárias escondem vídeo em SPA —
   e a Conexão DCTV entrega JSON com coordenada. A assimetria é o achado.

## Limites legais (ler antes de crescer)

- **Embedar ≠ redistribuir.** Player do provedor em iframe, frames da CET em `<img>`
  e YouTube via `youtube-nocookie` mantêm a origem servindo o conteúdo. Proxy,
  restream ou gravação mudam a natureza (ToS, direito de imagem, LGPD).
- **LGPD:** câmera pública de via é dado de trânsito, não de pessoa. Não se indexa
  rosto nem placa, nem se guarda frame histórico de pessoa identificável. Várias
  prefeituras (Balneário Camboriú inclusive) operam reconhecimento facial — o que
  não se faz aqui é alimentar esse tipo de índice.
- **Termos de uso:** Nominatim 1 req/s (respeitado); OSM com User-Agent e volume
  baixo; concessionária só depois de ler o ToS.
- **Nada de burlar bloqueio.** Fonte que exige login/token não entra: as câmeras do
  Camerite ficam no inventário como "externas", com o motivo escrito.

## Roadmap

**Santa Catarina (a viagem)**
- **Arteris Litoral Sul** — página "Em tempo real" da BR-101/SC: condição por trecho.
  É o que falta para decidir a hora de descer (a fila de 40 km do verão passado
  aconteceu no trecho dela).
- **Florianópolis**: só 1 de 2 no catálogo DCTV; varrer `maaxcam.com.br` e `bnu.tv`
  (BC/Blumenau) como fontes complementares.
- **Travessia de Navegantes** (ferry Itajaí–Navegantes): tempo de fila.

**Paraná — o que falta para o verão**
- **Travessia de Guaratuba (ferry boat)**: fila/tempo de espera é o dado que o
  veraneio inteiro quer e ninguém publica por API. Começar pela câmera da travessia.
- ~~DER-PR WebGIS: ocorrências como camada~~ — **feito** (WFS + `data/conditions.json`).
  Falta cruzar ocorrência com a câmera mais próxima do trecho.
- **CCR/Motiva RodoNorte**: achar o endpoint do player (BR-376/PR-151).
- Camadas sem vídeo: SIMEPAR (chuva/radar), ANA (nível de rio), URBS/GTFS (ônibus
  de Curitiba), Copel (interrupção).

**São Paulo**
- CET-SP: descobrir se existe conjunto maior que as 9 da página pública.
- **SPTrans Olho Vivo** (API oficial, token gratuito): ~15 mil ônibus com GPS a
  cada 30 s. Muda a natureza do projeto de "mapa de câmera" para monitoramento.
- ARTESP e concessionárias (CCR, Ecovias, Arteris, Tebe); Praia Grande e Santos.

**Arquitetura**
- Cron de 10 min gerando `data/status.json` + histórico: separa "fonte morta" de
  "fonte instável" — a contagem de segmentos caindo (7 → 2 → 1) é o sinal.
- UI: agrupar por operador/categoria, mapa de calor de disponibilidade.

## Procedência

Coordenadas: `catalogo` quando a fonte publica lat/lon (DCTV, 90 câmeras), POI do
Nominatim quando geocodificado, centroide da cidade + deslocamento determinístico
como último recurso. A precisão está no próprio JSON, campo `geo_precision`. Nada
aqui é levantamento de campo. Nomes de câmera são do operador e podem desatualizar:
se o enquadramento mudou, o nome continua mentindo.
