<div align="center">

# Blinsights · CTI Insights

**Sistema web que transforma a planilha de clientes da Provedor CTI em indicadores, gráficos e análises.**

![Vue 3](https://img.shields.io/badge/Front--end-Vue%203-42b883?style=for-the-badge)
![Spring Boot](https://img.shields.io/badge/Back--end-Spring%20Boot-6DB33F?style=for-the-badge)
![FastAPI](https://img.shields.io/badge/Dados-FastAPI-009688?style=for-the-badge)
![PostgreSQL](https://img.shields.io/badge/Banco-PostgreSQL-336791?style=for-the-badge)

Projeto Integrador · SENAI · 2º semestre de 2026

</div>

---

## Sumário

1. [O que é o projeto](#o-que-é-o-projeto)
2. [Papel de cada pasta](#papel-de-cada-pasta)
3. [Arquitetura](#arquitetura)
4. [Caminho de uma planilha](#caminho-de-uma-planilha)
5. [Banco de dados](#banco-de-dados)
6. [Endereços de produção](#endereços-de-produção)
7. [Como rodar no computador](#como-rodar-no-computador)
8. [Variáveis de ambiente](#variáveis-de-ambiente)
9. [Testes](#testes)
10. [Documentação de cada camada](#documentação-de-cada-camada)
11. [Autoria](#autoria)

---

## O que é o projeto

A Provedor CTI controla a carteira de clientes em planilhas de Excel preenchidas à mão. O mesmo segmento aparece escrito de vários jeitos (`IND.`, `industria`, `Indústria`), nomes de consultor chegam em minúsculas ou com espaços sobrando e não existe uma forma rápida de responder perguntas como "qual segmento concentra mais clientes?" ou "qual o faturamento médio da carteira?".

O **Blinsights** resolve isso em três passos:

1. **Enviar e conferir:** o usuário escolhe a planilha (`.xlsx`, `.xls` ou `.csv`). O navegador lê o arquivo, padroniza e valida cada linha e monta um relatório de erros por linha e coluna.
2. **Validar de novo e processar:** só as linhas sem erro seguem para a API em Java, que valida tudo outra vez e repassa ao serviço em Python. O Python limpa os dados, calcula as estatísticas, gera frases de análise e grava tudo no PostgreSQL.
3. **Analisar:** o dashboard mostra indicadores, gráficos, os maiores clientes e as análises do lote escolhido.

Além disso, o sistema tem controle de acesso: quem se cadastra fica **pendente** até um administrador aprovar a conta.

> A tela inicial e o login usam a marca visual **Synapse**. Por isso essa palavra aparece no nome da pasta `SYNAPSE/` e no título da API Python.

---

## Papel de cada pasta

```
Blinsights/
├── README.md                     ← você está aqui
├── render.yaml                   # Blueprint do Render: cria a API Java e o serviço Python
└── SYNAPSE/
    ├── FrontEnd/                 # interface web: Vue 3, Vite, Pinia, Vue Router, Axios, Tailwind, Chart.js
    ├── BackEnd/                  # API REST: Java + Spring Boot, segurança JWT, validação, chamada ao Python
    ├── CienciaD/
    │   └── analytics-python/     # ETL e estatística: FastAPI, pandas, SQLAlchemy
    └── docs/
        └── DEPLOY.md             # passo a passo do deploy (banco, Render e Vercel)
```

| Pasta | Responsabilidade | Fala com | Acessa o banco? |
|---|---|---|---|
| [`SYNAPSE/FrontEnd/`](SYNAPSE/FrontEnd/README.md) | Telas, login e cadastro, leitura e 1ª validação da planilha, relatório de erros, dashboard, gestão de contas | Somente a API Java | **Não** |
| [`SYNAPSE/BackEnd/`](SYNAPSE/BackEnd/README.md) | Autenticação e autorização (JWT), 2ª validação no servidor, abertura do lote, chamada ao Python, leitura dos dados do dashboard | Banco e serviço Python | Sim: grava `usuario` e o controle do lote (`upload_lote`); lê as estatísticas |
| [`SYNAPSE/CienciaD/analytics-python/`](SYNAPSE/CienciaD/analytics-python/README.md) | Limpeza, padronização, estatísticas, frases de análise e gravação dos dados analíticos | Somente o banco | Sim: grava `cliente`, `contrato` e `estatistica_lote` |

Cada camada tem uma responsabilidade:

- o **front** cuida da experiência do usuário;
- o **Java** decide **quem pode fazer o quê** e **o que pode entrar**;
- o **Python** descobre **o que os dados dizem**.

---

## Arquitetura

```mermaid
flowchart LR
    U(("Usuário"))

    subgraph Vercel
        F["FrontEnd<br/>Vue 3 + Pinia + Axios"]
    end

    subgraph Render
        J["BackEnd<br/>Spring Boot · porta 8080<br/>(Docker)"]
        P["analytics-python<br/>FastAPI · porta 8000"]
    end

    DB[("PostgreSQL<br/>Neon ou Azure")]

    U -->|"navegador"| F
    F -->|"HTTPS + JSON<br/>Authorization: Bearer &lt;token JWT&gt;"| J
    J -->|"POST /etl<br/>cabeçalho X-ETL-Key"| P
    J -->|"JDBC (Spring Data JPA + JdbcTemplate)<br/>usuario · upload_lote · leitura do dashboard"| DB
    P -->|"SQLAlchemy + psycopg<br/>cliente · contrato · estatistica_lote · upload_lote"| DB
```

**Regras da arquitetura**

- O **front nunca acessa o banco** e nunca chama o Python. Toda requisição passa pela API Java, que confere o token.
- O **Python não fica exposto ao usuário**. A rota que grava no banco (`POST /etl`) só aceita o cabeçalho `X-ETL-Key` igual à chave combinada com o Java. A rota `/testar` é pública porque só calcula e não grava nada (serve para demonstrar o ETL no Swagger sem expor a chave).
- Os dois serviços de back-end usam **o mesmo banco PostgreSQL**. As tabelas são criadas pelo `schema.sql` do Java toda vez que ele sobe (o script só usa `CREATE TABLE IF NOT EXISTS`, então pode rodar sempre). O Python também confere se as tabelas dele existem antes de gravar.
- Senhas do banco, a chave do JWT e a chave do ETL ficam em **variáveis de ambiente** (`.env` local ou painel da nuvem), nunca no Git.

---

## Caminho de uma planilha

```mermaid
sequenceDiagram
    autonumber
    actor U as Usuário
    participant F as FrontEnd (Pinia)
    participant J as BackEnd (Spring)
    participant P as analytics-python
    participant DB as PostgreSQL

    U->>F: escolhe ou arrasta a planilha
    F->>F: lê com SheetJS, padroniza e valida linha a linha
    F->>J: POST /api/clientes/validar (só as linhas sem erro)<br/>cabeçalhos X-File-Name e X-Total-Linhas
    J->>J: Bean Validation (@Valid) + ClienteValidacaoService
    J->>DB: cria upload_lote com status PROCESSANDO
    J->>P: POST /etl {loteId, recebidas, linhas[]} + X-ETL-Key
    P->>P: limpeza.py → analise.py → insights.py
    P->>DB: grava cliente, contrato e estatistica_lote
    P->>DB: lote → PROCESSADO (ou ERRO com o motivo)
    P-->>J: 200 {loteId, estatisticas}
    J-->>F: 200 {loteId, arquivoNome, totalLinhas, linhasValidas, estatisticas}
    U->>F: abre o relatório e o dashboard
    F->>J: GET /api/dashboard?loteId=
    J->>DB: lote PROCESSADO + JSON de estatísticas
    J-->>F: {lote, geradoEm, estatisticas}
```

A planilha passa por **três barreiras**:

| Onde | Para quê | O que acontece com o que está errado |
|---|---|---|
| Navegador (Pinia) | O usuário vê o erro na hora, sem esperar o servidor | A linha fica de fora do envio e aparece no relatório |
| API Java | O navegador pode ser burlado (DevTools, Postman). O servidor só confia no que ele mesmo conferiu | O envio inteiro é recusado com `400` e a mensagem do campo |
| Python | Última proteção antes de gravar: padroniza, converte tipos e descarta o que ainda estiver inválido | A linha é descartada com um aviso; se o processamento falhar, o lote fica com status `ERRO` e o motivo |

> A lista de segmentos aceitos e seus sinônimos (`IND.` → Indústria, `TI` → Tecnologia...) é a mesma nas três camadas: `FrontEnd/src/store/Uploadstore.js`, `BackEnd/.../ClienteValidacaoService.java` e `analytics-python/limpeza.py`. Ao mudar uma, mude as três.

---

## Banco de dados

```mermaid
erDiagram
    UPLOAD_LOTE ||--o{ CLIENTE : "origina"
    UPLOAD_LOTE ||--o{ CONTRATO : "origina"
    UPLOAD_LOTE ||--o| ESTATISTICA_LOTE : "gera"
    CLIENTE ||--o{ CONTRATO : "possui"

    USUARIO {
        bigint id PK
        varchar nome
        varchar email UK
        varchar senha "hash BCrypt"
        varchar matricula
        varchar turma
        varchar perfil "USER ou ADMIN"
        varchar status "PENDENTE, APROVADO ou BLOQUEADO"
    }
    UPLOAD_LOTE {
        bigint id PK
        varchar arquivo_nome
        timestamptz enviado_em
        varchar status "PROCESSANDO, PROCESSADO ou ERRO"
        int total_linhas
        int linhas_validas
        text mensagem "motivo do erro"
    }
    CLIENTE {
        bigint id PK
        bigint lote_id FK
        varchar codigo_cliente
        varchar nome_cliente
        varchar consultor
        varchar segmento
        varchar nivel_cliente "A, B ou C"
        numeric faturamento_anual
        varchar cidade
        varchar uf
        date data_contratacao
        varchar mes_contratacao "AAAA-MM"
    }
    CONTRATO {
        bigint id PK
        bigint cliente_id FK
        bigint lote_id FK
        text servicos_contratados "um serviço por linha"
        date data_contratacao
    }
    ESTATISTICA_LOTE {
        bigint lote_id PK "também FK para upload_lote"
        timestamptz gerado_em
        json resultado "JSON calculado pelo Python"
    }
```

| Tabela | Quem cria a estrutura | Quem grava os dados |
|---|---|---|
| `usuario` | `schema.sql` (Java) | **Java**: cadastro, aprovação, bloqueio, troca de perfil e exclusão |
| `upload_lote` | `schema.sql` (Java) | **Java** cria o lote como `PROCESSANDO` e marca `ERRO` se o Python falhar. **Python** muda para `PROCESSADO` ou `ERRO` |
| `cliente`, `contrato`, `estatistica_lote` | `schema.sql` (Java) e `banco.py` (Python) | **Python**, a cada planilha processada |

Cada envio de planilha vira um **lote**. Os clientes e contratos ficam ligados ao lote que os trouxe. O dashboard abre no lote processado mais recente, e os anteriores podem ser escolhidos numa lista.

> As tabelas `cliente` e `contrato` têm algumas colunas antigas, mantidas para compatibilidade com bancos criados por versões anteriores e hoje sem uso (`cliente.nome`, `email`, `consultor_id`; `contrato.data_inicio`, `data_fim`, `valor`, `servico_id`). O diagrama mostra só as colunas usadas.

---

## Endereços de produção

| Serviço | Plataforma | Endereço |
|---|---|---|
| Aplicação (FrontEnd) | Vercel | https://blinsights.vercel.app |
| API Java · health check | Render (`blinsights-api`, Docker) | https://blinsights-api.onrender.com/api/health |
| API Python · health check | Render (`blinsights-etl`) | https://blinsights-etl.onrender.com/saude |
| API Python · Swagger | Render | https://blinsights-etl.onrender.com/docs |
| API Python · ReDoc | Render | https://blinsights-etl.onrender.com/redoc |
| Código-fonte | GitHub | https://github.com/camillobia/Blinsights |

Os dois health checks respondem `{"status":"ok"}`. No plano gratuito do Render os serviços "dormem" depois de uns 15 minutos parados, e a primeira chamada pode levar de 30 segundos a mais de 1 minuto. Por isso o front espera até 60 segundos por resposta.

O passo a passo do deploy (banco, firewall do Azure, Render e Vercel) está em [`SYNAPSE/docs/DEPLOY.md`](SYNAPSE/docs/DEPLOY.md).

---

## Como rodar no computador

### Pré-requisitos

| Ferramenta | Versão | Usada por |
|---|---|---|
| Git | qualquer | clonar o repositório |
| JDK | 21 (recomendado; o `pom.xml` exige no mínimo 17) | BackEnd. O Maven Wrapper (`mvnw`) baixa o Maven sozinho |
| Python | 3.12 (é a versão usada no Render; 3.10+ funciona) | analytics-python |
| Node.js | 20.19+ ou 22.12+ (exigência do Vite 8), com npm | FrontEnd |
| PostgreSQL | 14+, local ou na nuvem (Neon ou Azure) | Java e Python |

```bash
git clone https://github.com/camillobia/Blinsights.git
cd Blinsights/SYNAPSE
```

### Ordem de execução

Suba **nesta ordem**, cada serviço em um terminal:

```mermaid
flowchart LR
    A["1 · Banco<br/>PostgreSQL"] --> B["2 · Python<br/>:8000"] --> C["3 · Java<br/>:8080"] --> D["4 · Front<br/>:5173"]
```

**1. Banco de dados.** Tenha um banco PostgreSQL vazio e anote servidor, porta, nome do banco, usuário e senha. Não precisa criar tabelas: o Java cria todas ao subir.

```sql
CREATE DATABASE blinsights;
```

No Neon, o banco já vem criado (normalmente `neondb`). Pegue os dados na string de conexão do painel.

**2. Python (ETL)** · porta 8000

```bash
cd CienciaD/analytics-python
python -m venv .venv
.venv\Scripts\activate                 # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                 # Linux/macOS: cp .env.example .env
# preencha DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD, DB_SSLMODE e ETL_API_KEY
uvicorn api:app --port 8000
```

Confira em http://localhost:8000/saude. Para um PostgreSQL local sem SSL, use `DB_SSLMODE=disable`.

**3. Java (API)** · porta 8080

```bash
cd BackEnd
copy .env.example .env                 # Linux/macOS: cp .env.example .env
# preencha DB_URL, DB_USER, DB_PASSWORD, JWT_SECRET, ETL_URL, ETL_API_KEY, ADMIN_EMAIL e ADMIN_PASSWORD

.\mvnw.cmd spring-boot:run             # Windows
./mvnw spring-boot:run                 # Linux/macOS
```

Rode o comando **de dentro da pasta `BackEnd`**: o Spring procura o arquivo `.env` na pasta onde o comando é executado. Espere `Started BackEndApplication` e confira em http://localhost:8080/api/health.

Na primeira subida o Java:

1. executa o `schema.sql` e cria as tabelas;
2. cria o usuário administrador com `ADMIN_EMAIL` e `ADMIN_PASSWORD`.

**4. Front-end** · porta 5173

```bash
cd FrontEnd
npm install
copy .env.example .env.local           # Linux/macOS: cp .env.example .env.local
# VITE_API_URL=http://localhost:8080/api
npm run dev
```

Abra http://localhost:5173, entre com o administrador e envie uma planilha. As colunas esperadas estão no [README do front-end](SYNAPSE/FrontEnd/README.md#planilha-esperada).

> **Por que o Python antes do Java?** O Java chama o Python logo depois de cada upload. Com o Python já no ar, o primeiro envio funciona de primeira. O Python só abre conexão com o banco quando recebe o primeiro lote, então não depende de o Java ter subido antes.

---

## Variáveis de ambiente

| Serviço | Arquivo local | Variáveis |
|---|---|---|
| FrontEnd | `SYNAPSE/FrontEnd/.env.local` | `VITE_API_URL` |
| BackEnd | `SYNAPSE/BackEnd/.env` | `DB_URL`, `DB_USER`, `DB_PASSWORD`, `DB_POOL_SIZE` (opcional), `JWT_SECRET`, `CORS_ALLOWED_ORIGINS`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `ETL_URL`, `ETL_API_KEY`, `PORT` (opcional) |
| analytics-python | `SYNAPSE/CienciaD/analytics-python/.env` | `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_SSLMODE`, `ETL_API_KEY` |

Três valores precisam **combinar** entre os serviços:

| Valor | Onde | Deve ser igual a |
|---|---|---|
| Chave do ETL | `ETL_API_KEY` (Java) | `ETL_API_KEY` (Python) |
| Endereço da API | `VITE_API_URL` (front) | URL pública do Java + `/api` |
| Origem do site | `CORS_ALLOWED_ORIGINS` (Java) | URL pública do front, com `https://` e sem `/` no fim |

Cada pasta tem um `.env.example` com todos os nomes. Os arquivos com valores reais (`.env`, `.env.local`) estão no `.gitignore`. No deploy, os mesmos nomes são cadastrados no painel da Vercel e do Render.

Para gerar os segredos (Git Bash ou WSL):

```bash
openssl rand -base64 48   # JWT_SECRET (mínimo 32 caracteres)
openssl rand -hex 32      # ETL_API_KEY (o mesmo valor no Java e no Python)
```

---

## Testes

```bash
# Os dois serviços estão no ar?
curl http://localhost:8080/api/health          # {"status":"ok"}
curl http://localhost:8000/saude               # {"status":"ok"}

# Testes automáticos do Python (usam SQLite em memória, não tocam no banco real)
cd SYNAPSE/CienciaD/analytics-python
python -m unittest discover -s tests -v

# Testes automáticos do Java (usam H2 em memória, não tocam no banco real)
cd SYNAPSE/BackEnd
./mvnw test                                    # Windows: .\mvnw.cmd test

# Rodar o ETL na amostra, sem banco e sem API (imprime o JSON de estatísticas)
cd SYNAPSE/CienciaD/analytics-python
python main.py
```

Resultado atual: **Python 13 testes** e **Java 18 testes**, todos passando.

Com a amostra [`amostras/clientes_exemplo.json`](SYNAPSE/CienciaD/analytics-python/amostras/clientes_exemplo.json) (3 clientes), o resultado esperado é:

| Indicador | Valor |
|---|---|
| Faturamento total | R$ 5.130.000,00 |
| Média / mediana | R$ 1.710.000,00 / R$ 1.850.000,00 |
| Desvio padrão (amostral) | R$ 671.043,96 |
| Amplitude | R$ 1.320.000,00 |
| Quartis Q1 / Q3 | R$ 1.415.000,00 / R$ 2.075.000,00 |
| Coeficiente de variação | 39,24% |
| Contratos gravados | 7 |

---

## Documentação de cada camada

| Camada | README | Conteúdo |
|---|---|---|
| Front-end | [`SYNAPSE/FrontEnd/README.md`](SYNAPSE/FrontEnd/README.md) | Telas, rotas, stores Pinia, Axios, validação da planilha, dashboard |
| Back-end | [`SYNAPSE/BackEnd/README.md`](SYNAPSE/BackEnd/README.md) | Pacotes, segurança JWT, endpoints, validação, integração com o Python |
| Ciência de dados | [`SYNAPSE/CienciaD/analytics-python/README.md`](SYNAPSE/CienciaD/analytics-python/README.md) | Pipeline do ETL, regras de limpeza, estatísticas, gravação no banco |
| Deploy | [`SYNAPSE/docs/DEPLOY.md`](SYNAPSE/docs/DEPLOY.md) | Banco, Render, Vercel e problemas comuns |

---

## Autoria

| | |
|---|---|
| Desenvolvimento | **Beatriz Lombardo Camillo** · [@camillobia](https://github.com/camillobia) |
| Orientação | Tatiana Aparecida de Almeida |
| Instituição | SENAI · Projeto Integrador, 2º semestre de 2026 |

Projeto acadêmico, desenvolvido para fins educacionais.
