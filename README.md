# mintscraper — odds pré-jogo para o modelo de +EV

> **Para a equipe de modelagem preditiva esportiva.** Este repositório não faz
> apostas e não calcula nada: ele só **coleta odds pré-jogo de 4 casas** e te
> devolve CSV/planilha limpa. O modelo é de vocês — aqui está o contrato de dados
> para vocês acoplarem ele e caçarem `EV > 0`.

---

## 0. TL;DR

```bash
cd mintscraper
pip install -r orquestrador/requirements.txt     # só para a planilha (openpyxl)
python3 -m orquestrador                          # roda os 4 sites em paralelo
```

Sai em `saidas/<AAAA-MM-DD-HHMMSS>/`:

```text
finta.csv  99play.csv  betazo.csv  velvetspin.csv   ← os dados
resumo.json                                        ← quem rodou, quanto tempo, quantas linhas
odds.xlsx                                          ← tudo em 1 planilha (aba "tudo" + 1 aba por site)
```

E a conta, no fundo, é uma linha só:

```python
ev = p_modelo * odd - 1        # ev > 0 ⇒ +EV
```

---

## 1. O que tem dentro

| Pasta | O que é | Execução |
| --- | --- | --- |
| `orquestrador/` | Roda os 4 scrapers, junta as saídas, gera `resumo.json` + `odds.xlsx` | `python3 -m orquestrador` |
| `finta/` | Finta (finta.win) | `python3 -m finta_scraper` |
| `99play/` | 99Play | `python3 -m play99_scraper` |
| `betazo/` | Betazo | `python3 -m betazo_scraper` |
| `velvetspin/` | VelvetSpin | `python3 -m velvetspin_scraper` |

Cada scraper é independente (venv e `requirements.txt` próprios). O orquestrador
usa só a biblioteca padrão do Python.

### Pré-requisitos

- Python 3.11+ (testado em 3.13)
- `pip install -r <site>/requirements.txt` para cada site que for rodar
  (Finta e 99Play usam **Playwright** na primeira vez: `playwright install chromium`)
- `pip install -r orquestrador/requirements.txt` (openpyxl) para a planilha
- Sem `--menu`, nenhum scraper abre janela de navegador depois do primeiro cache

---

## 2. Uma execução = um snapshot

```bash
python3 -m orquestrador                                   # preset "principais"
python3 -m orquestrador --markets escanteios              # um preset nos 4 sites
python3 -m orquestrador --markets escanteios --sites finta,99play,velvetspin
python3 -m orquestrador --all-markets                     # tudo que cada site expõe
python3 -m orquestrador --menu                            # menu interativo
python3 -m orquestrador --max-events 5 --dry-run          # teste de 2 minutos
```

Presets que existem **nos quatro sites** (seguros para `--markets` global):
`principais`, `resultado`, `1x2`, `dupla-chance`, `empate-anula`, `handicap`,
`total-gols`, `ambas-marcam`, `escanteios`, `cartoes`, `jogadores`, `placar`,
`primeiro-tempo`, `segundo-tempo`, `todos`.

Detalhes, flags e limites por site: [`orquestrador/README.md`](orquestrador/README.md).

---

## 3. Contrato de dados

### 3.1 `resumo.json` — metadado da coleta

```jsonc
{
  "started_at": "...", "finished_at": "...", "duration_s": 710.7,
  "markets": "menu", "ok": true,
  "sites": {
    "finta": { "status": "ok", "rows": 4475, "csv": "finta.csv",
               "duration_s": 105.8, "command": ["..."], "error": null }
  }
}
```

`status` ∈ `ok | falhou | pulado | cancelado`. **Leia isto antes de usar o CSV**:
`rows == 0` com `status == "ok"` gera o campo `alerta` — coleta vazia não é
modelo com sinal, é dado faltando.

### 3.2 `odds.xlsx` — tudo junto

| Aba | Conteúdo |
| --- | --- |
| `resumo` | índice: arquivo, linhas, colunas, tamanho |
| `tudo` | os 4 CSVs empilhados + coluna `site` + **união** das colunas (o que um site não tem fica vazio) |
| `finta` / `99play` / `betazo` / `velvetspin` | um CSV por site, com o esquema próprio |

```python
import pandas as pd
df = pd.read_excel("saidas/20261217-100915/odds.xlsx", sheet_name="tudo")
```

### 3.3 Colunas que existem em **todos** os sites

| Coluna | Significado | Exemplo |
| --- | --- | --- |
| `event_date` / `event_time` | data e hora **local da casa** do jogo | `2026-12-17`, `14:00` |
| `starts_at` | kickoff em **UTC, ISO 8601** — use isto como relógio canônico | `2026-12-17T17:00:00.000Z` |
| `home_team` / `away_team` | times como a casa os escreve | `Kongsvinger` |
| `league` | liga/campeonato | `Norway. Eliteserien` |
| `market` | nome do mercado **no idioma da casa** | `Total - Corners` |
| `selection` | seleção aposta (o que você escolhe) | `over`, `Mais de 8,5` |
| `odd` | **odd decimal** (ex.: 1.85 = R$1,85 por R$1) | `1.53` |
| `event_id` | id do jogo **naquela casa** — não serve de join entre sites | `18534359` |
| `captured_at` | **quando** a odd foi capturada (UTC ISO) — o `t` do snapshot | `2026-12-17T13:11:41.962Z` |
| `source` / `detail` | origem: `prematch` / `full` (as opções `live` e `inplay` só com `--live`) | |

### 3.4 Colunas específicas por site

| Site | Colunas extras | Cuidado |
| --- | --- | --- |
| **finta** | `line` (linha do total/handicap), `period` (`0`=tempo regulamentar, `1`=1ºT, `2`=2ºT), `family` (grupo, ex. `escanteios`), `selection_line`, `line_now`, `event_id`, `sel_id`, `live_token`, `live_minute`, `live_score` | as 5 últimas vêm vazias no pré-jogo |
| **betazo** | `market_category`, `period`, `period_name`, `selection_raw` (texto cru, ex. `AH2(-1.5) - Corners`), `kind` (`home`/`away`), `line`, `market_id`, `selection_id` | em handicap a `selection` é o **nome do time**, não `home`/`away` — use `kind` |
| **99play / velvetspin** | `category` (país), `group` (grupo, ex. `Escanteios`), `type_id`, `market_id`, `odd_id` | `selection` é texto livre (`Mais de 8,5`) — parseie a linha a partir dela |

### 3.5 ⚠️ 99play e VelvetSpin são a **mesma fonte**

Medido na coleta de 2026-12-17: **6987 de 7006 linhas** têm o mesmo `odd_id`,
mesma seleção e **mesma odd**; **230 de 230 eventos** compartilham `event_id`.

São white-labels do mesmo provedor. Na prática:

- **Não** trate as duas como casas independentes na sua agregação de melhor odd
  nem na estimação de overround — você estaria contando a mesma liquidez duas vezes;
- sirva uma **ou** outra (ou dedupe por `odd_id`);
- as odds "independentes" de verdade são **Finta** e **Betazo**.

