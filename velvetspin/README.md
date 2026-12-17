# VelvetSpin Scraper — odds de futebol pré-jogo (velvetspin.fun)

Scraper em Python que extrai as **odds de futebol pré-jogo** da
`https://velvetspin.fun/sports` e permite **escolher quais mercados** você quer
(menu numérico no terminal ou argumentos de CLI). A saída padrão é um **CSV**
com data/hora do jogo, times e as odds dos mercados pedidos.

Aqui **não é preciso navegador**: a VelvetSpin (plataforma Kora/Evox, mesmo
backend Altenar do 99play) expõe um feed nativo público
(`/sports-native-api/api/v2/...`) sem login, sem Turnstile e sem `X-Passe`.
Tudo é feito com HTTP puro (`httpx`).

## Início rápido

```bash
cd velvetspin
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# abre o menu numérico de mercados e gera out/odds.csv
python3 -m velvetspin_scraper
```

No menu, digite os números dos mercados (ex.: `1,6,9-12`), `t` para todos,
`g` para escolher por grupos/presets, ou apenas `Enter` para `principais`.
Sem menu:

```bash
python3 -m velvetspin_scraper --markets principais --max-events 3 -o out/teste.csv
python3 -m velvetspin_scraper --markets 1x2,total-gols,ambas-marcam
python3 -m velvetspin_scraper --markets "Casa - Total de Gols,tipo:29"
```

Já existe um exemplo de saída gerado em `out/odds.csv` / `out/odds.json` (não
versionados), produzido com `--markets principais`.

## Como funciona

O frontend da VelvetSpin é um Next.js da plataforma Kora/Evox que usa o **feed
nativo Altenar** servido no próprio domínio (o mesmo caminho que aparece no
F12 → Network). A configuração pública da casa
(`GET https://api.koraigaming.com/api/site-config` com `Origin: https://velvetspin.fun`)
informa `altenar: {provider: "altenar", placement: "main", integration: "apuesterapido4", sports_path: "/sports"}`,
e a página `/sports` consome `/sports-native-api/api/v2/...`:

| Função | Endpoint | Observação |
| --- | --- | --- |
| Lista de esportes | `GET /sports-native-api/api/v2/menu/sports` | ex.: `66 = Futebol` |
| Lista de eventos | `GET /sports-native-api/api/v2/events?sportId=66&pageSize=40&page=N` | paginado; vem com mercados compactos; inclui ao vivo (`live: true`) |
| Detalhe do evento | `GET /sports-native-api/api/v2/events/{id}` | todos os mercados, grupos e odds |

- A lista de futebol tem **16 páginas de 40** e retorna ~620 eventos; os que vêm
  com `live: true` (ou que já estão ao vivo no detalhe) são ignorados, sobrando
  ~600 jogos pré-jogo.
- O detalhe traz `event` (times, `startDate`, `championship`, `category`,
  `markets`), `groups` (grupos de mercado com `marketIds`), `marketInfo`,
  `superOdds` e `betBuilderMarkets`.
- Cada mercado tem `id`, `typeId` (tipo estável do provedor, ex.: `1` = vencedor
  do encontro, `18` = total de gols, `29` = ambas marcam), `name` e `odds`
  (`id`, `label`, `price`, `status`).
- Uma odd é considerada **aberta** seguindo a mesma regra do site:
  `status == 0`, `price > 1` e `id > 0`. Odds fechadas ficam no JSON com
  `open: false`; o CSV traz **apenas** as abertas.
- Os grupos da API podem repetir o mesmo mercado (ex.: `Total de gols` aparece
  em `Principal`, `Gols`, `Insights` e `Criar Aposta`). O mercado é mantido uma
  vez só, com todos os grupos em `groups` e um grupo principal de exibição em
  `group` (o mais específico: `Gols`).

### O `503 FEED_UNAVAILABLE` (e os retries)

O detalhe do evento às vezes responde
`503 {"message": "Dados temporariamente indisponíveis", "data": {"code": "FEED_UNAVAILABLE"}}`
com `Retry-After: 10`. Na validação da VelvetSpin, 11 de 601 detalhes (~2%)
falharam na primeira rodada e resolveram na segunda; no 99play (mesmo backend)
já chegou a ~20% na primeira tentativa. Erros temporários costumam funcionar
depois de 1–3 novas tentativas.

O scraper não usa navegador para isso; ele apenas:

1. busca todos os detalhes com concorrência limitada (padrão `4`) e jitter;
2. junta os que falharam com erro temporário (`503`, `429`, `5xx`, rede) e
   espera o `Retry-After` (ou ~10s) antes da próxima rodada;
