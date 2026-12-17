# Betazo Scraper — odds de futebol pré-jogo (betazo44.com)

Scraper em Python que extrai as **odds de futebol pré-jogo** da Betazo
(`https://betazo44.com/pt/proximos/esporte/soccer`) e permite **escolher quais
mercados** você quer (menu numérico no terminal ou argumentos de CLI). A saída
padrão é um **CSV** com data/hora do jogo, times, mercado e odd.

**Não usa navegador**: a Betazo roda sobre a plataforma Montara, cuja API de
odds é pública e devolve os eventos já com todos os mercados. Tudo é feito com
HTTP puro (`httpx`), sem login, Turnstile ou token anti-bot.

## Início rápido

```bash
cd betazo
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# abre o menu numérico de mercados e gera out/odds.csv
python3 -m betazo_scraper
```

No menu, digite os números dos mercados (ex.: `1,6,9-12`), `t` para todos,
`g` para escolher por grupos/presets, ou apenas `Enter` para `principais`.
Sem menu:

```bash
python3 -m betazo_scraper --markets principais --max-events 5 -o out/teste.csv
python3 -m betazo_scraper --markets 1x2,total-gols,ambas-marcam
python3 -m betazo_scraper --markets "Resultado Final,Total de Gols — 1º Tempo"
```

Existe uma amostra gerada em `out/odds.csv` / `out/odds.json` (não versionados),
produzida com todos os mercados.

## Como funciona

O site principal (`betazo44.com`) é só a casca: a página `/pt/proximos/esporte/soccer`
carrega um iframe do sportsbook. O endereço sai da configuração pública da casa:

| Função | Endpoint | Observação |
| --- | --- | --- |
| Descobrir o sportsbook | `GET https://betazo44.com/api/site/house?host=betazo44.com` | campo `sportsbookUrl` = `https://betazo44.montaraholding.com` |
| Lista pré-jogo (com mercados) | `GET /api/odds/prematch?sport=7&limit=200&offset=N` | `sport=7` = Futebol; cada evento já vem com `markets` completos |
| Nomes localizados dos mercados | `GET /api/catalog/market-types?lang=pt` | `marketId` → nome em português (ex.: `7` = `Total de Gols`) |
| Nomes dos períodos | `GET /api/catalog/periods?sportId=7&lang=pt` | `0` = tempo regulamentar, `1`/`2` = 1º/2º tempo, `-100` = para se classificar |

O endpoint `/api/odds/prematch` devolve `data.events`, `data.total` e
`data.shown`. O scraper busca a primeira página, calcula os offsets restantes
(`pageSize` padrão 200) e baixa as demais **em paralelo** (concorrência 3).
Na prática são ~3 requisições (~16 MB) para todos os ~524 jogos de futebol
pré-jogo — a coleta completa leva poucos segundos.

Estrutura de cada evento: `id`, `name`, `homeTeam`, `awayTeam`, `sportId`,
`leagueId`, `leagueName`, `leagueTier`, `regionId`, `startTime`, `isLive`,
`isSuspended`, `semMercadoAberto`, `markets[]`. Cada mercado tem
`marketId`, `periodIdentifier`, `name` (inglês do provedor), `type`, `isActive`
e `lines[]` → `selections[]` (`id`, `name`, `odds`, `isActive`, `kind`,
`playerName`, `handicap`, `total`).

- Os mercados vêm separados por **período** (`periodIdentifier`): o mesmo
  `marketId` aparece para tempo regulamentar, 1º tempo e 2º tempo (e `-100` para
  "Para se Classificar"). O scraper mantém cada combinação `(marketId, período)`
  como um mercado próprio (ex.: `Total de Gols — 1º Tempo`).
- O `marketId` é a chave estável do tipo de mercado; o nome exibido é traduzido
  pelo catálogo `market-types` (ex.: `1` → `Resultado Final`, `3` → `Handicap`,
  `11` → `Ambas Marcam`, `383` → `Anytime para marcar`).
- Uma odd é considerada **aberta** quando o evento não está suspenso/ao vivo,
  o mercado e a seleção estão `isActive` e `odds > 1`. Odds `0` (indisponíveis)
  ficam no JSON com `open: false`; o CSV traz **apenas** as abertas.
