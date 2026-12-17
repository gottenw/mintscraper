# Finta Scraper — odds de futebol (finta.win)

Scraper em Python que extrai as **odds de futebol pré-jogo** da Finta e permite
**escolher quais mercados** você quer (menu interativo no terminal ou argumentos
de CLI). O foco é usar HTTP puro: o navegador só é aberto quando realmente
necessário, fica oculto e é reaproveitado via cache de token.

## Início rápido

```bash
cd finta
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# abre o menu numérico de mercados e gera out/odds.csv
python3 -m finta_scraper
```

No menu, digite os números dos mercados (ex.: `1,6,9-12`), `t` para todos,
`g` para escolher por grupos/presets, ou apenas `Enter` para `principais`.
O resultado fica em `out/odds.csv`. Sem menu:

```bash
python3 -m finta_scraper --markets principais --max-events 3 -o out/teste.csv
python3 -m finta_scraper --markets 1x2,total-gols,ambas-marcam
python3 -m finta_scraper --no-browser --markets principais   # sem abrir navegador
```

Já existe um exemplo de saída gerado em `out/odds.csv` (arquivo não versionado).

## Como funciona

O site é uma SPA e toda a grade vem de uma API pública em `https://finta.win/rs`
(o mesmo caminho que aparece no F12 → Network):

| Função | Endpoint | Observação |
| --- | --- | --- |
| Grade/pré-jogo (resumo) | `GET /rs/finta/public/lobby?hours=360` | público, cacheado; 1X2 + mercados compactos |
| Detalhe do jogo (todos os mercados) | `GET /rs/finta/public/match/{id}` | exige `X-Passe` |
| Token anti-bot | `GET /rs/finta/public/passe` | exige `X-Captcha` (Cloudflare Turnstile) |
| Ao vivo (opcional, `--live`) | `GET /rs/finta/public/live/stream` | SSE público (`snap`, `ev`, `rm`, `hb`) |
| Extras do ao vivo (opcional) | `GET /rs/finta/public/live/extra/{id}` | exige `X-Passe` |

### O anti-bot (e como minimizamos o navegador)

O detalhe do jogo responde `403 {"reason_code": "passe"}` até o cliente enviar
`X-Passe`. O token é emitido por `/rs/finta/public/passe`, que valida um token do
**Cloudflare Turnstile** (ação `passe`).

O scraper **não forja tokens nem usa serviço de resolução de CAPTCHA**. Quando
precisa de um token, abre um Chrome real via Playwright
(`finta_scraper/browser.py`), navega até uma página de jogo e deixa o **próprio
JavaScript do site** executar o Turnstile e gravar o token em `localStorage`
(`rs_passe`). O `X-Passe` é vinculado ao `X-Device`, então o cliente HTTP usa o
mesmo `rs_dev` do navegador.

Para **evitar abrir o navegador ao máximo**:

1. O token é salvo em `<profile_dir>/passe_cache.json` (permissão 600) e
   reutilizado enquanto estiver válido — em execuções seguintes com token válido
   o Chrome **não é aberto** (`X-Passe carregado do cache local; navegador nao sera aberto`).
2. Quando precisa abrir, o Chrome roda **oculto** (fora da tela) por padrão;
   use `--show-browser` se quiser ver a janela (ou `--headless`, que o Turnstile
   costuma bloquear).
3. O servidor aceita ~128 requisições por token. Ao receber `403 passe`, o
   cliente limpa o cache, obtém um novo token pelo navegador e continua de onde
   parou (sem refazer os jogos já baixados). O Chrome fica aberto só durante a
   execução e é fechado no final.
4. `--no-browser` não abre navegador nenhum: usa apenas o lobby público
   (1X2 + mercados compactos) e marca `detail: "summary"`. É o modo 100% HTTP.
5. O filtro de mercados é aplicado localmente; o número de requisições de
   detalhe continua sendo ~1 por jogo do lobby (a API não tem filtro por mercado).

