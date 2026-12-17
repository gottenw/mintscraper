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

---

## 4. Do snapshot ao +EV

### 4.1 A conta

Para uma seleção com probabilidade verdadeira `p` (a do **seu** modelo) e odd
decimal `o` oferecida pela casa:

```
EV      = p · o − 1
p_impl  = 1 / o            ← probabilidade implícita pela casa (já com a margem)
```

- `EV > 0` ⇒ **+EV**. `EV = 0.06` ⇒ esperado de **+6%** por real apostado.
- A margem da casa **já está embutida em `o`** — por isso `p · o − 1` é a conta
  certa. Você não precisa "remover a vig" antes; precisa é de um `p` calibrado
  e não-enviesado.

Se `p` vier do seu modelo em probabilidade, converta para a mesma unidade da
aposta: odds americanas/fracas não aparecem aqui, todos os `odd` são **decimais**.

### 4.2 Overround (a margem agregada da casa)

Dentro de um mesmo `(evento, mercado, período)` cujas seleções são **excludentes
e exaustivas** (1X2 tem 3, Over/Under tem 2):

```python
overround = grp["odd"].apply(lambda o: 1/o).sum() - 1
```

`overround = 0.05` ⇒ 5% de vig. Serve para (a) medir quanto a casa rouba, e
(b) normalizar `p_impl` para somar 1 antes de comparar com o modelo.

> **Só some seleções que realmente cobrem o universo.** `Total - Corners` over/under
> na linha 8.5 é 2-way; `Spread - Corners` pode ter push/empate (3-way ou 4-way);
> escanteios por time não cobrem o jogo inteiro. Somar errado gera overround
> inventado.

### 4.3 Chaves de junção

| Precisa de… | Use | Não use |
| --- | --- | --- |
| Juntar mercados do **mesmo site** | `event_id` (+ `market_id`/`type_id`/`sel_id`) | — |
| Juntar **entre sites** | chave natural: `(starts_at, slug(home_team), slug(away_team))` | `event_id` (é id local) |
| Juntar com o **modelo** | a mesma chave natural + `market` canônico + `line` | nomes de mercado crus |

```python
import re, unicodedata
def slug(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", s.lower())

df["match_key"] = df["starts_at"] + "|" + df["home_team"].map(slug) + "|" + df["away_team"].map(slug)
```

**Cobertura é desigual**: na coleta de exemplo, 101 jogos na Finta, 230 na
99Play, 28 em comum. Junção entre casas só funciona onde **as duas cobrem o
mesmo jogo** — trate a ausência como "sem cotação", nunca como "odd = 0".

### 4.4 Normalizar o nome do mercado

Os 4 sites escrevem o mesmo conceito de formas diferentes:

| Conceito | finta | 99play / velvetspin | betazo |
| --- | --- | --- | --- |
| Total de escanteios | `Total - Corners` | `Total de escanteios` | (não expôs nesta coleta) |
| Escanteios por time | `Total for Team1/2 - Corners` | — | — |
| Handicap de escanteios | `Spread - Corners` | `Handicap de escanteios` | `Handicap - Escanteios` |
| Seleção | `over` / `under` / `home` / `away` | texto livre (`Mais de 8,5`) | `kind` = `home`/`away` + `line` |

Sem um mapa `market → market_canonico` + parser de `line`, o seu modelo vai
comparar maçã com banana. Sugestão de formato canônico:

```
corners.total.line_8.5.over
corners.spread.line_-1.5.home
goals.1x2.home
```

Monte o mapa uma vez por preset e versione junto com o modelo.

### 4.5 Pipeline de exemplo

```python
import pandas as pd
import numpy as np

OUT = "saidas/20261217-100915"

# 1) carrega (uma ou as 4 abas)
odds = pd.read_excel(f"{OUT}/odds.xlsx", sheet_name="tudo")
resumo = pd.read_json(f"{OUT}/resumo.json")

# 2) saneamento mínimo
odds = odds[odds["source"] == "prematch"].copy()
odds["odd"] = pd.to_numeric(odds["odd"], errors="coerce")
odds = odds.dropna(subset=["odd", "event_id"])
odds = odds[odds["odd"] > 1.0]

# 3) arredonda para o formato publicado pela casa (as APIs devolvem cru:
#    2.2887664 vira 2.29 no site — EV com a odd crua é otimista demais)
odds["odd_pub"] = odds["odd"].round(2)

# 4) chave de jogo + chave de aposta
def slug(s):
    import re, unicodedata
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", s.lower())

odds["match_key"] = (odds["starts_at"] + "|" + odds["home_team"].map(slug)
                                   + "|" + odds["away_team"].map(slug))
odds["bet_key"] = odds["match_key"] + "|" + odds["market_canonico"] + "|" + odds["line"].astype(str)

# 5) entra com a probabilidade do modelo (aqui: placeholder)
modelo = pd.DataFrame({                      # uma linha por aposta candidata
    "bet_key": [...],
    "p_modelo": [...],
})
df = modelo.merge(odds, on="bet_key", how="left")

# 6) EV
df["ev"] = df["p_modelo"] * df["odd_pub"] - 1
df = df.dropna(subset=["odd_pub"])

# 7) melhor odd por aposta (cuidado: 99play/velvetspin são a mesma fonte)
independentes = df[~df["site"].isin(["velvetspin"])]
melhor = (independentes.sort_values("odd_pub", ascending=False)
                       .drop_duplicates("bet_key"))
melhor = melhor[melhor["ev"] > 0].sort_values("ev", ascending=False)

print(melhor[["bet_key", "site", "odd_pub", "p_modelo", "ev"]].head(20))
```

### 4.6 Overround → `p_impl` normalizado