- O CSV traz uma seleção legível (`selection`) além do nome cru (`selection_raw`):
  `1`/`X`/`2` viram nomes dos times/Empate, `TO(2.5)` vira `Mais de 2.5`,
  `AH1(-0.5)` vira `<mandante> (-0.5)`, `Score (1:0)` vira `1:0`,
  `Player to Score` vira `<jogador> (marca)`, etc.

### Mercados disponíveis hoje

A API expõe 15 tipos de mercado (36 combinações com períodos): Resultado Final
(1X2), Dupla Chance, Handicap, Empate Anula, Vencedor/Para se Classificar,
Handicap Europeu, Total de Gols, Total mandante, Total visitante, Par ou Ímpar,
Ambas Marcam, Placar Exato, 3Way Total, Anytime para marcar e Cartões - Total.
O catálogo embutido em `betazo_scraper/data/market_catalog.json` lista as 36
combinações; combinações novas vistas em execuções futuras são aprendidas em
`<profile_dir>/market_catalog.json`.

O catálogo de `market-types` também tem **23 tipos de escanteio** (`corners` /
`asian_corners`, ex.: `Total - Escanteios`, `Handicap - Escanteios`,
`Escanteios`), e o preset `escanteios` cobre todos eles. Porém a lista pré-jogo
(`/api/odds/prematch`) só devolve escanteios em **3 de 566 jogos**, e só o
`marketId 22` (Handicap), sem `Total`. Por isso o orquestrador **pula a Betazo**
quando o pedido é `escanteios` — para escanteios de verdade use
`--markets escanteios --sites finta,99play,velvetspin`.

## Escolher os mercados

Sem `--markets`, em terminal interativo, aparece o **menu de presets/grupos**
(os presets vêm primeiro; `d` abre o catálogo numerado de mercados):

```text
Grupos/presets disponiveis:
   1) Principais — Tempo regulamentar: Resultado Final, Dupla Chance, Empate Anula, Handicap, Handicap Europeu, Total de Gols e Ambas Marcam
   ...
   8) Ambas Marcam (BTTS) — Ambas Marcam / Both to score (tempo regulamentar, 1º e 2º tempo)
   9) Escanteios — Total, handicap, por equipe, exatos, primeiro/ultimo e 1x2 de escanteios (a lista pre-jogo so expoe estes mercados em poucos jogos)
  10) Par ou Impar — Par ou Impar (tempo regulamentar, 1º e 2º tempo)
   ...
  18) Todos os mercados — Sem filtro: extrai todas as odds abertas de todos os mercados e periodos
   0) Todos os mercados
   d) catalogo numerado (nomes exatos)
  Enter = Principais | q = sair
  Dica: o id do preset vale em todos os sites (ex.: escanteios)
Grupos> escanteios
```

No prompt de presets você pode digitar:

- número(s) do preset, separados por vírgula/espaço: `1,8`
- o **id** do preset: `escanteios`, `total-gols` — o mesmo id vale nos quatro sites
- `d` (ou `c`/`catalogo`) → abre o **catálogo numerado** de mercados
- `t` ou `0` → todos os mercados; `Enter` → `principais`; `q` → sai sem coletar

No catálogo numerado (`d`) você digita números e faixas (`1,16-18`), `g` volta
para os presets, `t`/`0`/`Enter`/`q` como acima, e ids de preset também são
aceitos. Cada número aponta para `mid:<marketId>:<periodo>` (ex.: `mid:7:1` =
Total de Gols no 1º tempo).

Para automação prefira `--markets`.

Também funciona por argumentos (sem menu):

```bash
python3 -m betazo_scraper --markets principais
python3 -m betazo_scraper --markets 1x2,ambas-marcam,total-gols
python3 -m betazo_scraper --markets "Resultado Final,Total de Gols — 1º Tempo"
python3 -m betazo_scraper --markets mid:7:1                 # Total de Gols no 1º tempo
python3 -m betazo_scraper --markets mid:7                   # Total de Gols (todos os períodos)
python3 -m betazo_scraper --markets "*1o tempo*"            # glob (nomes/rótulos/períodos)
python3 -m betazo_scraper --markets "Placar Exato,Handicap Europeu"
python3 -m betazo_scraper --all-markets                     # tudo (equivale a --markets todos)
python3 -m betazo_scraper --list-markets                    # lista os presets e sai
```

`--markets` aceita:

- **presets** (tabela abaixo, por id ou alias)
- **rótulos do catálogo** (ex.: `Resultado Final — 1º Tempo`, sem diferenciar
  maiúsculas/acentos) → resolve para `mid` + período exato
- **nomes localizados ou crus** (ex.: `Total de Gols`, `Total`, `1X2`) → resolve
  para o `marketId` em todos os períodos
- **`mid:<id>`** (todos os períodos) ou **`mid:<id>:<periodo>`** (ex.: `mid:7:1`,
  `mid:5:-100`)
- **globs** com `*`, `?` sobre nome localizado, nome cru ou rótulo

Eventos sem nenhum mercado selecionado são descartados e contados em
`summary.prematch_events_dropped_no_selected_market`.

Presets disponíveis (`--list-markets` mostra a descrição completa):

| id | O que pega |
| --- | --- |
| `principais` | Tempo regulamentar: Resultado Final, Dupla Chance, Empate Anula, Handicap, Handicap Europeu, Total de Gols e Ambas Marcam |
| `resultado` | Resultado Final, Dupla Chance, Empate Anula, Handicap, Handicap Europeu e Para se Classificar (todos os períodos) |
| `1x2` | Resultado Final (tempo regulamentar, 1º e 2º tempo) |
| `dupla-chance` | Dupla Chance (todos os períodos) |
| `empate-anula` | Empate Anula / Draw no bet (todos os períodos) |
| `handicap` | Handicap + Handicap Europeu (todos os períodos) |
| `total-gols` | Total de Gols, Total mandante, Total visitante e 3Way Total |
| `ambas-marcam` | Ambas Marcam / Both to score (todos os períodos) |
| `escanteios` | Total, handicap, por equipe, exatos, primeiro/último e 1x2 de escanteios (alias `corners`) |
| `par-impar` | Par ou Ímpar (todos os períodos) |
| `placar` | Placar Exato / Correct Score (todos os períodos) |
| `jogadores` | Anytime para marcar / Player to Score |
| `cartoes` | Cartões - Total |
| `para-classificar` | Vencedor — Para se Classificar (Moneyline, período `-100`) |
| `tempo-regulamentar` | Todos os mercados do período 0 |
| `primeiro-tempo` | Todos os mercados do período 1 (1º tempo) |
| `segundo-tempo` | Todos os mercados do período 2 (2º tempo) |
| `todos` | Sem filtro (todas as odds abertas de todos os mercados/períodos) |

Sem terminal interativo (cron/pipe) e sem `--markets`/`--all-markets`, o
scraper usa `todos` para não travar; use `--no-menu` para nunca perguntar.

## Uso

```bash
# pré-jogo, menu numérico de mercados → out/odds.csv
python3 -m betazo_scraper

# sem menu: mercados por argumento
python3 -m betazo_scraper --markets principais,placar

# teste rápido (5 jogos)
python3 -m betazo_scraper --markets principais --max-events 5 -o out/teste.csv

# horários em UTC e JSON estruturado opcional
python3 -m betazo_scraper --markets principais --tz UTC --json out/odds.json
```

Principais opções (`python3 -m betazo_scraper -h`):

| Opção | Padrão | Descrição |
| --- | --- | --- |
| `-o, --output` | `out/odds.csv` | arquivo **CSV** de saída |
| `--json PATH` | — | grava também o JSON estruturado (opcional) |
| `--tz` | `local` | fuso de `event_date`/`event_time`: `local`, `UTC` ou IANA (ex.: `America/Sao_Paulo`) |
| `-m, --markets` | menu | presets, rótulos/nomes, `mid:<id>[:<periodo>]` ou globs |
| `--all-markets` | — | todos os mercados (equivale a `--markets todos`) |
| `--list-markets` | — | lista presets e sai |
| `--no-menu` | — | nunca abrir menu interativo |
| `--base-url` | `https://betazo44.montaraholding.com` | host do sportsbook (vem do `sportsbookUrl` da casa) |
| `--sport-id` | `7` | id do esporte na API (`7` = Futebol) |
| `--concurrency` | `3` | páginas baixadas em paralelo |
| `--page-size` | `200` | eventos por página (a API aceita até 500) |
| `--max-events` | — | limita a quantidade de eventos (testes) |
| `--timeout` | `60` | timeout HTTP em segundos |
| `--profile-dir` | `.betazo-profile` | pasta do catálogo aprendido de mercados |
| `--pretty` | — | indenta o JSON opcional (`--json`) |
| `-v, --verbose` | — | logs detalhados |