> Turnstile costuma bloquear Chrome headless. O padrão é headed quando existe
> `DISPLAY`/`WAYLAND_DISPLAY` (oculto); em servidor use
> `xvfb-run -a python3 -m finta_scraper --markets principais`.

## Instalação

Requisitos: Python 3.11+ e Google Chrome/Chromium instalado.

```bash
cd finta
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# O Chrome do sistema é detectado automaticamente. Se não tiver Chrome:
# playwright install chromium
```

Opcional: instalar como comando (`finta-scraper`):

```bash
pip install -e .
```

## Escolher os mercados

Sem `--markets`, em terminal interativo, aparece o **menu de presets/grupos**
(os presets vêm primeiro; `d` abre o catálogo numerado de mercados — o catálogo
embutido tem 150 nomes; nomes novos vistos em execuções anteriores são
aprendidos e acrescentados ao perfil):

```text
Mercados disponiveis para extracao:
   1) Principais — 1X2, Dupla chance, Empate anula, Handicap (Spread), Total de gols e Ambas marcam (linha principal do jogo)
   ...
   8) Escanteios — Total, handicap e por equipe de escanteios
   ...
  17) Todos os mercados — Sem filtro: extrai todas as odds abertas de todos os mercados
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

No catálogo numerado (`d`):

```text
==================== MERCADOS DISPONIVEIS (150) ====================
Digite os numeros dos mercados que quer extrair (ex.: 1,5,7-12)
Enter = principais | t = todos | g = escolher por grupos/presets | q = sair

-- Resultado e handicap --
   1) 1X2
   2) Double Chance
   3) Draw no bet
   4) Spread

-- Gols --
   5) Both to score
   6) Total
   ...
Selecao> 1,6,9-12
```

- números separados por vírgula/espaço: `1,6,10`
- faixas: `7-12` (pode misturar: `1,6,9-12`)
- `g` → volta para o menu de **grupos/presets**
- `t` ou `0` → todos os mercados; `Enter` → `principais`; `q` → sai sem coletar
- ids de preset (ex.: `resultado, ambas-marcam`) também são aceitos

Os números do catálogo seguem o catálogo (agrupado por família e ordenado por nome);
para automação prefira `--markets` com ids/nomes/globs, que não dependem da
numeração. O catálogo aprendido fica em `<profile_dir>/market_catalog.json`.

Também funciona por argumentos (sem menu):

```bash
python3 -m finta_scraper --markets principais
python3 -m finta_scraper --markets 1x2,ambas-marcam,total-gols -o out/mercados.csv
python3 -m finta_scraper --markets resultado,handicap,escanteios
python3 -m finta_scraper --markets "Extra: *"           # glob no nome do mercado
python3 -m finta_scraper --markets "*Corners*,*Cards*"  # globs combinados
python3 -m finta_scraper --all-markets                   # tudo (equivale a --markets todos)
python3 -m finta_scraper --list-markets                  # lista os presets e sai
```

Presets disponíveis (`--list-markets` mostra a descrição completa):

| id | O que pega |
| --- | --- |
| `principais` | 1X2, Double Chance, Draw no bet, Spread, Total, Both to score |
| `resultado` | Resultado/handicap do tempo normal + variantes (1º/2º tempo, handicap europeu, win either/both halves, etc.) |
| `dupla-chance` | Double chance (tempo normal, tempos e extras) |
| `empate-anula` | Draw no bet |
| `handicap` | Handicap/Spread de gols (asiático e europeu, tempos e extras) |
| `total-gols` | Total/over-under de gols (jogo, por equipe, tempos, total exato, 3-way) |
| `ambas-marcam` | Both to score / ambas marcam (tempos e extras) |
| `escanteios` | Escanteios (total, handicap, por equipe, extras) |
| `cartoes` | Cartões (amarelos/vermelhos) |
| `jogadores` | Anytime Goalscorer + mercados `Stats: ... - Player` |
| `estatisticas` | `Stats:` e extras de faltas, chutes, impedimentos etc. |
| `primeiro-tempo` | Tudo de 1º tempo (nomes `1st half` e `[1st Half]`, inclusive derivados) |
| `segundo-tempo` | Tudo de 2º tempo (nomes `2nd half` e `[2nd Half]`, inclusive derivados) |
| `placar` | Correct score, total exato, faixas de gols por equipe/tempo |
| `derivados` | Família `derivado` (feed alternativo: Correct score, Result & total, Halftime/Fulltime, etc.) |
| `extras` | Todos os mercados cujo nome começa com `Extra:` |
| `todos` | Sem filtro (todas as odds abertas) |

Fora dos presets, `--markets` aceita **nome exato** do mercado (sem diferenciar
maiúsculas/acentos, ex.: `--markets "both to score"`) e **globs** com `*`, `?`
(ex.: `--markets "Extra: *Half*"`). Eventos que não têm nenhum mercado
selecionado são descartados e contados em
`summary.prematch_events_dropped_no_selected_market` (no JSON opcional) e no log.

Sem terminal interativo (cron/pipe) e sem `--markets`/`--all-markets`, o
scraper usa `todos` para não travar; use `--no-menu` para nunca perguntar.

## Uso

```bash
# pré-jogo (padrão), menu numérico de mercados → out/odds.csv
python3 -m finta_scraper