```python
g = df.groupby(["event_id", "market_canonico", "period"])
df["p_impl"] = 1 / df["odd_pub"]
df["p_impl_norm"] = df["p_impl"] / g["p_impl"].transform("sum")
df["overround"] = g["p_impl"].transform("sum") - 1
```

Compare `p_modelo` com `p_impl_norm` para achar **desvios de preço**, e com
`1/odd_pub` direto para achar **+EV**. São perguntas diferentes — não troque uma
na outra.

### 4.7 Tamanho da aposta (Kelly fracionado)

```python
b = df["odd_pub"] - 1           # lucro bruto por 1 apostado
p = df["p_modelo"]
kelly = (p * b - (1 - p)) / b   # = ev / b
stake = (0.25 * kelly).clip(lower=0)   # 1/4 de Kelly: vola de estimação é enorme
```

Com `p` estimado (não conhecido), Kelly cheio explode. Use fração baixa e limite
por jogo/casa — scrapers te dão **preço**, não **banca**.

### 4.8 Closing line value (CLV) — a métrica que valida o modelo

Rode o orquestrador **vários times ao dia** (`--tz UTC -o saidas/<hora>`) e guarde
todos os snapshots. Aí:

```python
# odd "de abertura" (primeiro snapshot) vs odd "de fechamento" (último antes do kickoff)
abertura = snaps.groupby("bet_key")["odd_pub"].first()
fechamento = snaps[snaps["starts_at"] > snaps["captured_at"]] \
                 .groupby("bet_key")["odd_pub"].last()
clv = abertura / fechamento - 1     # > 0 ⇒ você comprou preço melhor que o fechamento
```

Se o modelo é bom, ele sistematicamente aposta **antes** da linha se mover na
direção certa. CLV positivo sustentado é a evidência mais barata de que o `p`
está certo — muito antes de ter volume suficiente para julgar P&L.

---

## 5. Armadilhas (leia antes de colocar dinheiro)

1. **`captured_at` ≠ kickoff.** Odds mudam. Snapshot de 13h para jogo das 14h
   não é o preço que você consegue executar às 13h50. Sempre carregue
   `captured_at` junto e calcule `starts_at − captured_at` (horas até o jogo).
2. **Odd crua vs. odd publicada.** A API devolve `2.2887664`; o site publica
   `2.29`. Some isso com margem e o EV "positivo" do planilha desaparece.
   **Arredonde para 2 casas antes de calcular.**
3. **`odd_id` não é estável entre casas** e `event_id` não é estável entre casas.
   Chaveie sempre pela natural (§4.3).
4. **99play = VelvetSpin.** Mesma fonte (§3.5). Deduplicar ou escolher uma.
5. **Cobertura é seletiva.** A Finta expõe ~4 mercados de escanteios, a 99Play
   ~354. Mercado que só existe em uma casa não tem "melhor odd" — tem preço único.
6. **Presets podem pular um site.** `escanteios` na Betazo sai como `pulado`
   (3 de 566 jogos). Confira `status` no `resumo.json`; `pulado` é dado
   ausente, não erro.
7. **Push/void/empate.** Handicap com linha cheia devolve a aposta. Seu `p_modelo`
   precisa estar na mesma convenção (o povo de handicap usa linhas meio-ponto;
   escanteios aceitam 8.5 e 8.0).
8. **Limite de contas e velocidade.** Os scrapers já têm rate-limit/backoff.
   Não suba paralelismo extra nem cron de 1 minuto: você quebra a coleta para
   todo mundo e ganha dado velho.
9. **Apostas ao vivo não estão aqui por padrão** (`--live` só na Finta). Este
   contrato é **pré-jogo**.

---

## 6. Rotina sugerida para a modelagem

```bash
# 4 snapshots ao longo do dia (para CLV e para ver a linha andar)
for h in 09 12 15 18; do
  python3 -m orquestrador --markets principais,resultado,total-gols \
      --tz UTC -o saidas/$(date +%F)-${h}00 &
  wait
done
```

Pipeline recomendado:

```text
snapshots ──► canônico (market map + slug) ──► modelo (p) ──► EV + Kelly
    │                                              │
    └────────── CLV / calibração (Brier, log-loss) ◄┘
```

- **Entrada do modelo:** `match_key`, `market_canonico`, `line`, `odd_pub`,
  `site`, `captured_at`.
- **Saída do modelo:** `p_modelo` por `bet_key`.
- **Decisão:** `ev > threshold` (ex.: 3–5%, para cobrir erro de execução e a
  perda de valor por limites) **e** `overround` dentro do esperado para aquela casa
  **e** `status == "ok"` no `resumo.json`.

---

## 7. Testes

```bash
python3 -m unittest discover -s orquestrador/tests   # orquestrador (34)
cd betazo      && python3 -m unittest discover -s tests   # 23
cd 99play      && python3 -m unittest discover -s tests   # 25
cd finta       && python3 -m unittest discover -s tests   # 27
cd velvetspin  && python3 -m unittest discover -s tests   # 25
```

---

## 8. Governança

- Os scrapers falam com APIs públicas dos sites, respeitam rate-limit e **não**
  forjam tokens nem resolvem CAPTCHA. Sem isso a coleta é insustentável.
- Revisão de Termos de Uso de cada casa é responsabilidade de quem usa a coleta;
  este material é insumo de **modelagem interna**, não de operação de cassino.
- Perfis de navegador (`.finta-profile/`, `.betazo-profile/`, …), `out/`,
  `saidas/` e qualquer `*.csv`/`*.xlsx` ficam **fora do Git** (`.gitignore`).
  Não commite dado de aposta nem estado de sessão.
