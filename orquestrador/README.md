# Orquestrador — todos os scrapers de uma vez

Roda os quatro scrapers do workspace (**finta**, **99play**, **betazo** e
**velvetspin**) com um comando só, em paralelo por padrão, e centraliza as
saídas numa pasta com data/hora:

```text
mintscraper/
├── finta/        (python3 -m finta_scraper)
├── 99play/       (python3 -m play99_scraper)
├── betazo/       (python3 -m betazo_scraper)
├── velvetspin/   (python3 -m velvetspin_scraper)
└── orquestrador/ (python3 -m orquestrador)   ← este projeto
```

Sem dependências externas: usa só a biblioteca padrão do Python (roda os
scrapers como subprocessos, cada um no seu diretório, com o mesmo interpretador
`sys.executable`).

## Uso rápido

Sempre a partir da raiz `mintscraper/`:

```bash
# roda os 4 em paralelo com o preset "principais"
python3 -m orquestrador

# escolher sites
python3 -m orquestrador --sites betazo,velvetspin

# todos os mercados em todos os sites
python3 -m orquestrador --all-markets

# mercados globais + sobrescrita por site
python3 -m orquestrador --markets resultado,total-gols \
  --finta-markets principais --betazo-markets principais

# teste rápido (2 jogos por site) e ver os comandos sem executar
python3 -m orquestrador --max-events 2 --dry-run

# sequencial (um por vez), sem abrir navegador na Finta
python3 -m orquestrador --sequential --site-arg finta:"--no-browser"

# gravar também o JSON de cada site e horários em UTC
python3 -m orquestrador --keep-json --pretty --tz UTC -o saidas/hoje

# responder os menus numerados (sites e mercados) no terminal
python3 -m orquestrador --menu
python3 -m orquestrador --menu --sites betazo,velvetspin
```

Saída no terminal (exemplo real com `--max-events 2`):

```text
Orquestrador: 4 site(s) | modo paralelo (4) | mercados=principais | saida=/.../saidas/20261217-090500
[finta] iniciando...
[99play] iniciando...
[betazo] iniciando...
[velvetspin] iniciando...
[betazo] ok em 2.5s | 24 linhas
[99play] ok em 9.3s | 34 linhas
[finta] ok em 27.4s | 35 linhas
[velvetspin] ok em 28.1s | 34 linhas

Site        Status  Tempo  Linhas  Arquivo
----------  ------  -----  ------  --------------
finta       ok      27.4s  35      finta.csv
99play      ok      9.3s   34      99play.csv
betazo      ok      2.5s   24      betazo.csv
velvetspin  ok      28.1s  34      velvetspin.csv

Concluido: 4/4 site(s) ok em 28.1s
Saida: /tmp/opencode/orq_smoke
Resumo: /tmp/opencode/orq_smoke/resumo.json
Planilha: /tmp/opencode/orq_smoke/odds.xlsx (32.4 kB)
```

## Responder o menu numerado (`--menu`)

Se quiser escolher na mão, respondendo menus numerados:

```bash
python3 -m orquestrador --menu
```

Fluxo:

1. Se `--sites` não foi passado, aparece o **menu numerado de sites**:

   ```text
   ==================== ORQUESTRADOR — SITES ====================
   Selecione os sites que quer rodar (numeros separados por virgula; Enter = todos):
      1) finta
      2) 99play
      3) betazo
      4) velvetspin
      t) todos
      q) sair
   Sites>
   ```

   Aceita `3,4` (betazo e velvetspin), `2-3` (faixa), nomes (`betazo, finta`),
   `t`/Enter (todos) ou `q` (sair).

2. Em seguida, para **cada site escolhido**, o orquestrador executa o scraper em
   sequência com o terminal herdado: aparece o **menu de presets/grupos** do
   próprio site (os presets vêm primeiro; `d` abre o catálogo numerado de
   mercados, `g` volta) e você responde como sempre (`1,5,7-12`, `d`, `g`, `t`,
   `Enter`, `q`). O id do preset vale nos quatro sites — ex.: `escanteios`.
3. Se responder `q` no menu de um site, ele fica como `cancelado` e o
   orquestrador segue para o próximo.