# sem menu: mercados escolhidos por argumento
python3 -m finta_scraper --markets principais,escanteios

# teste rápido (3 jogos) em outro arquivo CSV
python3 -m finta_scraper --markets principais --max-events 3 -o out/teste.csv

# zero navegador (odds resumidas do lobby, 1X2 + compactos)
python3 -m finta_scraper --no-browser --markets principais

# horários em UTC e JSON estruturado opcional
python3 -m finta_scraper --markets principais --tz UTC --json out/odds.json

# incluir odds ao vivo (opcional; padrão é só pré-jogo)
python3 -m finta_scraper --markets principais --live --live-window 6
```

Principais opções (`python3 -m finta_scraper -h`):

| Opção | Padrão | Descrição |
| --- | --- | --- |
| `-o, --output` | `out/odds.csv` | arquivo **CSV** de saída |
| `--json PATH` | — | grava também o JSON estruturado (opcional) |
| `--tz` | `local` | fuso de `event_date`/`event_time`: `local`, `UTC` ou IANA (ex.: `America/Sao_Paulo`) |
| `-m, --markets` | menu | presets, nomes exatos ou globs (repetível; aceita vírgula) |
| `--all-markets` | — | todos os mercados (equivale a `--markets todos`) |
| `--list-markets` | — | lista presets e sai |
| `--no-menu` | — | nunca abrir menu interativo |
| `--hours` | `360` | janela do lobby (API aceita `<= 400`; o site usa 360) |
| `--sport` | `Football` | nome do esporte no lobby (`Futsal` também funciona) |
| `--concurrency` | `4` | requisições simultâneas de detalhe |
| `--live` | desligado | inclui odds ao vivo (SSE) além do pré-jogo |
| `--live-window` | `8` | segundos de escuta do SSE com `--live` |
| `--max-events` | — | limita eventos por fonte (testes) |
| `--no-browser` | — | não abre navegador; odds resumidas do lobby |
| `--headless` | auto | força Chrome headless (Turnstile costuma bloquear) |
| `--show-browser` | oculto | mostra a janela do Chrome quando ele for usado |
| `--profile-dir` | `.finta-profile` | perfil do Chrome + cache do `X-Passe` + catálogo aprendido |
| `--chrome-path` | autodetectado | caminho do Chrome/Chromium (ou `FINTA_CHROME_PATH`) |
| `--pretty` | — | indenta o JSON opcional (`--json`) |
| `-v, --verbose` | — | logs detalhados |

## Saída (CSV)

A saída padrão é `out/odds.csv`: **uma linha por seleção aberta** dos mercados
que você pediu (odds fechadas/travadas não entram no CSV). Exemplo:

```csv
event_date,event_time,starts_at,home_team,away_team,league,market,selection,line,odd,period,family,selection_line,line_now,event_id,sel_id,live_token,source,detail,captured_at,live_minute,live_score
2026-12-16,16:30,2026-12-16T19:30:00Z,Crystal Palace,Sunderland,England. League Cup,1X2,home,0.0,2.1,0,resultado,0.0,,gmu3uim3unyk,42154733,,prematch,full,2026-12-16T19:00:00.000Z,,
2026-12-16,16:30,2026-12-16T19:30:00Z,Crystal Palace,Sunderland,England. League Cup,1X2,draw,0.0,3.46,0,resultado,0.0,,gmu3uim3unyk,42154734,,prematch,full,2026-12-16T19:00:00.000Z,,
2026-12-16,16:30,2026-12-16T19:30:00Z,Crystal Palace,Sunderland,England. League Cup,Total,over,2.5,1.79,0,gols,2.5,,gmu3uim3unyk,42154749,,prematch,full,2026-12-16T19:00:00.000Z,,
2026-12-16,16:30,2026-12-16T19:30:00Z,Crystal Palace,Sunderland,England. League Cup,Total,under,2.5,2.02,0,gols,2.5,,gmu3uim3unyk,42154750,,prematch,full,2026-12-16T19:00:00.000Z,,
```

Colunas:

| Coluna | Conteúdo |
| --- | --- |
| `event_date`, `event_time` | **dia (`YYYY-MM-DD`) e horário (`HH:MM`) do jogo** no fuso de `--tz` (padrão: fuso local da máquina) |
| `starts_at` | início do jogo em UTC (ISO 8601, como vem da API) |
| `home_team`, `away_team`, `league` | nomes dos times e da liga |
| `market` | nome do mercado (ex.: `1X2`, `Total`, `Both to score`, `Extra: Correct Score [1st Half]`) |
| `selection` | seleção (ex.: `home`/`draw`/`away`, `over`/`under`, `yes`/`no`, `dc_1x`, placares) |
| `line`, `selection_line`, `line_now` | linha do mercado (ex.: `2.5` em Total) e linha da seleção (handicap); `line_now` só no ao vivo |
| `odd` | odd decimal |
| `period`, `family` | período/coleção da API (`resultado`, `gols`, `escanteios`, `bzx`, `derivado`, `estatisticas`, ...) |
| `event_id`, `sel_id`, `live_token` | identificadores do jogo/seleção (no ao vivo a seleção vem em `live_token`) |
| `source`, `detail`, `captured_at` | origem (`prematch`/`live`), profundidade (`full`/`summary`/`base+extra`) e instante da coleta |
| `live_minute`, `live_score` | placar/minuto atuais (preenchidos só com `--live`) |

Observações:

- `detail=full` = detalhe completo via `/public/match`; `summary` = fallback
  compacto do lobby (`--no-browser` ou falha do `X-Passe`).
- `passe` (`ok`/`unavailable`/`disabled`) e contadores ficam no log e no JSON
  opcional (`--json PATH`), que mantém a estrutura aninhada
  (`prematch`/`live` com `markets`/`selections`, `summary`, `source`).

## Testes

```bash
python3 -m unittest discover -s tests -v
```

## Limites e uso responsável

- O scraper acessa apenas endpoints públicos (sem login). Ainda assim, respeite
  os termos de uso do site e a legislação aplicável; use com moderação.
- Por padrão são 4 requisições simultâneas com jitter e backoff para `429`/`5xx`.
  Não aumente a concorrência sem necessidade.
- `X-Passe` expira em ~30 min e o servidor limita ~128 requisições por token; o
  cliente renova sozinho durante a execução.
- O `--hours` máximo aceito pela API é 400; a grade do site usa 360.
- Escopo: sportsbook de futebol (pré-jogo; ao vivo opcional via `--live`).
  Exchange, Predict, Duelos, Bots e outros esportes não são coletados.