## Saída (CSV)

A saída padrão é `out/odds.csv`: **uma linha por odd aberta** dos mercados que
você pediu. Exemplo:

```csv
event_date,event_time,starts_at,home_team,away_team,league,market_category,market,period,period_name,selection,selection_raw,kind,line,odd,market_id,selection_id,event_id,source,detail,captured_at
2026-12-16,21:30,2026-12-17T00:30:00.000Z,Atletico Bucaramanga,Independiente Santa Fe,Colombia. Primera A,Resultado (1x2),Resultado Final,0,Tempo Regulamentar,Atletico Bucaramanga,1,home,,2.2013812,1,11-0-0-0-0,413436646,prematch,full,2026-12-16T20:49:20.951Z
2026-12-16,21:30,2026-12-17T00:30:00.000Z,Atletico Bucaramanga,Independiente Santa Fe,Colombia. Primera A,Resultado (1x2),Resultado Final,0,Tempo Regulamentar,Empate,X,draw,,3.2773926,1,12-0-0-0-0,413436646,prematch,full,2026-12-16T20:49:20.951Z
2026-12-16,21:30,2026-12-17T00:30:00.000Z,Atletico Bucaramanga,Independiente Santa Fe,Colombia. Primera A,Resultado (1x2),Resultado Final,0,Tempo Regulamentar,Independiente Santa Fe,2,away,,3.3464942,1,13-0-0-0-0,413436646,prematch,full,2026-12-16T20:49:20.951Z
```

Colunas:

| Coluna | Conteúdo |
| --- | --- |
| `event_date`, `event_time` | **dia (`YYYY-MM-DD`) e horário (`HH:MM`) do jogo** no fuso de `--tz` (padrão: fuso local da máquina) |
| `starts_at` | início do jogo em UTC (ISO 8601, como vem da API) |
| `home_team`, `away_team`, `league` | mandante, visitante e liga |
| `market_category` | grupo do mercado (ex.: `Resultado (1x2)`, `Total de Gols`, `Placar Exato`) |
| `market` | nome localizado do mercado (ex.: `Resultado Final`, `Total de Gols`) |
| `period`, `period_name` | período (`0`/`1`/`2`/`-100`) e nome em PT (`Tempo Regulamentar`, `1º Tempo`, `2º Tempo`, `Para se Classificar`) |
| `selection` | seleção legível (ex.: nome do time, `Mais de 2.5`, `Sim`, `1:0`, `<jogador> (marca)`) |
| `selection_raw`, `kind` | nome cru e `kind` originais da API (ex.: `TO(2.5)`, `over`) |
| `line` | linha do mercado quando existe (ex.: `2.5`, `-0.5`) |
| `odd` | odd decimal |
| `market_id`, `selection_id`, `event_id` | ids da API |
| `source`, `detail`, `captured_at` | origem (`prematch`), profundidade (`full`) e instante da coleta |

No JSON opcional (`--json PATH`) ficam também `summary` (contadores de jogos,
mercados, odds abertas/fechadas, descartados) e `source` (URL, páginas,
mercados selecionados).

## Testes

```bash
python3 -m unittest discover -s tests -v
```

## Limites e uso responsável

- O scraper acessa apenas endpoints públicos (sem login). Ainda assim, respeite
  os termos de uso do site e a legislação aplicável; use com moderação.
- A coleta completa faz ~3 requisições grandes (~16 MB) para ~524 jogos; o tempo
  varia com a quantidade de eventos no momento (validação: 524 jogos, 12.125
  mercados, **55.328 odds abertas**, 0 falhas, ~2,8s).
- O número de jogos e os mercados disponíveis mudam ao longo do dia (jogos
  começam e saem da lista pré-jogo; eventos novos entram). O catálogo de
  combinações `(marketId, período)` é aprendido automaticamente.
- Escopo: sportsbook de futebol pré-jogo. Outros esportes podem ser coletados
  com `--sport-id`, mas presets e catálogo embutido são focados em futebol.
- Sem browser/anti-bot: se a Montara mudar a API ou o host do iframe, use
  `--base-url` e confira `sportsbookUrl` em
  `https://betazo44.com/api/site/house?host=betazo44.com`.