4. No fim, os CSVs e o `resumo.json` são gerados normalmente e a tabela é
   mostrada (com `logs/` vazio para os sites interativos).

Detalhes:

- `--menu` precisa de terminal interativo (TTY) e roda em **sequência** (um site
  por vez), pois cada menu usa o mesmo terminal.
- Não combine `--menu` com `--markets`/`--all-markets`. Para pular o menu de um
  site específico, use `--<site>-markets` (ex.:
  `--menu --velvetspin-markets escanteios` — a VelvetSpin roda direto e os
  demais abrem o menu).
- Com `--sites` informado, o menu de sites é pulado:
  `python3 -m orquestrador --menu --sites betazo,velvetspin`.
- No modo interativo o log do site não é salvo em `logs/<site>.log` (a saída vai
  direto para o terminal); CSV, contagem de linhas e `resumo.json` continuam
  sendo gerados.

## Como funciona

1. Faz o parse dos argumentos e monta, para cada site, o comando
   `python -m <modulo> -o <saida>/<site>.csv ... --no-menu`.
2. Executa os sites em paralelo (`ThreadPoolExecutor`, um subprocesso por site)
   ou em sequência (`--sequential`). Cada subprocesso roda com `cwd` na pasta do
   projeto, `stdin` fechado (nunca abre menu interativo) e `stdout/stderr`
   gravados em `<saida>/logs/<site>.log`.
3. Cada site recebe mercados explícitos: por padrão `--markets principais`
   (nunca fica sem seleção). Assim o orquestrador não depende de TTY.
4. No fim, conta as linhas de odds de cada CSV, mostra a tabela, grava
   `<saida>/resumo.json`, junta os CSVs em `<saida>/odds.xlsx` e devolve código
   de saída `0` se todos os sites deram certo, `1` se algum falhou.

### Estrutura de saída

```text
saidas/
└── 20261217-090500/          (ou a pasta passada em -o/--output-dir)
    ├── finta.csv
    ├── 99play.csv
    ├── betazo.csv
    ├── velvetspin.csv
    ├── resumo.json
    ├── odds.xlsx
    └── logs/
        ├── finta.log
        ├── 99play.log
        ├── betazo.log
        └── velvetspin.log
```

`resumo.json`:

```jsonc
{
  "started_at": "2026-12-17T09:05:00-03:00",
  "finished_at": "2026-12-17T09:09:30-03:00",
  "duration_s": 270.4,
  "mode": "paralelo",
  "markets": "principais",
  "output_dir": "/home/sinner/Documentos/mintscraper/saidas/20261217-090500",
  "ok": true,
  "sites": {
    "finta": {
      "site": "finta", "status": "ok", "exit_code": 0,
      "duration_s": 75.2, "rows": 22454, "csv": "finta.csv",
      "json": null, "log": "logs/finta.log", "markets": "principais",
      "command": ["/usr/bin/python3", "-m", "finta_scraper", "..."],
      "error": null
    },
    "betazo": { "...": "..." }
  }
}
```

- `status`: `ok`, `erro` (exit code diferente de 0, CSV ausente, pasta do
  projeto não encontrada), `timeout` (passou de `--site-timeout`), `cancelado`
  (`q` no menu do site) ou `pulado` (site não suporta o preset pedido; não é
  falha e o motivo fica em `error`).
- Quando um site termina com `ok` mas **0 linhas**, aparece
  `ALERTA: <site> — 0 linhas de odds (...)` no fim e o campo `alerta` em
  `resumo.json` (status continua `ok`, exit code continua `0`).
- Com `--verbose`, falhas incluem `log_tail` com as últimas linhas do log.
- Com `--keep-json`, cada site recebe `--json <saida>/<site>.json` e o caminho
  aparece em `resumo.json`.
- Ao fim é gerada a planilha consolidada `<saida>/odds.xlsx` (veja abaixo); se a
  geração falhar, aparece `Aviso: planilha nao gerada: ...` e o resto da execução
  segue normalmente (o exit code não muda).
- Os CSVs têm os esquemas próprios de cada site (documentados no README de cada
  projeto); o orquestrador não tenta unificá-los.

