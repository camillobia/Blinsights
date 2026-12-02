# Blinsights · Front-end

Interface web do Blinsights em **Vue 3**. O usuário entra no sistema, envia a planilha de clientes, vê na hora quais linhas têm problema e acompanha os indicadores da carteira num dashboard. O administrador também aprova e gerencia as contas.

**Aplicação (Vercel):** https://blinsights.vercel.app

## Sumário

1. [Stack](#stack)
2. [Funções da camada](#funções-da-camada)
3. [O front não acessa o banco](#o-front-não-acessa-o-banco)
4. [Por que validar no front (e por que isso não basta)](#por-que-validar-no-front-e-por-que-isso-não-basta)
5. [Estrutura de `src/`](#estrutura-de-src)
6. [Arquitetura: View → Store → Service → API](#arquitetura-view--store--service--api)
7. [Princípios usados](#princípios-usados)
8. [Mapa de arquivos por domínio](#mapa-de-arquivos-por-domínio)
9. [Rotas e controle de acesso](#rotas-e-controle-de-acesso)
10. [Pinia](#pinia)
11. [Axios](#axios)
12. [Planilha esperada](#planilha-esperada)
13. [Validação da planilha](#validação-da-planilha)
14. [Dashboard](#dashboard)
15. [Configuração, execução e build](#configuração-execução-e-build)

---

## Stack

| Pacote | Versão | Uso |
|---|---|---|
| [Vue 3](https://vuejs.org) | ^3.5 | Framework da interface; as telas usam **Composition API** com `<script setup>` |
| [Vite](https://vite.dev) | ^8.2 | Servidor de desenvolvimento e build de produção |
| [Pinia](https://pinia.vuejs.org) | ^4.0 | Estado global: sessão do usuário e planilha |
| [Vue Router](https://router.vuejs.org) | ^4.6 | Navegação entre telas e guarda de acesso |
| [Axios](https://axios-http.com) | ^1.21 | Comunicação com a API Java |
| [Tailwind CSS](https://tailwindcss.com) | ^4.3 (via `@tailwindcss/postcss`) | Estilização com classes utilitárias |
| [Chart.js](https://www.chartjs.org) | ^4.4 | Gráficos do dashboard |
| [SheetJS (`xlsx`)](https://sheetjs.com) | 0.20.2 | Leitura de `.xlsx`, `.xls` e `.csv` direto no navegador |

Fonte **Inter** (Google Fonts). Paleta principal: azul-marinho `#0E1B30`, verde `#0F6E56`, verde-claro `#3EA083` e vermelho `#E33838` para erros.

---

## Funções da camada

| Função | Tela | O que o usuário faz |
|---|---|---|
| **Login** | `/login` | Entra com e-mail e senha e recebe o token JWT |
| **Cadastro** | `/cadastro` | Cria a conta (nome, e-mail, senha, matrícula, turma); ela fica **pendente** até um administrador aprovar |
| **Leitura e validação da planilha** | `/sidebar/upload` | Arrasta ou escolhe o arquivo; o navegador lê, padroniza e valida cada linha |
| **Envio das linhas válidas** | `/sidebar/upload` | Logo após a leitura, só as linhas sem erro seguem para a API, com o nome do arquivo e o total de linhas |
| **Relatório de validação** | `/sidebar/relatorio` | Vê quantas linhas foram lidas, quantas estão válidas, os tipos de erro e cada ocorrência por linha e coluna |
| **Exportar relatório** | `/sidebar/upload` | Baixa o relatório de validação em CSV (resumo + todas as ocorrências), pronto para abrir no Excel |
| **Dashboard** | `/sidebar/dashboard` | Indicadores, 5 gráficos, frases de análise e os maiores clientes; escolhe entre os lotes já processados |
| **Gestão de contas** | `/admin/usuarios` | (só ADMIN) Aprova, bloqueia, promove a admin, rebaixa e exclui contas |

---

## O front não acessa o banco

O front-end **nunca** se conecta ao PostgreSQL e **nunca** chama o serviço Python. Ele só conversa com a API Java, por HTTPS, em `VITE_API_URL`:

```mermaid
flowchart LR
    N["Navegador<br/>(Vue)"] -->|"HTTPS + JSON<br/>Bearer token"| J["API Java"]
    J --> DB[("PostgreSQL")]
    J --> P["Python"]
    N -. "✗ sem acesso" .-> DB
    N -. "✗ sem acesso" .-> P
```

Por quê:

- **Credenciais**: para falar com o banco, o navegador precisaria da senha. Tudo o que vai para o navegador pode ser lido por qualquer pessoa.
- **Controle de acesso**: quem decide se o usuário pode enviar, ver ou administrar é o servidor, que confere o token a cada requisição.
- **Uma porta só**: com uma única API, as regras de negócio ficam num lugar e o front pode mudar sem mexer no banco.

---

## Por que validar no front (e por que isso não basta)

**Validar no navegador ajuda a usabilidade:**

- o usuário vê **na hora** que a linha 14 está sem consultor, sem esperar o servidor;
- o erro aparece **por linha e coluna**, com uma descrição em português;
- linhas com problema nem saem do computador, o que economiza rede e evita idas e voltas;
- falta de coluna no cabeçalho é detectada antes de qualquer envio.

**Mas não substitui a validação do servidor.** Qualquer pessoa pode abrir o DevTools, mudar o JavaScript ou mandar um JSON direto para a API pelo Postman. Por isso a API Java **valida tudo de novo** (Bean Validation + regras de negócio) e recusa o envio inteiro se algo estiver errado. No front, a validação é **conforto para o usuário**; no servidor, ela é **segurança**.

As regras do front e do Java são as mesmas (campos obrigatórios, código único, nível A/B/C, faturamento maior que zero, data válida, UF com duas letras). A diferença é **o que acontece no erro**: o front deixa só a linha de fora e explica o motivo, e o Java recusa o envio inteiro.

---

## Estrutura de `src/`

```
FrontEnd/
├── index.html               # página base; carrega a fonte Inter e o main.js
├── vite.config.js           # plugin do Vue
├── postcss.config.cjs       # Tailwind 4 via @tailwindcss/postcss
├── vercel.json              # build na Vercel + rewrite de SPA para index.html
├── .env.example             # modelo da variável VITE_API_URL
└── src/
    ├── main.js              # cria o app, registra Pinia e Router e inicia a store de sessão
    ├── App.vue              # só o <router-view />
    ├── style.css            # @import "tailwindcss"
    ├── assets/              # logo e imagens
    ├── router/
    │   └── index.js         # rotas e guarda de navegação
    ├── store/
    │   ├── Authstore.js     # sessão: token, usuário, login e logout
    │   └── Uploadstore.js   # planilha: leitura, padronização, validação e envio
    ├── services/
    │   └── api.js           # instância do Axios, interceptadores e funções de cada rota
    ├── utils/
    │   ├── planilha.js      # conversão de datas e de valores em reais
    │   └── relatorio.js     # geração e download do relatório de validação em CSV
    ├── views/               # telas (uma por rota)
    │   ├── Home.vue
    │   ├── Login.vue
    │   ├── Cadastro.vue
    │   ├── Upload.vue
    │   ├── Relatorio.vue
    │   ├── Dashboard.vue
    │   └── AdminUsuarios.vue
    └── components/          # peças reutilizáveis
        ├── InnerShell.vue
        ├── Sidemenu.vue
        ├── BaseChart.vue
        ├── DashboardMockup.vue
        ├── Header.vue       # (não usado atualmente)
        └── Footer.vue       # (vazio, não usado)
```

---

## Arquitetura: View → Store → Service → API

```mermaid
flowchart LR
    C["components/<br/>InnerShell, Sidemenu, BaseChart"] --> V
    V["views/<br/>telas"] --> S["store/ (Pinia)<br/>Authstore · Uploadstore"]
    V -->|"telas simples<br/>(dashboard, admin, cadastro)"| A
    S --> A["services/api.js<br/>Axios"]
    A -->|"Authorization: Bearer &lt;token&gt;"| B["API Java<br/>/api/..."]
    R["router/index.js"] -. "lê a sessão salva<br/>(cti-sessao)" .-> S
```

| Camada | Responsabilidade | Exemplo |
|---|---|---|
| **View** | Mostrar dados e reagir a cliques. Não sabe montar requisição HTTP | `Upload.vue` chama `uploadStore.lerArquivo(arquivo)` |
| **Store** | Guardar o estado compartilhado e as regras do lado do cliente | `Uploadstore` valida as linhas e decide quais vão para a API |
| **Service** | Saber **como** falar com a API: URL, verbo, cabeçalhos, token | `adminService.alterarStatus(id, 'APROVADO')` → `PATCH /admin/usuarios/{id}/status?status=APROVADO` |
| **API** | Back-end Java | Responde JSON |

Telas que só buscam e mostram dados (`Dashboard`, `AdminUsuarios`, `Cadastro`) chamam o service direto, sem passar por uma store, porque esses dados não são compartilhados com outras telas.

---

## Princípios usados

| Princípio | Como aparece no código |
|---|---|
| **Separação de responsabilidades** | Telas não usam `axios` direto: toda chamada HTTP está em `services/api.js`. A regra da planilha está em `Uploadstore.js`, não na tela. A guarda de acesso fica no router |
| **Componentização** | `BaseChart` desenha qualquer gráfico (barra, linha, rosca) a partir de `tipo`, `rotulos` e `valores` e é usado nos 5 gráficos do dashboard. `InnerShell` é o layout de todas as telas internas (cabeçalho, menu lateral, menu do usuário) |
| **Estado centralizado** | Token e usuário ficam em `Authstore`, e a planilha lida fica em `Uploadstore`. A tela de upload e a de relatório leem a **mesma** store, então o relatório mostra o resultado sem ler o arquivo de novo |
| **Reatividade** | Contagens como `registrosValidos`, `registrosComErro` e `errosPorTipo` são *getters*: recalculam sozinhos quando os erros mudam |
| **Configuração por ambiente** | O endereço da API vem de `VITE_API_URL`; o mesmo código roda local e na Vercel |

---

## Mapa de arquivos por domínio

### Sessão e acesso

| Arquivo | O que faz |
|---|---|
| `views/Login.vue` | Formulário de login; mostra a mensagem da API: senha errada (`401`), conta pendente ou bloqueada (`403`) e servidor fora do ar |
| `views/Cadastro.vue` | Formulário de cadastro; avisa se o e-mail já existe (`409`) |
| `store/Authstore.js` | `token`, `usuario`, `logado`, `ehAdmin`, `entrar()`, `sair()`; salva a sessão no `localStorage` |
| `router/index.js` | Bloqueia telas internas sem login e a tela de admin para quem não é ADMIN |

### Planilha

| Arquivo | O que faz |
|---|---|
| `views/Upload.vue` | Área de arrastar e soltar, etapas (enviar → ler → dashboard), cronômetro e mensagem da etapa atual, prévia das 8 primeiras linhas (datas em `dd/mm/aaaa` e faturamento em reais), erro do servidor, atalho para o dashboard e botão **Exportar relatório** |
| `views/Relatorio.vue` | Cartões (linhas lidas, válidas, com erro, ocorrências), erros por tipo e tabela com até 50 ocorrências |
| `store/Uploadstore.js` | Lê o arquivo com SheetJS, padroniza, valida e envia as linhas válidas |
| `utils/planilha.js` | `converterData()` (data do Excel, `dd/mm/aaaa`, `aaaa-mm-dd` → `AAAA-MM-DD`, recusando datas inexistentes) e `converterFaturamento()` (`R$ 1.850.000,50` → `1850000.5`) |
| `utils/relatorio.js` | `gerarCsvRelatorio()` monta o CSV (separador `;` e UTF-8 com BOM, para o Excel em português abrir com acentos); `baixarArquivo()` dispara o download. O arquivo se chama `relatorio-<planilha>.csv` e fica disponível assim que a planilha é lida, mesmo que o servidor recuse o envio |

### Dashboard

| Arquivo | O que faz |
|---|---|
| `views/Dashboard.vue` | Seletor de lote, 4 indicadores principais, indicadores de dispersão e correlação, 5 gráficos, frases de análise e tabela dos maiores faturamentos |
| `components/BaseChart.vue` | Componente que envolve o Chart.js; redesenha quando os dados mudam e vira barra horizontal quando há mais de 6 rótulos. Nos gráficos de linha, a curva é suave mas não passa dos pontos (`cubicInterpolationMode: 'monotone'`) |

### Administração

| Arquivo | O que faz |
|---|---|
| `views/AdminUsuarios.vue` | Abas Pendentes / Aprovados / Bloqueados / Todos com contadores; aprovar, bloquear, tornar admin, remover admin e excluir (com confirmação). A própria conta aparece como "(você)" e fica sem botões de ação |

### Layout e páginas públicas

| Arquivo | O que faz |
|---|---|
| `components/InnerShell.vue` | Layout das telas internas: cabeçalho, botão do menu e menu do usuário com a inicial do nome e "Sair" |
| `components/Sidemenu.vue` | Menu lateral (Início, Upload, Dashboard, Relatório, Usuários, Sair). O item Usuários só aparece para ADMIN, com um contador de cadastros pendentes. Fecha com `Esc` |
| `views/Home.vue` + `components/DashboardMockup.vue` | Página inicial pública com apresentação do sistema e uma ilustração de dashboard |
| `services/api.js` | Instância do Axios e funções `authService`, `adminService`, `dashboardService` |

---

## Rotas e controle de acesso

O roteador usa `createWebHistory()` (URLs sem `#`).

| Rota | Tela | Acesso |
|---|---|---|
| `/` | `Home` | Público |
| `/login` | `Login` | Público; quem já está logado vai para `/sidebar/upload` |
| `/cadastro` | `Cadastro` | Só visitante (`meta.soVisitante`) |
| `/sidebar/upload` | `Upload` | Logado |
| `/sidebar/relatorio` | `Relatorio` | Logado |
| `/sidebar/dashboard` | `Dashboard` | Logado (`/dashboard` redireciona para cá) |
| `/admin/usuarios` | `AdminUsuarios` | Só ADMIN (`meta.requerAdmin`) |
| qualquer outra | | Redireciona para `/` |

A guarda `router.beforeEach` lê a sessão salva em `localStorage` (`cti-sessao`) antes de cada troca de tela:

- rota que começa com `/sidebar` sem token → `/login`;
- rota com `requerAdmin` e perfil diferente de `ADMIN` → `/sidebar/upload`;
- `/login` ou `/cadastro` com usuário logado → `/sidebar/upload`.

> A guarda só controla a **navegação** na interface. Quem protege os **dados** é a API Java, que confere o token e o perfil em cada requisição. Mudar o `localStorage` na mão faz a tela abrir, mas a API responde `401`/`403`.

---

## Pinia

Cada store tem **state** (dados), **getters** (valores calculados) e **actions** (funções que alteram o estado e chamam a API).

### `store/Authstore.js` · sessão (setup store)

| Tipo | Nome | Descrição |
|---|---|---|
| state | `token` | JWT recebido no login |
| state | `usuario` | `{id, nome, email, perfil, status}` |
| getter | `logado` | `true` quando existe token |
| getter | `ehAdmin` | `true` quando o perfil é `ADMIN`; mostra o item Usuários no menu |
| action | `entrar(email, senha)` | `POST /auth/login`; guarda token e usuário |
| action | `sair()` | Limpa o estado e o `localStorage` |

A sessão é salva no `localStorage` na chave `cti-sessao`, então o usuário continua logado ao recarregar a página. A store é criada já no `main.js` e entrega ao Axios as funções que leem o token e fazem logout (`configurarApi`). Isso evita importação circular entre `api.js` e a store.

### `store/Uploadstore.js` · planilha (options store)

| Tipo | Nome | Descrição |
|---|---|---|
| state | `arquivo` | Arquivo escolhido |
| state | `dadosOriginais` | Linhas exatamente como vieram da planilha |
| state | `dadosTratados` | Linhas com espaços removidos, segmento padronizado e nível em maiúsculas |
| state | `erros` | Lista de `{linha, campo, tipo, descricao}` |
| state | `enviando`, `erro`, `erroBackend` | Envio em andamento, erro de leitura e erro devolvido pela API |
| state | `clientesValidados` | Resposta da API após o envio (lote e estatísticas) |
| getter | `totalLinhas`, `colunas`, `nomeArquivo` | Informações da planilha |
| getter | `registrosValidos`, `registrosComErro`, `linhasComErro` | Contagens; avisos (`Padronização`, `Espaço desnecessário`) não contam como erro |
| getter | `totalErros`, `errosPorTipo` | Totais para o relatório |
| action | `lerArquivo(file)` | Confere a extensão, lê a **primeira aba**, chama `tratarDados()` e `validarDados()`. Em CSV, decodifica o texto (UTF-8 ou Windows-1252) e lê tudo como texto |
| action | `enviarParaBackend()` | Monta o JSON só com as linhas válidas e faz `POST /clientes/validar` |
| action | `limpar()` | Reinicia tudo para um novo envio |

---

## Axios

Tudo fica em [`services/api.js`](src/services/api.js).

**Instância:** `baseURL` vem de `VITE_API_URL` (padrão `http://localhost:8080/api`, sem barra no final) e o `timeout` é de **60 segundos**, para cobrir o tempo de o Render "acordar" no plano gratuito.

| Interceptador | Função |
|---|---|
| Requisição | Coloca `Authorization: Bearer <token>` em todas as chamadas, **menos** login e cadastro (um token vencido faria o Spring recusar) |
| Resposta | Se a API responder `401` fora do login e do cadastro, o token venceu: chama `sair()` |

| Serviço | Função | Requisição |
|---|---|---|
| `authService` | `entrar(email, senha)` | `POST /auth/login` |
| | `cadastrar(dados)` | `POST /auth/register` |
| | `eu()` | `GET /auth/me` |
| `adminService` | `listar(status?)` | `GET /admin/usuarios?status=` |
| | `alterarStatus(id, status)` | `PATCH /admin/usuarios/{id}/status?status=` |
| | `alterarPerfil(id, perfil)` | `PATCH /admin/usuarios/{id}/perfil?perfil=` |
| | `excluir(id)` | `DELETE /admin/usuarios/{id}` |
| `dashboardService` | `obter(loteId?)` | `GET /dashboard?loteId=` |
| | `lotes()` | `GET /dashboard/lotes` |
| (direto, no `Uploadstore`) | envio da planilha | `POST /clientes/validar` com cabeçalhos `X-File-Name` e `X-Total-Linhas` |

---

## Planilha esperada

O arquivo pode ser `.xlsx`, `.xls` ou `.csv`. É lida **só a primeira aba**, e a **primeira linha** precisa ter os nomes das colunas exatamente assim:

| Coluna | Obrigatória | Exemplo |
|---|---|---|
| `codigo_cliente` | sim | `CTI001` |
| `nome_cliente` | sim | `Metalúrgica Horizonte` |
| `consultor` | sim | `ana souza` |
| `segmento` | sim | `IND.`, `Comercio`, `Saúde` |
| `nivel_cliente` | sim | `A`, `B` ou `C` |
| `faturamento_anual` | sim | `1850000` ou `R$ 1.850.000,50` (maior que zero) |
| `servicos_contratados` | sim | `Internet Dedicada;Firewall` (separados por `;`) |
| `data_contratacao` | sim | `15/01/2025`, `2025-01-15` ou data do Excel |
| `cidade` | não | `Campinas` |
| `uf` | não | `SP` |
| `email` | não | `contato@empresa.com` |

Exemplo em CSV, pronto para testar:

```csv
codigo_cliente,nome_cliente,consultor,segmento,nivel_cliente,faturamento_anual,servicos_contratados,data_contratacao,cidade,uf
CTI001,Metalúrgica Horizonte,ana souza,IND.,a,1850000,Internet Dedicada;Firewall,15/01/2025,Campinas,SP
CTI002,Loja do Bairro,JOAO SILVA,comercio,B,"R$ 980.000,00",Rede;Backup,10/02/2025,São Paulo,SP
CTI003,Clínica Vida Nova,maria oliveira,saude,C,2300000,Firewall;Monitoramento;Suporte,2025-03-22,Rio de Janeiro,RJ
CTI003,Cliente Repetido,maria oliveira,saude,D,500000,Backup,01/04/2025,Santos,SP
```

Resultado esperado: as linhas 4 e 5 ficam de fora (código `CTI003` repetido; a linha 5 também tem nível `D` inválido) e as linhas 2 e 3 são enviadas. Os segmentos `IND.` e `comercio` geram avisos de padronização, que não impedem o envio.

O que a leitura aceita:

- **Separador** `,` ou `;` (o Excel em português salva CSV com `;`; nesse caso os serviços ficam entre aspas, como o próprio Excel faz).
- **Codificação** UTF-8 ou Windows-1252 (a do Excel em português): os acentos chegam certos nos dois casos.
- **Datas** `dd/mm/aaaa` (dia primeiro, também em CSV), `aaaa-mm-dd` ou célula de data do Excel.
- **Faturamento** como número (`1850000`) ou texto em reais (`R$ 1.850.000,50`, `1.850.000`).

---

## Validação da planilha

Feita em `Uploadstore.js`, em duas etapas.

**1. Padronização (`tratarDados`)**

| Campo | Antes | Depois |
|---|---|---|
| Qualquer texto | `"  Loja do Bairro "` | `"Loja do Bairro"` |
| `segmento` | `IND.`, `industria`, `comercio`, `servicos`, `saude`, `educacao`, `tecnologia`, `TI` (com ou sem acento, qualquer caixa) | `Indústria`, `Comércio`, `Serviços`, `Saúde`, `Educação`, `Tecnologia` |
| `nivel_cliente` | `a` | `A` |

**2. Validação (`validarDados`)**

Linha `2` = primeira linha de dados (a linha 1 é o cabeçalho).

| Tipo de ocorrência | Quando | Bloqueia a linha? |
|---|---|---|
| `Coluna ausente` | Falta alguma das 8 colunas obrigatórias no cabeçalho | **Bloqueia o arquivo inteiro** |
| `Campo obrigatório` | Campo obrigatório vazio | Sim |
| `Registro duplicado` | Mesmo `codigo_cliente` (sem diferenciar maiúsculas); as **duas** linhas são marcadas | Sim |
| `Padrão inválido` | `nivel_cliente` diferente de A, B ou C | Sim |
| `Valor inválido` | Faturamento que não é número, ou é zero ou negativo | Sim |
| `Data inválida` | Data em formato não reconhecido ou inexistente (ex.: `31/02/2025`) | Sim |
| `UF inválida` | UF preenchida sem ter exatamente 2 letras | Sim |
| `E-mail inválido` | Coluna `email` presente e com formato inválido | Sim |
| `Espaço desnecessário` | Algum texto tinha espaço no início ou no fim (já foi removido) | **Não**, é só aviso |
| `Padronização` | O segmento foi corrigido (ex.: `IND.` → `Indústria`) | **Não**, é só aviso |

**3. Envio (`enviarParaBackend`)**

- só as linhas sem ocorrência bloqueante são enviadas;
- a data vai no formato `AAAA-MM-DD` e o faturamento como número (`converterData` e `converterFaturamento`, em `utils/planilha.js`);
- se a API recusar o envio, a mensagem do servidor aparece na tela (inclusive as mensagens de campo do Bean Validation);
- o JSON usa os nomes em *camelCase* do `ClienteDTO` do Java (`codigoCliente`, `faturamentoAnual`...);
- o cabeçalho `X-Total-Linhas` leva o total de linhas lidas, para o lote registrar quantas chegaram e quantas eram válidas.

---

## Dashboard

A tela consulta `GET /api/dashboard` (último lote processado, ou o escolhido no seletor) e `GET /api/dashboard/lotes` (últimos 20). Tudo o que aparece foi calculado e gravado pelo serviço Python.

| Bloco | Conteúdo | Campo do JSON |
|---|---|---|
| Indicadores | Clientes analisados, faturamento total, faturamento médio, mediana | `resumo` |
| Dispersão do faturamento | Desvio padrão, amplitude (mínimo a máximo), quartis Q1–Q3 com intervalo interquartil, coeficiente de variação e correlação serviços × faturamento (Pearson e Spearman) | `resumo`, `correlacao` |
| Gráfico de barras | Clientes por segmento | `porSegmento` |
| Gráfico de rosca | Clientes por nível | `porNivel` |
| Gráfico de barras | Clientes por consultor | `porConsultor` |
| Gráfico de barras | Serviços contratados | `porServico` |
| Gráfico de linha | Contratações por mês | `porMes` |
| Principais insights | Frases geradas pelo Python | `insights` |
| Maiores faturamentos | Até 10 clientes de maior faturamento | `topClientes` |

Lotes processados antes desses cálculos existirem não têm os campos de dispersão. Nesse caso o bloco simplesmente não aparece. Sem nenhum lote processado, a tela mostra "Não há lotes processados disponíveis". Se a API falhar, aparece a mensagem com um botão **Tentar novamente**.

---

## Configuração, execução e build

**Pré-requisito:** Node.js **20.19+ ou 22.12+** (exigência do Vite 8).

```bash
cd SYNAPSE/FrontEnd
npm install
copy .env.example .env.local      # Linux/macOS: cp .env.example .env.local
```

| Variável | Exemplo | Descrição |
|---|---|---|
| `VITE_API_URL` | `http://localhost:8080/api` (local) · https://blinsights-api.onrender.com/api (produção) | Endereço da API Java, **terminando em `/api`** |

Variáveis `VITE_` entram no código **no momento do build**. Depois de mudar o valor, reinicie o `npm run dev` ou faça um novo deploy.

| Comando | O que faz |
|---|---|
| `npm run dev` | Servidor de desenvolvimento em http://localhost:5173 |
| `npm run build` | Gera a versão de produção em `dist/` |
| `npm run preview` | Serve o `dist/` localmente para conferir |

A API Java precisa estar no ar para login, envio e dashboard. Além do endereço certo, o Java precisa liberar a origem do front em `CORS_ALLOWED_ORIGINS` (o padrão já aceita `http://localhost:*`).

**Deploy na Vercel:** *Root Directory* = `SYNAPSE/FrontEnd`, variável `VITE_API_URL` cadastrada no painel. O [`vercel.json`](vercel.json) configura o build e redireciona todas as rotas para `index.html`, o que permite abrir direto endereços como `/sidebar/dashboard`. Passo a passo em [`../docs/DEPLOY.md`](../docs/DEPLOY.md).