3. repete por até `--max-rounds` rodadas (padrão `5`) **sem refazer** os jogos
   que já deram certo;
4. se algum detalhe continuar indisponível, usa os mercados compactos que vêm
   na lista (`detail: "summary"`) e registra a falha em `summary.failures`;
   `404`/erros permanentes não têm fallback e contam em
   `prematch_events_skipped_missing`.

Na coleta de validação da VelvetSpin: **601/601 detalhes completos, 0 falhas,
~2min31s** com concorrência 4 (rodada 1: 590/601; os 11 restantes resolveram
após 10s de `Retry-After`; o tempo varia conforme a taxa de `503` do momento).

## Escolher os mercados

Sem `--markets`, em terminal interativo, aparece o **menu de presets/grupos**
(os presets vêm primeiro; `d` abre o catálogo numerado de mercados — o catálogo
embutido tem 261 tipos; tipos novos vistos em execuções anteriores são
aprendidos no perfil):

```text
Grupos/presets disponiveis:
   1) Principais — 1X2, Total de gols, Ambas marcam, Handicap, Handicap europeu, Chance dupla e Empate devolve aposta
   ...
  10) Escanteios — Todos os mercados de escanteios (total, handicap, por equipe, 1º/2º tempo, primeiro/ultimo)
   ...
  24) Todos os mercados — Sem filtro: extrai todas as odds abertas de todos os mercados
   0) Todos os mercados
   d) catalogo numerado (nomes exatos)
  Enter = Principais | q = sair
  Dica: o id do preset vale em todos os sites (ex.: escanteios)
Grupos> escanteios
```

No prompt de presets você pode digitar:

- número(s) do preset, separados por vírgula/espaço: `1,10`
- o **id** do preset: `escanteios`, `total-gols` — o mesmo id vale nos quatro sites
- `d` (ou `c`/`catalogo`) → abre o **catálogo numerado** de mercados
- `t` ou `0` → todos os mercados; `Enter` → `principais`; `q` → sai sem coletar

No catálogo numerado (`d`):

```text
==================== MERCADOS VELVETSPIN DISPONIVEIS (261) ====================
Digite os numeros dos mercados que quer extrair (ex.: 1,5,7-12)
Enter = principais | t = todos | g = escolher por grupos/presets | q = sair

-- Principal --
   1) Ambas equipes marcam
   2) Chance dupla
   3) Empate devolve aposta
   4) Intervalo/final do jogo
   5) Método da vitória [tipo 5]
   6) Método da vitória [tipo 11273]
   7) Para qualificar
   8) Qual equipe vai marcar
   9) Resultado Correto
  10) Vencedor do encontro

-- Gols --
  11) 1º tempo - multi-gols
  ...
Selecao> 1,10-12
```

- números separados por vírgula/espaço: `1,6,10`
- faixas: `7-12` (pode misturar: `1,6,9-12`)
- `g` → volta para o menu de **grupos/presets**
- `t` ou `0` → todos os mercados; `Enter` → `principais`; `q` → sai sem coletar
- ids de preset (ex.: `resultado, escanteios`) também são aceitos

Cada número do catálogo aponta para um **`typeId`** (ex.: `tipo:18` = todos os
mercados de Total de gols, com todas as linhas). Por isso a seleção é estável
mesmo quando o nome do mercado inclui o nome do time (ex.: `Casa - Total de
Gols` / `Fora - Total de Gols`, `1º tempo - Casa total`). Os números seguem o
catálogo (agrupado e ordenado por nome); para automação prefira `--markets`.
O catálogo aprendido fica em `<profile_dir>/market_catalog.json`.

Também funciona por argumentos (sem menu):

```bash
python3 -m velvetspin_scraper --markets principais
python3 -m velvetspin_scraper --markets 1x2,ambas-marcam,total-gols -o out/mercados.csv
python3 -m velvetspin_scraper --markets resultado,escanteios,cartoes
python3 -m velvetspin_scraper --markets "Vencedor do encontro,Total de gols"
python3 -m velvetspin_scraper --markets "Casa - Total de Gols,tipo:29"   # rótulo do catálogo + typeId
python3 -m velvetspin_scraper --markets "*escanteio*"                    # glob no nome do mercado
python3 -m velvetspin_scraper --markets "*faltas*,*cartoes*"             # globs combinados
python3 -m velvetspin_scraper --all-markets                              # tudo (equivale a --markets todos)
python3 -m velvetspin_scraper --list-markets                             # lista os presets e sai
```

`--markets` aceita:

- **presets** (tabela abaixo, por id ou alias)
- **nomes/rotulos do catálogo** (sem diferenciar maiúsculas/acentos): se o
  rótulo existir no catálogo, vira o `typeId` correspondente; senão é tratado
  como nome exato do mercado
- **typeIds** no formato `tipo:18` (ou `type:18`, `typeid:18`)
- **globs** com `*`, `?` sobre o nome do mercado (ex.: `*escanteio*`,
  `*total de gols*`)

Eventos que não têm nenhum mercado selecionado são descartados e contados em
`summary.prematch_events_dropped_no_selected_market`.

Presets disponíveis (`--list-markets` mostra a descrição completa):

| id | O que pega |
| --- | --- |
| `principais` | Vencedor do encontro, Total de gols, Ambas equipes marcam, Handicap, Handicap Europeu 1x2, Chance dupla, Empate devolve aposta |
| `grupo-principal` | Todos os mercados do grupo `Principal` da página do jogo |
| `resultado` | 1X2, dupla chance, empate anula, handicap (asiático/europeu) e variantes de 1º/2º tempo |
| `1x2` | Vencedor do encontro + `1º tempo - 1x2` + `2º tempo - 1x2` |
| `dupla-chance` | Chance dupla (tempo normal, 1º e 2º tempo) |
| `empate-anula` | Empate devolve aposta (tempo normal, 1º e 2º tempo) |
| `handicap` | Handicap asiático e europeu de gols (tempo normal, 1º/2º tempo) |
| `total-gols` | Total de gols (jogo, por equipe, 1º/2º tempo, gols exatos, multi-gols, ambos os tempos) |
| `ambas-marcam` | Ambas equipes marcam (tempo normal, 1º e 2º tempo e variantes) |
| `escanteios` | Todos os mercados de escanteios (total, handicap, por equipe, tempos, primeiro/último) |
| `cartoes` | Todos os mercados de cartões (total, handicap, 1x2, por equipe, 1º tempo, exatos) |
| `jogadores` | Mercados de jogador (marcador, 2+ gols, chutes, assistências, cartão, faltas etc.) |
| `estatisticas` | Faltas, impedimentos, chutes, chutes a gol e 1x2 dessas estatísticas |
| `primeiro-tempo` | Todos os mercados de 1º tempo (grupo `1° tempo` + nomes com `1º tempo`) |
| `segundo-tempo` | Todos os mercados de 2º tempo (grupo `2° tempo` + nomes com `2º tempo`) |
| `team-specials` | Grupo `Team Specials` (mercados por equipe) |
| `asiaticos` | Grupo `Mercados Asiáticos` |
| `combo` | Grupo `Combo` (1x2 e total, intervalo/final, combos de linhas etc.) |
| `extra` | Grupo `Extra` (alcance de gols, primeiro tipo de gol, pênalti, gol contra, multiresultados etc.) |
| `insights` | Grupo `Insights` |
| `flash` | Grupo `Flash` (mercados rápidos de curiosidades da partida) |
| `criar-aposta` | Grupo `Criar Aposta` (mercados do Bet Builder) |
| `placar` | Placar exato/resultado correto, gols exatos, multi-gols, alcance de gols, intervalo/final |
| `todos` | Sem filtro (todas as odds abertas) |

Sem terminal interativo (cron/pipe) e sem `--markets`/`--all-markets`, o
scraper usa `todos` para não travar; use `--no-menu` para nunca perguntar.

## Uso

```bash
# pré-jogo, menu numérico de mercados → out/odds.csv
python3 -m velvetspin_scraper

# sem menu: mercados por argumento
python3 -m velvetspin_scraper --markets principais,escanteios

# teste rápido (3 jogos)
python3 -m velvetspin_scraper --markets principais --max-events 3 -o out/teste.csv

# horários em UTC e JSON estruturado opcional
python3 -m velvetspin_scraper --markets principais --tz UTC --json out/odds.json

# mais rodadas de retry para 503 e concorrência menor
python3 -m velvetspin_scraper --markets principais --max-rounds 6 --concurrency 3
```

Principais opções (`python3 -m velvetspin_scraper -h`):

