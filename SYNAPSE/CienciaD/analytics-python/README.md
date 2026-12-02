# Blinsights · Ciência de dados (analytics-python)

Serviço em **Python** responsável pelo ETL do Blinsights. Recebe da API Java as linhas da planilha já validadas, **limpa e padroniza** os dados, **descarta** o que ainda estiver inválido, **calcula as estatísticas** da carteira, **gera frases de análise** e **grava** tudo no PostgreSQL. O dashboard do front-end mostra o que este serviço gravou.


| | Produção | Local |
|---|---|---|
| Health check | https://blinsights-etl.onrender.com/saude | http://localhost:8000/saude |
| Swagger UI | https://blinsights-etl.onrender.com/docs | http://localhost:8000/docs |
| ReDoc | https://blinsights-etl.onrender.com/redoc | http://localhost:8000/redoc |

## Sumário

1. [Stack](#stack)
2. [Pipeline e ciclo do lote](#pipeline-e-ciclo-do-lote)
3. [Limpeza e padronização (`limpeza.py`)](#limpeza-e-padronização-limpezapy)
4. [Regras de descarte](#regras-de-descarte)
5. [Estatísticas (`analise.py`)](#estatísticas-analisepy)
6. [Frases de análise (`insights.py`)](#frases-de-análise-insightspy)
7. [Gravação no banco (`banco.py`)](#gravação-no-banco-bancopy)
8. [API](#api)
9. [Estrutura dos arquivos](#estrutura-dos-arquivos)
10. [Configuração e execução](#configuração-e-execução)
11. [Testes](#testes)

---

## Stack

| Pacote | Uso no projeto |
|---|---|
| **FastAPI** | Rotas HTTP (`/saude`, `/etl`, `/testar`) e documentação automática em `/docs` e `/redoc` |
| **Uvicorn** | Servidor ASGI que roda a aplicação FastAPI |
| **Pydantic** | Valida o corpo do `POST /etl` (modelo `LoteEntrada`): `loteId` > 0, `recebidas` ≥ 0, `linhas` com pelo menos 1 item |
| **pandas** | Limpeza, descarte, agrupamentos, média, mediana, desvio padrão e quartis num `DataFrame` |
| **NumPy** | Base numérica do pandas e do SciPy (`NaN`, operações vetorizadas) |
| **SciPy** | Correlação de **Pearson** e **Spearman** (`scipy.stats.pearsonr` e `spearmanr`) |
| **SQLAlchemy** | Definição das tabelas (`Table`), conexão, *pool* e inserções em lote |
| **psycopg** (v3) | Driver PostgreSQL usado pelo SQLAlchemy (`postgresql+psycopg`) |
| **python-dotenv** | Lê o arquivo `.env` (`config.py`) |

Versão do Python em produção: **3.12.7** (definida no `render.yaml`).

---

## Pipeline e ciclo do lote

```mermaid
flowchart TD
    J["API Java<br/>POST /etl + X-ETL-Key<br/>{loteId, recebidas, linhas[]}"] --> A

    subgraph PY["analytics-python"]
        A["api.py<br/>confere a chave (hmac)<br/>valida o corpo (Pydantic)"] --> M["main.py<br/>processar_lote()"]
        M --> L["limpeza.py<br/>tratar()<br/>padroniza, descarta inválidas<br/>e gera avisos"]
        L --> C["analise.py<br/>calcular()<br/>resumo, dispersão,<br/>agrupamentos e correlação"]
        C --> I["insights.py<br/>gerar_insights()<br/>frases em português"]
        I --> B["banco.py<br/>salvar_dados()<br/>uma única transação"]
        M -. "qualquer exceção" .-> E["banco.py<br/>marcar_erro()"]
    end

    B --> DB[("PostgreSQL<br/>cliente · contrato<br/>estatistica_lote · upload_lote")]
    E --> DB
    B --> OK["200 {loteId, estatisticas}"]
    E --> ERR["500 + lote com status ERRO"]
```

**Ciclo de vida de um lote** (tabela `upload_lote`):

```mermaid
stateDiagram-v2
    [*] --> PROCESSANDO: Java cria o lote antes de chamar o Python
    PROCESSANDO --> PROCESSADO: Python gravou clientes, contratos e estatísticas
    PROCESSANDO --> ERRO: falha no Python (motivo em "mensagem")
    PROCESSANDO --> ERRO: Java não conseguiu falar com o Python
    PROCESSADO --> [*]
    ERRO --> [*]
```

1. A API Java cria o registro em `upload_lote` com status `PROCESSANDO` e chama `POST /etl` com o `loteId`.
2. `api.py` confere o cabeçalho `X-ETL-Key` com `hmac.compare_digest` (comparação em tempo constante) e valida o corpo com Pydantic.
3. `main.processar_lote()` chama, em ordem, `tratar()` → `calcular()` → `gerar_insights()` → `salvar_dados()`.
4. Se a limpeza descartar **todas** as linhas, o processamento para com erro: não existe lote vazio.
5. `salvar_dados()` grava clientes, contratos e o JSON de estatísticas e muda o lote para `PROCESSADO`, **tudo na mesma transação**: ou grava tudo, ou nada.
6. Se qualquer etapa lançar exceção, `marcar_erro()` grava status `ERRO` com a mensagem (até 2000 caracteres) e a API responde `500`.
7. Em caso de sucesso, o Python devolve `{loteId, estatisticas}`. O Java repassa essas estatísticas ao front.

---

## Limpeza e padronização (`limpeza.py`)

A função `tratar(linhas)` monta um `DataFrame`, troca os nomes em *camelCase* que vêm do Java pelos nomes da planilha (`codigoCliente` → `codigo_cliente`...) e trata cada coluna.

### Regras e exemplos (antes → depois)

Todos os exemplos abaixo são saídas reais das funções de `limpeza.py`, conferidas pelos testes automáticos.

| Dado | Regra | Antes | Depois |
|---|---|---|---|
| **Textos** | `limpar_texto`: converte para texto e remove espaços nas pontas; vazio/nulo vira `""` | `"  Campinas "` | `"Campinas"` |
| **Código do cliente** | Sem espaços nas pontas e em maiúsculas | `" cti001 "` | `"CTI001"` |
| **Consultor e nome do cliente** | `titulo`: junta espaços repetidos e põe a 1ª letra de cada palavra em maiúscula | `"  ANA   SOUZA "` | `"Ana Souza"` |
| **Preposições** | `de`, `da`, `do`, `das`, `dos` e `e` ficam em minúsculo, **exceto** quando são a 1ª palavra | `"maria de souza"` | `"Maria de Souza"` |
| | | `"loja do bairro"` | `"Loja do Bairro"` |
| | | `"joão dos santos e silva"` | `"João dos Santos e Silva"` |
| | | `"DE PAULA"` | `"De Paula"` |
| **Segmento (sinônimos)** | Dicionário `SEGMENTOS`, sem diferenciar maiúsculas | `"IND."`, `"industria"` | `"Indústria"` |
| | | `"comercio"` | `"Comércio"` |
| | | `"servicos"` / `"saude"` / `"educacao"` | `"Serviços"` / `"Saúde"` / `"Educação"` |
| | | `"TI"`, `"tecnologia"` | `"Tecnologia"` |
| | | `"FINANCEIRO"` / `"publico"` | `"Financeiro"` / `"Público"` |
| **Segmento composto** | Separa por `/`, padroniza cada parte e junta com `" / "` | `"IND. / Comercio"` | `"Indústria / Comércio"` |
| **Segmento fora do dicionário** | Só ajusta maiúsculas (não descarta) | `"agro"` | `"Agro"` |
| **Nível** | Sem espaços e em maiúscula | `"a"` | `"A"` |
| **Serviços** | Separa por `;`, tira espaços, descarta itens vazios e **remove repetidos** (sem diferenciar maiúsculas; fica a 1ª grafia) | `" Firewall ; ;Backup;firewall"` | `["Firewall", "Backup"]` |
| **Faturamento** | `parse_numero`: número passa direto. Em texto, remove `R$`, `%` e espaços; quando há ponto **e** vírgula, o último símbolo é o decimal | `"R$ 1.850.000,50"` | `1850000.5` |
| | Só pontos em grupos de 3 dígitos = separador de milhar | `"1.850.000"` | `1850000.0` |
| | Ponto único com decimais = separador decimal | `"1850000.50"` | `1850000.5` |
| | Texto que não vira número → `NaN` (a linha é descartada) | `"abc"` | `NaN` |
| **Data** | `parse_data`: tenta `AAAA-MM-DD` (com ou sem hora) e depois `DD/MM/AAAA` | `"2025-01-05"` | `2025-01-05` |
| | Formato brasileiro sempre com o **dia primeiro** | `"05/01/2025"` | `2025-01-05` (5 de janeiro) |
| | Data inexistente → `NaT` + aviso `Data inválida para <cliente>` | `"31/02/2025"` | `NaT` |
| **Cidade e UF** | Usa as colunas `cidade` e `uf`; no formato antigo `cidadeUf`, separa pela `/` | `"Campinas / sp"` | cidade `"Campinas"`, uf `"SP"` |

### Colunas derivadas

| Coluna | Como é calculada | Exemplo |
|---|---|---|
| `mes_contratacao` | Ano e mês da data (`AAAA-MM`); vazio se a data for inválida | `2025-01-15` → `"2025-01"` |
| `servicos_quantidade` | Quantidade de serviços (já sem repetidos) | `["Firewall", "Backup"]` → `2` |

> No fluxo real, as datas chegam do Java sempre em `AAAA-MM-DD` e o faturamento chega como número. Os formatos brasileiros (`R$ 1.850.000,50`, `05/01/2025`) importam principalmente na rota `/testar`.

---

## Regras de descarte

O sistema recusa linhas em **três barreiras**. O Python é a **última**: mesmo que algo inválido passe pelo front e pelo Java (por exemplo, numa chamada direta à API), ele não vai para o banco.

**No Python** (`tratar()`), uma linha é **descartada** quando:

| Regra | Exemplo descartado |
|---|---|
| `codigo_cliente`, `nome_cliente`, `consultor` ou `segmento` vazio | consultor `""` |
| Nível diferente de A, B ou C | `"D"` |
| Faturamento não numérico, zero ou negativo | `"abc"`, `0`, `-5` |
| Nenhum serviço informado | `" ; ; "` |
| Código repetido no mesmo lote (fica a 1ª ocorrência) | segundo `CTI001` |

Cada descarte vira um aviso no JSON (`avisos`), com o código e os motivos:

```
Linha descartada (CTI009): nível 'D' inválido
Linha descartada (CTI010): faturamento inválido
```

Data inválida **não** descarta a linha: o cliente entra nas estatísticas, mas sem mês de contratação, e gera o aviso `Data inválida para <cliente>`.

**Onde cada regra é aplicada nas três camadas:**

| Regra | Front (navegador) | Java (servidor) | Python |
|---|---|---|---|
| Coluna obrigatória ausente no cabeçalho | Bloqueia o arquivo | | |
| Campo obrigatório vazio | Linha fica de fora | `@NotBlank` / `@NotNull` → `400` | Descarta |
| Código de cliente repetido | As duas linhas ficam de fora | `400` | Descarta a repetida |
| Nível diferente de A, B ou C | Linha fica de fora | `@Pattern("[ABC]")` → `400` | Descarta |
| Faturamento não numérico, zero ou negativo | Linha fica de fora | `@Positive` → `400` | Descarta |
| Data inválida | Linha fica de fora | `LocalDate` inválida → `400` | Aviso |
| UF com mais ou menos de 2 letras | Linha fica de fora | `@Pattern` → `400` | |
| E-mail em formato inválido | Linha fica de fora | | |
| Espaços extras, segmento escrito diferente | Corrige e avisa (não bloqueia) | Corrige | Corrige |
| Falha inesperada no processamento | | Marca o lote `ERRO` e responde `502` | Marca o lote `ERRO` e responde `500` |

---

## Estatísticas (`analise.py`)

`calcular(df)` devolve um dicionário que é gravado como JSON em `estatistica_lote.resultado`. Os cálculos de faturamento usam só valores numéricos válidos.

### Resumo do faturamento (`resumo`)

Valores reais para a amostra [`amostras/clientes_exemplo.json`](amostras/clientes_exemplo.json) (faturamentos: 980.000, 1.850.000 e 2.300.000):

| Estatística | Campo no JSON | Como é calculada | Amostra |
|---|---|---|---|
| Total de clientes | `totalClientes` | `len(df)` | 3 |
| Faturamento total | `totalFaturamento` | `sum()` | R$ 5.130.000,00 |
| **Média** | `media` | `mean()` = soma ÷ quantidade | R$ 1.710.000,00 |
| **Mediana** | `mediana` | `median()`: valor do meio com os dados ordenados | R$ 1.850.000,00 |
| **Desvio padrão** | `desvioPadrao` | `std(ddof=1)`, desvio **amostral** (divide por n − 1); `0` com 1 cliente | R$ 671.043,96 |
| Mínimo / máximo | `minimo` / `maximo` | `min()` / `max()` | R$ 980.000,00 / R$ 2.300.000,00 |
| **Amplitude** | `amplitude` | `maximo − minimo` | R$ 1.320.000,00 |
| **1º quartil (Q1)** | `quartil1` | `quantile(0.25)`: 25% dos clientes faturam até esse valor | R$ 1.415.000,00 |
| **3º quartil (Q3)** | `quartil3` | `quantile(0.75)`: 75% dos clientes faturam até esse valor | R$ 2.075.000,00 |
| Intervalo interquartil | `intervaloInterquartil` | `Q3 − Q1`: faixa dos 50% centrais | R$ 660.000,00 |
| **Coeficiente de variação** | `coeficienteVariacao` | `desvioPadrao ÷ media × 100`, em **porcentagem** | 39,24% |
| Linhas recebidas / válidas | `linhasRecebidas`, `linhasValidas` | Linhas da planilha (enviado pelo Java) / linhas que sobraram após o descarte | 3 / 3 |

Os quartis usam a interpolação linear padrão do pandas.

**Como ler os números:**

- **Média × mediana:** na amostra, a média (1,71 mi) é **menor** que a mediana (1,85 mi), porque um cliente bem menor (980 mil) puxa a média para baixo. Quando a média fica bem **acima** da mediana, poucos clientes grandes concentram o faturamento.
- **Coeficiente de variação:** mede a dispersão em relação à média. As frases do dashboard usam: abaixo de 15% = baixa, de 15% a 30% = moderada, acima de 30% = alta. Na amostra (39,24%), os clientes têm faturamentos bem diferentes entre si.

### Correlação (`correlacao`)

Mede se clientes com **mais serviços contratados** têm **faturamento maior**, usando o SciPy:

| Campo | Cálculo | Amostra |
|---|---|---|
| `pearson` | `scipy.stats.pearsonr`: relação **linear** entre `servicos_quantidade` e `faturamento_anual` | 0,7614 |
| `spearman` | `scipy.stats.spearmanr`: relação de **ordem** (menos sensível a valores extremos) | 0,866 |
| `interpretacao` | Força pelo valor absoluto de Pearson: < 0,1 inexistente, < 0,3 fraca, < 0,7 moderada, ≥ 0,7 forte; e o sentido (positiva ou negativa) | "Correlação forte e positiva..." |

Com menos de 3 clientes, ou se todos tiverem o mesmo faturamento ou a mesma quantidade de serviços, a correlação não é definida: os coeficientes ficam `null` e a interpretação diz "Dados insuficientes".

> Com só 3 clientes, a correlação da amostra serve para demonstrar o cálculo. Ela só ganha valor estatístico com mais dados.

### Agrupamentos

| Campo | Conteúdo | Ordenação |
|---|---|---|
| `porSegmento` | `[{segmento, clientes}]` | Mais clientes primeiro |
| `porNivel` | `[{nivel, clientes}]` | Mais clientes primeiro |
| `porConsultor` | `[{consultor, clientes}]` | Mais clientes primeiro |
| `porServico` | `[{servico, clientes}]`, quantos clientes contrataram cada serviço | Mais frequente primeiro |
| `porMes` | `[{mes, contratos}]`, contratações por mês | Cronológica |
| `topClientes` | `[{codigoCliente, nomeCliente, faturamentoAnual}]`, até 10 | Maior faturamento primeiro |

---

## Frases de análise (`insights.py`)

`gerar_insights()` transforma as estatísticas em frases em português, com valores em reais e plural correto. Saída real para a amostra:

```
Foram analisados 3 clientes, com faturamento total de R$ 5.130.000,00.
O faturamento médio anual por cliente é R$ 1.710.000,00 e a mediana é R$ 1.850.000,00.
O coeficiente de variação é 39,2%, o que indica dispersão alta do faturamento entre os clientes.
O segmento Indústria / Comércio concentra 1 cliente.
O nível A é o mais frequente, com 1 cliente.
O serviço Firewall aparece em 2 contratos.
Correlação forte e positiva entre a quantidade de serviços e o faturamento (Pearson 0,76).
```

| Frase | Quando aparece |
|---|---|
| Quantidade de clientes e faturamento total | Sempre que há clientes |
| Média e mediana | Sempre que há clientes |
| "A média está acima/abaixo da mediana..." | Quando a diferença passa de 10% |
| Coeficiente de variação e nível de dispersão | Com 2 ou mais clientes |
| Segmento com mais clientes, nível mais frequente, serviço mais contratado | Sempre que há dados |
| Correlação entre serviços e faturamento | Quando a correlação pôde ser calculada |

O JSON final também leva `insights` (as frases) e `avisos` (linhas descartadas e datas inválidas).

---

## Gravação no banco (`banco.py`)

`banco.py` é o **único módulo que acessa o banco**.

| Tabela | O que é gravado |
|---|---|
| `cliente` | Uma linha por cliente válido, ligada ao `lote_id` |
| `contrato` | Uma linha **por serviço** de cada cliente (cliente com `Firewall;Backup` gera 2 contratos), ligada ao cliente e ao lote |
| `estatistica_lote` | O JSON completo de estatísticas + `gerado_em`; é daqui que o dashboard lê |
| `upload_lote` | Só o status: `PROCESSADO` (e `mensagem` limpa) ou `ERRO` com o motivo |

Detalhes de implementação:

- **Uma transação por lote** (`engine.begin()`): clientes, contratos, estatísticas e status são confirmados juntos.
- **Inserção em lote**: os clientes são inseridos num único comando com `RETURNING id`, e os contratos em outro, em vez de um `INSERT` por linha.
- **Engine compartilhado** por processo (`get_engine()`), com *pool* de 3 conexões (+2 extras), `pool_pre_ping` e `pool_recycle=240` s. Isso evita reabrir conexões SSL e lida com o Neon "dormindo".
- **Schema garantido**: na primeira gravação, `garantir_schema()` cria as tabelas que faltarem (`metadata.create_all`) e adiciona colunas novas em bancos antigos (`ALTER TABLE ... ADD COLUMN`). A estrutura oficial é o `schema.sql` do Java. [`database/schema.sql`](database/schema.sql) tem as mesmas tabelas analíticas, para consulta ou criação manual.
- **Conexão preguiçosa**: o serviço só conecta ao banco quando recebe o primeiro lote, então sobe mesmo com o banco fora do ar.

---

## API

| Método | Rota | Chave `X-ETL-Key` | Função |
|---|---|---|---|
| `GET` | `/saude` (e `/`) | não | Health check: `{"status":"ok"}` |
| `POST` | `/etl` | **sim** | Processa e **grava** um lote enviado pela API Java |
| `POST` | `/testar` | não | Processa uma lista de linhas e devolve as estatísticas **sem gravar** no banco (usada na demonstração pelo Swagger) |

### `POST /etl`

**Corpo** (modelo Pydantic `LoteEntrada`):

| Campo | Tipo | Regra | Descrição |
|---|---|---|---|
| `loteId` | inteiro (opcional) | > 0 | Id do lote criado pelo Java em `upload_lote`. Se omitido (teste pelo Swagger), o Python cria um lote novo |
| `arquivoNome` | texto (opcional) | até 255 | Nome do lote criado quando `loteId` é omitido (padrão `teste-swagger`) |
| `recebidas` | inteiro | ≥ 0 | Total de linhas da planilha original (vira `resumo.linhasRecebidas`) |
| `linhas` | lista de objetos | ao menos 1 | Linhas validadas, com as chaves do `ClienteDTO` (`codigoCliente`, `nomeCliente`, `consultor`, `segmento`, `nivelCliente`, `faturamentoAnual`, `servicosContratados`, `dataContratacao`, `cidade`, `uf`) |

**Respostas:**

| Código | Situação |
|---|---|
| `200` | `{"loteId": 12, "estatisticas": {...}}` |
| `401` | `X-ETL-Key` ausente ou diferente de `ETL_API_KEY` |
| `409` | O lote não existe ou já foi processado (nada é gravado e o lote não muda) |
| `422` | Corpo inválido (`loteId` ≤ 0, `linhas` vazia...) ou todas as linhas descartadas (o lote fica com status `ERRO` e o motivo) |
| `500` | Falha inesperada (ex.: banco fora do ar); o lote fica com status `ERRO` |
| `503` | `ETL_API_KEY` não configurada no serviço Python |

### `POST /testar`

Recebe **a lista de linhas** direto (sem `loteId`) e devolve o mesmo JSON de estatísticas, sem tocar no banco. Serve para conferir mudanças na limpeza ou nos cálculos.

```bash
curl -X POST http://localhost:8000/testar \
     -H "Content-Type: application/json" \
     -d @amostras/clientes_exemplo.json
```

Pelo Swagger (`/docs`): abra `POST /testar`, clique em **Try it out** e **Execute**. O exemplo já vem preenchido com 3 linhas válidas e 3 inválidas (nível `D`, faturamento negativo, código repetido); a resposta mostra as estatísticas e, em `avisos`, o motivo de cada descarte.

---

## Estrutura dos arquivos

```
analytics-python/
├── api.py                  # rotas FastAPI, modelo Pydantic e verificação da chave
├── main.py                 # processar_lote() (com banco) e processar_json() (sem banco)
├── limpeza.py              # limpeza, padronização e descarte com pandas
├── analise.py              # estatísticas, agrupamentos e correlação (pandas + SciPy)
├── insights.py             # frases de análise
├── banco.py                # tabelas SQLAlchemy, engine, gravação e marcação de erro
├── config.py               # lê o .env e monta a URL de conexão (postgresql+psycopg)
├── requirements.txt        # dependências
├── .env.example            # modelo das variáveis de ambiente
├── amostras/
│   └── clientes_exemplo.json   # 3 clientes de exemplo, com dados "sujos" de propósito
├── database/
│   └── schema.sql          # tabelas analíticas (referência / criação manual)
└── tests/
    └── test_pipeline.py    # testes automáticos (unittest + SQLite em memória)
```

| Arquivo | Funções principais |
|---|---|
| `api.py` | `saude()`, `receber_etl()`, `testar()`, `validar_chave_etl()` |
| `main.py` | `processar_lote(lote_id, linhas, recebidas=)`, `processar_json(linhas)`, `main()` |
| `limpeza.py` | `tratar()`, `limpar_texto()`, `titulo()`, `padronizar_segmento()`, `padronizar_servicos()`, `parse_numero()`, `parse_data()` |
| `analise.py` | `calcular()`, `_contagem()`, `_correlacao()`, `interpretar_correlacao()` |
| `insights.py` | `gerar_insights()`, `brl()`, `plural()` |
| `banco.py` | `get_engine()`, `garantir_schema()`, `salvar_dados()`, `marcar_erro()`, `reservar_lote()` (usada nos testes) |
| `config.py` | `get_database_url()` |

---

## Configuração e execução

```bash
cd SYNAPSE/CienciaD/analytics-python
python -m venv .venv
.venv\Scripts\activate              # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env              # Linux/macOS: cp .env.example .env
```

| Variável | Exemplo | Descrição |
|---|---|---|
| `DB_HOST` | `ep-nome-123.sa-east-1.aws.neon.tech` | Servidor do banco (no Neon, o host da string de conexão) |
| `DB_PORT` | `5432` | Porta |
| `DB_NAME` | `neondb` | Nome do banco (o mesmo do Java) |
| `DB_USER`, `DB_PASSWORD` | | Credenciais |
| `DB_SSLMODE` | `require` | `require` para Neon e Azure; `disable` para PostgreSQL local sem SSL |
| `ETL_API_KEY` | `openssl rand -hex 32` | Chave exigida em `X-ETL-Key`; **igual** ao `ETL_API_KEY` do Java |

Rodar:

```bash
uvicorn api:app --port 8000            # use --reload durante o desenvolvimento
```

Em produção (Render), o comando é `uvicorn api:app --host 0.0.0.0 --port $PORT`, definido no `render.yaml` da raiz.

---

## Testes

```bash
# testes automáticos: não precisam de PostgreSQL (usam SQLite em memória)
python -m unittest discover -s tests -v

# roda limpeza + estatísticas + frases na amostra e imprime o JSON (sem banco)
python main.py
```

| Teste | O que verifica |
|---|---|
| `test_api_de_saude_e_teste_nao_persistente` | `/saude` responde `ok`; `/testar` processa 3 clientes sem gravar |
| `test_etl_exige_chave` | Chave errada → `401` |
| `test_nao_reprocessa_lote_inexistente_ou_ja_processado` | Lote inexistente ou já `PROCESSADO` é recusado e continua `PROCESSADO` |
| `test_lote_sem_linhas_validas_fica_com_erro` | Sem nenhuma linha válida, o lote fica `ERRO` |
| `test_processa_dados_para_o_contrato_do_dashboard` | Total de R$ 5.130.000, 3 segmentos, nível `A` em 1º, `Firewall` como serviço mais frequente, primeiro mês `2025-01`, `CTI003` como maior cliente e frases geradas |
| `test_processa_e_persiste_lote_completo` | Lote termina `PROCESSADO`, com 3 clientes e 7 contratos gravados e a média salva no JSON igual à calculada |
| `test_nomes_mantem_preposicoes_em_minusculo` | `Maria de Souza`, `Loja do Bairro`, `De Paula` |
| `test_valores_em_varios_formatos` | `R$ 1.850.000,50`, `1.850.000`, `1850000.50`, número e texto inválido |
| `test_datas_iso_e_brasileira` | `2025-01-05` e `05/01/2025` dão a mesma data; `31/02/2025` é inválida |
| `test_servicos_sem_repeticao_e_sinonimo_ti` | Serviços repetidos removidos; `TI` → `Tecnologia` |
| `test_descarta_linhas_invalidas` | Código duplicado, nível `D` e faturamento negativo são descartados com aviso |
| `test_medidas_de_dispersao` | Amplitude, Q1, Q3, intervalo interquartil e coeficiente de variação da amostra |
| `test_correlacao_com_scipy` | Pearson calculado e interpretação gerada |

Resultado atual: **13 testes, 0 falhas**.