## Opções

| Opção | Padrão | Descrição |
| --- | --- | --- |
| `--sites` | `todos` | sites separados por vírgula: `finta,99play,betazo,velvetspin` (com `--menu` e sem `--sites`, abre o menu numerado de sites) |
| `--menu`, `--interactive` | — | abre o menu numerado de mercados de cada site, um de cada vez (sequencial; precisa de TTY) |
| `-m, --markets` | `principais` | preset(s) aplicados a todos os sites (aceita vírgula, ex.: `principais,resultado`) |
| `--all-markets` | — | todos os mercados em todos os sites (equivale a `--markets todos`) |
| `--finta-markets` | — | mercados só para a Finta (sobrepõe `--markets`) |
| `--99play-markets` (ou `--play99-markets`) | — | mercados só para o 99play |
| `--betazo-markets` | — | mercados só para a Betazo |
| `--velvetspin-markets` | — | mercados só para a VelvetSpin |
| `--site-arg SITE:ARGS` | — | argumentos extras repassados a um site (repetível; use aspas: `finta:"--no-browser"`) |
| `-o, --output-dir` | `saidas/<data-hora>` | pasta de saída (criada se não existir) |
| `--tz` | local de cada site | fuso repassado aos scrapers (`UTC`, `America/Sao_Paulo`, ...) |
| `--max-events` | — | limita eventos por site (testes rápidos) |
| `--concurrency` | padrão de cada site | concorrência repassada aos scrapers |
| `--http-timeout` | padrão de cada site | `--timeout` HTTP repassado aos scrapers |
| `--keep-json` | — | grava também `<site>.json` de cada site |
| `--pretty` | — | indenta os JSONs (com `--keep-json`) |
| `--no-xlsx` | — | não gera `<saida>/odds.xlsx` ao fim |
| `--site-timeout` | `1800` | tempo máximo por site em segundos |
| `--sequential` | — | roda um site por vez (padrão: paralelo) |
| `--jobs` | nº de sites | quantos sites rodar em paralelo |
| `--dry-run` | — | imprime os comandos que seriam executados e sai |
| `--verbose`, `-v` | — | repassa `--verbose` aos scrapers e mostra `log_tail` em falhas |

## Presets comuns entre os sites

Para usar `--markets` global, prefira presets que existem em todos:

`principais`, `resultado`, `1x2`, `dupla-chance`, `empate-anula`, `handicap`,
`total-gols`, `ambas-marcam`, `placar`, `jogadores`, `cartoes`,
`primeiro-tempo`, `segundo-tempo`, `todos`.

Alguns existem só em parte dos sites (`estatisticas`/`extras`/`flash`/`derivados`
só no 99play/VelvetSpin/Finta, `para-classificar` só na Betazo,
`grupo-principal` só no 99play/VelvetSpin). Nesses casos use `--<site>-markets`
ou rode só os sites compatíveis com `--sites`.

**`escanteios` (alias `corners`)** existe nos quatro sites, mas a lista pré-jogo
da **Betazo** só expõe escanteios em ~0,5% dos jogos (3 de 566), então o
orquestrador **pula a Betazo** em vez de gravar um CSV vazio:

```text
[betazo] pulado | sem mercado de escanteios: a lista pre-jogo da Betazo expoe escanteios em poucos jogos (3 de 566), entao o Total - Escanteios praticamente nao existe
```

Para escanteios de verdade, use só os três que têm dado:

```bash
python3 -m orquestrador --markets escanteios --sites finta,99play,velvetspin
```

Se quiser forçar a Betazo mesmo assim, passe um seletor direto
(`--betazo-markets "mid:24:0"`), que o skip só vale para o preset.

## Exemplos práticos

```bash
# rotina diária: todos os sites, principais, em paralelo
python3 -m orquestrador

# escanteios em todos os sites que têm dado (a Betazo é pulada com aviso)
python3 -m orquestrador --markets escanteios

# Finta sem navegador (dados resumidos do lobby) + demais normais
python3 -m orquestrador --site-arg finta:"--no-browser"

# Finta com mais rodadas de retry no 99play/VelvetSpin
python3 -m orquestrador --site-arg 99play:"--max-rounds 6" --site-arg velvetspin:"--max-rounds 6"

# conferir comandos antes de rodar
python3 -m orquestrador --all-markets --keep-json --dry-run
```