| Opção | Padrão | Descrição |
| --- | --- | --- |
| `-o, --output` | `out/odds.csv` | arquivo **CSV** de saída |
| `--json PATH` | — | grava também o JSON estruturado (opcional) |
| `--tz` | `local` | fuso de `event_date`/`event_time`: `local`, `UTC` ou IANA (ex.: `America/Sao_Paulo`) |
| `-m, --markets` | menu | presets, nomes/rotulos, `tipo:N` ou globs (repetível; aceita vírgula) |
| `--all-markets` | — | todos os mercados (equivale a `--markets todos`) |
| `--list-markets` | — | lista presets e sai |
| `--no-menu` | — | nunca abrir menu interativo |
| `--sport-id` | `66` | id do esporte na API (`66` = Futebol) |
| `--concurrency` | `4` | requisições de detalhe simultâneas |
| `--max-events` | — | limita a quantidade de eventos (testes) |
| `--timeout` | `30` | timeout HTTP em segundos |
| `--max-rounds` | `5` | rodadas de tentativa para detalhes com `503` |
| `--page-size` | `40` | eventos por página na lista (a API aceita até 40) |
| `--profile-dir` | `.velvetspin-profile` | pasta do catálogo aprendido de mercados |
| `--pretty` | — | indenta o JSON opcional (`--json`) |
| `-v, --verbose` | — | logs detalhados |

## Saída (CSV)

A saída padrão é `out/odds.csv`: **uma linha por odd aberta** dos mercados que
você pediu (odds fechadas/travadas não entram no CSV). Exemplo:

```csv
event_date,event_time,starts_at,home_team,away_team,league,category,market,group,selection,odd,type_id,market_id,odd_id,event_id,source,detail,captured_at
2026-12-16,20:30,2026-12-16T23:30:00Z,Palmeiras SP (F),Ferroviária (F),"Paulista, Women",Brasil,Vencedor do encontro,Principal,Palmeiras SP (F),1.75,1,1889704812,4983186273,18709328,prematch,full,2026-12-16T20:52:52.720Z
2026-12-16,20:30,2026-12-16T23:30:00Z,Palmeiras SP (F),Ferroviária (F),"Paulista, Women",Brasil,Vencedor do encontro,Principal,Empate,3.25,1,1889704812,4983186274,18709328,prematch,full,2026-12-16T20:52:52.720Z
2026-12-16,20:30,2026-12-16T23:30:00Z,Palmeiras SP (F),Ferroviária (F),"Paulista, Women",Brasil,Vencedor do encontro,Principal,Ferroviária (F),4.3334,1,1889704812,4983186275,18709328,prematch,full,2026-12-16T20:52:52.720Z
```

Colunas:

| Coluna | Conteúdo |
| --- | --- |
| `event_date`, `event_time` | **dia (`YYYY-MM-DD`) e horário (`HH:MM`) do jogo** no fuso de `--tz` (padrão: fuso local da máquina) |
| `starts_at` | início do jogo em UTC (ISO 8601, como vem da API) |
| `home_team`, `away_team`, `league`, `category` | mandante, visitante, liga/campeonato e país/região |
| `market` | nome do mercado (ex.: `Vencedor do encontro`, `Total de gols`, `Casa - Total de Gols`) |
| `group` | grupo de exibição do mercado (ex.: `Principal`, `Gols`, `Escanteios`, `1º tempo`) |
| `selection` | seleção (ex.: `Sporting CP`, `Empate`, `Mais de 2,5`, `Sim`) |
| `odd` | odd decimal |
| `type_id`, `market_id`, `odd_id`, `event_id` | ids da API (tipo do mercado, mercado, odd e evento) |
| `source`, `detail`, `captured_at` | origem (`prematch`), profundidade (`full`/`summary`) e instante da coleta |

Observações:

- `detail=full` = detalhe completo via `/events/{id}`; `summary` = fallback
  compacto da lista quando o detalhe ficou indisponível após os retries.
- Contadores e `failures` ficam no log e no JSON opcional
  (`--json PATH`), que mantém a estrutura aninhada (`prematch` com `markets` e
  `selections`, `summary`, `source`).

## Testes

```bash
python3 -m unittest discover -s tests -v
```

## Limites e uso responsável

- O scraper acessa apenas endpoints públicos (sem login). Ainda assim, respeite
  os termos de uso do site e a legislação aplicável; use com moderação.
- A coleta completa faz ~600 requisições de detalhe (mais 16 da lista). O padrão
  é concorrência 4, com jitter e backoff/Retry-After para `503`/`429`/`5xx`.
  Não aumente a concorrência sem necessidade.
- O `503 FEED_UNAVAILABLE` é intermitente; o tempo total varia (a validação da
  VelvetSpin levou ~2min31s). Aumentar `--max-rounds` reduz o risco de cair no
  fallback resumido.
- Escopo: sportsbook de futebol pré-jogo (jogos com `live: true` são
  ignorados). Outros esportes podem ser coletados com `--sport-id`, mas os
  presets de mercados são focados em futebol.
- Exchange, cassino, predict e apostas ao vivo não são coletados.