## Cron / agendamento

Exemplo de crontab (a cada 6 horas, a partir da raiz do workspace):

```cron
0 */6 * * * cd /home/sinner/Documentos/mintscraper && /usr/bin/python3 -m orquestrador --markets principais --site-arg finta:"--no-browser" >> saidas/cron.log 2>&1
```

Em servidor sem `DISPLAY`, a Finta só funciona em modo resumido
(`--site-arg finta:"--no-browser"`) ou com `xvfb-run` envolvendo o comando. Os
demais sites são 100% HTTP e não precisam de display.

## Planilha consolidada (`odds.xlsx`)

Ao fim de cada execução o orquestrador chama `orquestrador/merge_xlsx.py` e grava
`<saida>/odds.xlsx` com **todos** os CSVs da pasta (os CSVs não são alterados nem
removidos). O workbook tem:

| Aba | Conteúdo |
| --- | --- |
| `resumo` | índice: aba, arquivo, linhas, colunas, tamanho |
| `tudo` | todos os CSVs empilhados, com a coluna `site` e a **união** das colunas de todos os arquivos (colunas que um site não tem ficam vazias) |
| `<site>` | um CSV por site, com o esquema próprio daquele site |

Conversão de tipos: números inteiros/decimais viram número, `YYYY-MM-DD` vira
data; o resto fica como texto (ISO 8601 com fuso continua texto de propósito —
texto ISO ainda ordena cronologicamente e o Excel não suporta fuso horário).

Também dá para rodar sozinho, em qualquer pasta que tenha CSVs:

```bash
python3 -m orquestrador.merge_xlsx saidas/20261217-100915
python3 -m orquestrador.merge_xlsx -o /tmp/tudo.xlsx /tmp/opencode/corners_check
```

Requer `openpyxl` (`pip install openpyxl`); sem ele o orquestrador só imprime o
aviso e segue.

## Testes

```bash
cd /home/sinner/Documentos/mintscraper
python3 -m unittest discover -s orquestrador/tests -v
```

## Como adicionar um novo site

1. Crie o projeto `novo_site/` com o CLI `python3 -m <modulo> -o <csv>` aceitando
   `--markets`, `--json`, `--tz`, `--no-menu`, `--max-events`, `--concurrency`,
   `--timeout`, `--pretty` e `--verbose` (mesmo contrato dos demais).
2. Em `orquestrador/orquestrador.py`, adicione um `SiteSpec` em `SITES` e o nome
   em `SITE_ORDER` (e, se quiser um `--<site>-markets`, o atributo no parser).
3. Pronto: `--sites novo_site` já funciona.

## Observações

- **Paralelo x sequencial**: o paralelo reduz o tempo total (domina o site mais
  lento — normalmente 99play/VelvetSpin com os retries de `503`), mas gera mais
  requisições simultâneas. Se a rede/servidor reclamar, use `--jobs 2` ou
  `--sequential`.
- **Mesmo perfil do Finta**: não rode duas coletas da Finta ao mesmo tempo (o
  perfil do Chrome em `.finta-profile/` é um só). O orquestrador roda cada site
  uma vez por execução.
- **Falha parcial**: se um site falhar, os outros continuam; o `resumo.json`
  registra o erro e o exit code do orquestrador é `1`.
- **Menu interativo**: em `--menu`, o padrão é sempre sequencial e os sites sem
  override abrem o próprio menu; `q` no menu do site marca `cancelado` (não é
  falha e o orquestrador continua).
- Validação: `--max-events 2` com os 4 sites em paralelo → **4/4 ok em 28,1s**
  (24–35 linhas por site); `--menu` simulado por terminal escolhendo `3,4`
  (betazo/velvetspin) → **2/2 ok**, cada site com seu menu numérico; coleta
  completa com `principais` tende a ~4–5min (limitada pelos retries de `503` do
  99play/VelvetSpin).
