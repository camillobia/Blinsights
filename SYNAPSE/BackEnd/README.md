# Blinsights · Back-end

> **Java + Spring Boot** · autenticação JWT, validação no servidor e ponte com o serviço Python

![Java](https://img.shields.io/badge/Java-21-orange) ![Spring Boot](https://img.shields.io/badge/Spring%20Boot-4.1-6DB33F) ![JWT](https://img.shields.io/badge/Auth-JWT%20HS256-blue) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Neon%20%7C%20Azure-336791)

**Produção:** https://blinsights-api.onrender.com/api/health → `{"status":"ok"}`

## Sumário

1. [Stack](#stack)
2. [O que o back-end faz](#o-que-o-back-end-faz)
3. [Regra de ouro: never trust the client](#regra-de-ouro-never-trust-the-client)
4. [Arquitetura em camadas](#arquitetura-em-camadas)
5. [O caminho de um upload](#o-caminho-de-um-upload)
6. [Endpoints](#endpoints)
7. [Segurança e JWT](#segurança-e-jwt)
8. [Validação no servidor](#validação-no-servidor)
9. [Integração com o Python](#integração-com-o-python)
10. [Tratamento centralizado de erros](#tratamento-centralizado-de-erros)
11. [Padrões de código](#padrões-de-código)
12. [Mapa de classes](#mapa-de-classes)
13. [Configuração e execução](#configuração-e-execução)
14. [Testes](#testes)
15. [Deploy](#deploy)

---

## Stack

| Tecnologia | Versão | Para quê |
|---|---|---|
| Java | 21 no Docker (o `pom.xml` exige no mínimo 17) | Linguagem |
| Spring Boot | 4.1.1 (`spring-boot-starter-parent`) | Configuração automática e servidor embutido (Tomcat) |
| Spring Web MVC | `spring-boot-starter-webmvc` | Controllers REST (`@RestController`) e `RestClient` para chamar o Python |
| Spring Security | `spring-boot-starter-security` | Regras de acesso por rota, BCrypt e CORS |
| OAuth2 Resource Server | `spring-boot-starter-oauth2-resource-server` | Gera e valida o **JWT** (biblioteca Nimbus JOSE, assinatura HS256) |
| Spring Data JPA / Hibernate | `spring-boot-starter-data-jpa` | Entidade `Usuario` e `UsuarioRepository`; também traz o `JdbcTemplate` usado no lote e no dashboard |
| Bean Validation | `spring-boot-starter-validation` | `@NotBlank`, `@Pattern`, `@Positive`... no `ClienteDTO` |
| Driver JDBC PostgreSQL | `org.postgresql:postgresql` | Conexão com o Neon ou o Azure |
| H2 | escopo `test` | Banco em memória para os testes automáticos |
| Maven Wrapper | `mvnw` / `mvnw.cmd` | Compila e roda sem instalar o Maven |

> **Sobre o JWT:** o projeto **não** usa a biblioteca JJWT. O token é criado e conferido pelo próprio Spring Security (`spring-boot-starter-oauth2-resource-server`), que usa a biblioteca Nimbus por baixo. O resultado é o mesmo: um token assinado com HMAC-SHA256 e um segredo de 32+ caracteres.

---

## O que o back-end faz

O back-end é a **camada de segurança e de regras de negócio**. Ele fica entre o site (Vue) e o serviço de dados (Python) e tem três responsabilidades:

| # | Responsabilidade | Como | Grava no banco? |
|---|---|---|---|
| 1 | **Autenticação e autorização** | Cadastro, login com senha em BCrypt, token JWT, perfis `USER`/`ADMIN` e status `PENDENTE`/`APROVADO`/`BLOQUEADO` | Sim: tabela `usuario` |
| 2 | **Validação no servidor** | Confere cada linha da planilha de novo (Bean Validation + `ClienteValidacaoService`) | Não |
| 3 | **Chamada ao Python** | Abre o lote e envia as linhas válidas para `POST /etl` (`PythonEtlService`) | Só o **controle do lote** em `upload_lote` (abre como `PROCESSANDO`, marca `ERRO` se o Python falhar) |

**Os dados analíticos não são gravados pelo Java.** As tabelas `cliente`, `contrato` e `estatistica_lote` são gravadas exclusivamente pelo Python. O Java só **lê** `upload_lote` e `estatistica_lote` para montar a resposta do dashboard.

---

## Regra de ouro: never trust the client

> Tudo o que roda no navegador pode ser alterado pelo usuário: pelo DevTools, por uma extensão ou chamando a API direto pelo Postman.

O front-end já valida a planilha, mas isso serve só para a **usabilidade** (o usuário vê o erro na hora). A **segurança** está aqui:

- toda rota, menos login, cadastro e health, exige um **token JWT válido**, conferido pelo servidor;
- rotas `/api/admin/**` exigem perfil **ADMIN** dentro do token assinado. Esconder o botão no front não basta;
- cada linha da planilha é **validada de novo** (`@Valid` + regras de negócio) antes de qualquer gravação;
- a senha nunca é guardada nem devolvida: vira hash BCrypt, e o campo `senha` é `WRITE_ONLY` no JSON;
- o administrador **não consegue** bloquear, rebaixar ou excluir a própria conta, mesmo que o front permitisse.

---

## Arquitetura em camadas

```
BackEnd/
├── Dockerfile                       # build em 2 etapas (Maven + JRE 21) usado pelo Render
├── pom.xml                          # dependências (Maven)
├── .env.example                     # modelo das variáveis de ambiente
└── src/
    ├── main/
    │   ├── resources/
    │   │   ├── application.properties   # porta, banco, JPA, criação das tabelas
    │   │   └── schema.sql               # cria/atualiza as tabelas a cada inicialização
    │   └── java/CTI/BackEnd/
    │       ├── BackEndApplication.java  # main: liga o servidor
    │       ├── controller/   # recebe as requisições HTTP (endpoints) e o tratamento de erros
    │       ├── service/      # regras de negócio: valida, autentica, abre lote, chama o Python
    │       ├── repository/   # acesso ao banco com Spring Data JPA
    │       ├── model/        # entidade Usuario e enums de perfil e status
    │       ├── dto/          # formato dos JSON que entram e saem
    │       └── config/       # segurança, JWT, CORS e administrador inicial
    └── test/java/CTI/BackEnd/   # testes de integração (MockMvc + H2) e unitários (Mockito)
```

Cada camada só chama a de baixo:

```mermaid
flowchart LR
    F["Front Vue"] -->|"HTTP + JSON<br/>Bearer token"| SEC["Spring Security<br/>(filtro JWT)"]
    SEC --> C["controller"]
    C --> S["service"]
    S --> R["repository<br/>(JPA)"]
    S --> JT["JdbcTemplate"]
    R --> DB[("PostgreSQL")]
    JT --> DB
    S -->|"RestClient<br/>POST /etl + X-ETL-Key"| P["analytics-python"]
    C -. "exceções" .-> E["ErroHandler<br/>@RestControllerAdvice"]
```

| Pacote | Responsabilidade | Não deve |
|---|---|---|
| `controller` | Mapear rota → método, ler corpo, parâmetros e cabeçalhos, devolver o status HTTP | Ter regra de negócio ou SQL |
| `service` | Regras de negócio: validar, padronizar, autenticar, emitir token, abrir lote, chamar o Python | Saber de HTTP (exceto ao converter falha do Python em `502`) |
| `repository` | Consultas na tabela `usuario` (`JpaRepository`) | Ter regra de negócio |
| `model` | Entidade JPA `Usuario` e enums `PerfilUsuario` e `StatusUsuario` | Ser exposta com a senha (o campo é `WRITE_ONLY`) |
| `dto` | Formato dos dados que entram e saem (`ClienteDTO`, login, cadastro) | Ter lógica |
| `config` | Beans de infraestrutura: filtro de segurança, JWT, BCrypt, CORS, admin inicial | Ter regra de negócio |

---

## O caminho de um upload

```mermaid
sequenceDiagram
    participant F as Front (Vue)
    participant C as ClienteValidacaoController
    participant U as UploadService
    participant V as ClienteValidacaoService
    participant L as UploadLoteService
    participant P as PythonEtlService
    participant Py as Python /etl
    participant DB as PostgreSQL

    F->>C: POST /api/clientes/validar (Bearer token)<br/>[ClienteDTO...] + X-File-Name + X-Total-Linhas
    C->>C: @Valid em cada ClienteDTO (Bean Validation)
    C->>U: processar(clientes, arquivoNome, totalLinhas)
    U->>V: validar(clientes)
    V-->>U: clientes padronizados (ou erro de código duplicado)
    U->>L: iniciar(arquivo, recebidas, validas)
    L->>DB: INSERT upload_lote (status PROCESSANDO) RETURNING id
    U->>P: processar(loteId, recebidas, clientes)
    P->>Py: POST /etl {loteId, recebidas, linhas} + X-ETL-Key
    Py->>DB: grava cliente, contrato, estatistica_lote<br/>e marca o lote PROCESSADO
    Py-->>P: 200 {loteId, estatisticas}
    P-->>U: resposta do Python
    U-->>F: 200 {loteId, arquivoNome, totalLinhas, linhasValidas, estatisticas}
    Note over U,L: se o Python falhar: L marca o lote como ERRO<br/>e o front recebe 502 Bad Gateway
```

| Código | Quando acontece |
|---|---|
| `200` | Linhas validadas, processadas e gravadas pelo Python |
| `400` | Algum campo inválido (Bean Validation), código de cliente repetido, lista vazia ou JSON malformado |
| `401` | Sem token, token adulterado ou vencido |
| `502` | O Python não respondeu, respondeu erro (ex.: chave errada) ou devolveu resposta sem `estatisticas`, ou `ETL_API_KEY` não está configurada |

---

## Endpoints

Base: `http://localhost:8080` (local) ou https://blinsights-api.onrender.com (produção).

| Método | Rota | Acesso | Corpo / parâmetros | Resposta |
|---|---|---|---|---|
| `GET` | `/api/health` | Público | | `200 {"status":"ok"}` |
| `POST` | `/api/auth/register` | Público | `{nome, email, senha, matricula?, turma?}` | `201` usuário criado como `PENDENTE` · `409` e-mail já cadastrado |
| `POST` | `/api/auth/login` | Público | `{email, senha}` | `200 {id, nome, email, token, perfil, status}` · `400` campo vazio · `401 {"erro"}` e-mail ou senha errados · `403 {"erro"}` conta pendente ou bloqueada |
| `GET` | `/api/auth/me` | Logado | | `200` dados do dono do token (sem a senha) |
| `GET` | `/api/admin/usuarios` | ADMIN | `?status=PENDENTE\|APROVADO\|BLOQUEADO` (opcional) | `200` lista de usuários |
| `GET` | `/api/admin/usuarios/{id}` | ADMIN | | `200` usuário · `404` |
| `PATCH` | `/api/admin/usuarios/{id}/status` | ADMIN | `?status=APROVADO` (parâmetro de URL) | `200` usuário atualizado · `400` status inválido · `403` tentou bloquear a si mesmo |
| `PATCH` | `/api/admin/usuarios/{id}/perfil` | ADMIN | `?perfil=ADMIN\|USER` | `200` · `400` · `403` tentou se rebaixar |
| `DELETE` | `/api/admin/usuarios/{id}` | ADMIN | | `204` · `403` tentou se excluir |
| `POST` | `/api/clientes/validar` | Logado | Lista de `ClienteDTO` + cabeçalhos `X-File-Name` e `X-Total-Linhas` | `200` lote processado com as estatísticas |
| `GET` | `/api/dashboard` | Logado | `?loteId=` (opcional; sem ele, usa o último lote processado) | `200 {lote, geradoEm, estatisticas}` · `404` nenhum lote processado |
| `GET` | `/api/dashboard/lotes` | Logado | | `200` últimos 20 lotes `PROCESSADO` |

Rotas **Logado** e **ADMIN** exigem o cabeçalho `Authorization: Bearer <token>`.

**Exemplo de corpo de `POST /api/clientes/validar`:**

```json
[
  {
    "codigoCliente": "CTI001",
    "nomeCliente": "Metalúrgica Horizonte",
    "consultor": "ana souza",
    "segmento": "IND.",
    "nivelCliente": "A",
    "faturamentoAnual": 1850000,
    "servicosContratados": "Internet Dedicada;Firewall",
    "dataContratacao": "2025-01-15",
    "cidade": "Campinas",
    "uf": "SP"
  }
]
```

---

## Segurança e JWT

Configurada em [`config/SecurityConfig.java`](src/main/java/CTI/BackEnd/config/SecurityConfig.java).

| Configuração | Valor | Por quê |
|---|---|---|
| CSRF | desligado | A API usa token no cabeçalho, não cookie de sessão |
| Sessão | `STATELESS` | O servidor não guarda sessão; cada requisição traz o próprio token |
| Rotas públicas | `OPTIONS /**`, `/api/auth/login`, `/api/auth/register`, `/api/health`, `/error` | Login, cadastro, health check e a pré-requisição do navegador (CORS) |
| `/api/admin/**` | `hasAuthority("SCOPE_ADMIN")` | Só administradores |
| Todo o resto | `authenticated()` | Exige token válido |
| Sem token / token inválido | `401 {"erro":"Faça login para continuar."}` | Erro sempre em JSON |
| Sem permissão | `403 {"erro":"Você não tem permissão para isso."}` | |
| Senhas | `BCryptPasswordEncoder` | Hash com sal; a senha original não pode ser recuperada |
| CORS | `CORS_ALLOWED_ORIGINS` (aceita padrões como `http://localhost:*`) | Só o front autorizado chama a API pelo navegador |

**Como o token é criado** ([`service/TokenService.java`](src/main/java/CTI/BackEnd/service/TokenService.java)):

| Campo do token | Valor |
|---|---|
| Algoritmo | HS256 (HMAC-SHA256), chave = `JWT_SECRET` |
| `iss` | `blinsights` |
| `sub` | e-mail do usuário |
| `exp` | 12 horas depois do login |
| `userId`, `perfil`, `status` | dados do usuário |
| `scope` | `USER` ou `ADMIN`. O Spring transforma em autoridade `SCOPE_ADMIN`, usada na regra de `/api/admin/**` |

Se `JWT_SECRET` tiver menos de 32 caracteres, a API **não sobe** e mostra `JWT_SECRET deve possuir ao menos 32 caracteres.`

**Ciclo de vida da conta:**

```mermaid
stateDiagram-v2
    [*] --> PENDENTE: POST /api/auth/register
    PENDENTE --> APROVADO: admin aprova
    PENDENTE --> BLOQUEADO: admin bloqueia
    APROVADO --> BLOQUEADO: admin bloqueia
    BLOQUEADO --> APROVADO: admin libera
    APROVADO --> [*]: admin exclui
```

Só contas `APROVADO` conseguem fazer login. Na primeira inicialização, [`config/UsuarioConfig.java`](src/main/java/CTI/BackEnd/config/UsuarioConfig.java) cria o administrador com `ADMIN_EMAIL` e `ADMIN_PASSWORD`. Se esse e-mail já existir, a conta é promovida a `ADMIN`.

> ⚠️ Sem as variáveis, o administrador é criado com `admin@senai.com` / `admin123`. **Em produção, sempre defina `ADMIN_EMAIL` e `ADMIN_PASSWORD`.**

---

## Validação no servidor

A validação acontece em **duas etapas**, antes de qualquer gravação.

### 1. Bean Validation no `ClienteDTO`

O controller recebe `List<@Valid ClienteDTO>`. Se **qualquer** linha tiver um campo inválido, o envio inteiro é recusado com `400` e a mensagem de cada campo:

| Campo | Regra | Mensagem |
|---|---|---|
| `codigoCliente` | `@NotBlank` | O código do cliente é obrigatório |
| `nomeCliente` | `@NotBlank` | O nome do cliente é obrigatório |
| `consultor` | `@NotBlank` | O consultor é obrigatório |
| `segmento` | `@NotBlank` | O segmento é obrigatório |
| `nivelCliente` | `@NotBlank` + `@Pattern("[ABC]")` | O nível deve ser A, B ou C |
| `faturamentoAnual` | `@NotNull` + `@Positive` | O faturamento deve ser maior que zero |
| `servicosContratados` | `@NotBlank` | Informe os serviços contratados |
| `dataContratacao` | `@NotNull` (`LocalDate`, formato `AAAA-MM-DD`) | A data de contratação é obrigatória |
| `cidade` | opcional | |
| `uf` | `@Pattern("^$\|^[A-Za-z]{2}$")` | A UF deve possuir duas letras |

Data fora do formato ISO ou JSON quebrado também volta `400` (`HttpMessageNotReadableException`).

### 2. Regras de negócio em `ClienteValidacaoService`

| Regra | Exemplo |
|---|---|
| Código duplicado no mesmo envio (sem diferenciar maiúsculas) → `400` | `cti001` e `CTI001` |
| Espaços nas pontas removidos | `" Loja "` → `"Loja"` |
| Consultor em formato de nome, com preposições (`de`, `da`, `do`, `das`, `dos`, `e`) em minúsculo | `MARIA DE SOUZA` → `Maria de Souza` |
| Segmento padronizado (também quando vem composto com `/`) | `IND. / comercio` → `Indústria / Comércio`, `TI` → `Tecnologia` |
| Nível e UF em maiúsculas | `a` → `A`, `sp` → `SP` |

---

## Integração com o Python

[`service/PythonEtlService.java`](src/main/java/CTI/BackEnd/service/PythonEtlService.java) usa o `RestClient` do Spring:

```http
POST {ETL_URL}/etl
X-ETL-Key: {ETL_API_KEY}
Content-Type: application/json

{ "loteId": 12, "recebidas": 40, "linhas": [ ...ClienteDTO padronizados... ] }
```

- **`ETL_URL` é normalizada**: tira espaços e aspas, barra no final e um `/etl` sobrando, e põe `https://` se faltar. `https://meu-etl.onrender.com/etl/` vira `https://meu-etl.onrender.com`. URL sem host faz a API não subir, com mensagem clara.
- Sem `ETL_API_KEY` configurada, o upload falha com `502` antes de chamar o Python.
- A resposta precisa ter o campo `estatisticas`. Se não tiver, ou se a chamada falhar, o lote é marcado `ERRO` com o motivo e o front recebe `502`.

---

## Tratamento centralizado de erros

[`controller/ErroHandler.java`](src/main/java/CTI/BackEnd/controller/ErroHandler.java) é um `@RestControllerAdvice`: um lugar só converte exceções em respostas JSON. Assim os controllers ficam sem `try/catch` repetido.

| Exceção | Status | Corpo |
|---|---|---|
| `MethodArgumentNotValidException`, `HandlerMethodValidationException` (Bean Validation) | `400` | `{"nomeDoCampo": "mensagem", ...}` |
| `HttpMessageNotReadableException` (JSON ou data inválidos) | `400` | `{"mensagem": "Dados inválidos", "erro": "..."}` |
| `IllegalArgumentException` (regra de negócio, ex.: código duplicado) | `400` | `{"erro": "Código de cliente duplicado: CTI005"}` |
| Falha de autenticação / autorização (`SecurityConfig`) | `401` / `403` | `{"erro": "..."}` |
| `ResponseStatusException` (dashboard sem lote, falha do Python) | `404` / `502` | Resposta de erro padrão do Spring |

Detalhes técnicos e stack trace **nunca** são enviados ao cliente (`server.error.include-message=never` e `include-stacktrace=never`).

---

## Padrões de código

**Injeção de dependência pelo construtor.** Nenhuma classe usa `@Autowired` em atributo. As dependências chegam pelo construtor e ficam `final`, o que facilita os testes (dá para passar mocks) e impede trocar a dependência depois:

```java
@Service
public class UploadService {
    private final ClienteValidacaoService clienteValidacaoService;
    private final UploadLoteService uploadLoteService;
    private final PythonEtlService pythonEtlService;

    public UploadService(ClienteValidacaoService v, UploadLoteService l, PythonEtlService p) {
        this.clienteValidacaoService = v;
        this.uploadLoteService = l;
        this.pythonEtlService = p;
    }
}
```

**DTO com `record`.** `ClienteDTO` é um `record` do Java: imutável, sem getters e setters escritos à mão e com as anotações de validação direto nos componentes. A padronização não altera o objeto recebido: cria um `ClienteDTO` novo.

```java
public record ClienteDTO(
        @NotBlank String codigoCliente,
        @Pattern(regexp = "[ABC]") String nivelCliente,
        @Positive Double faturamentoAnual,
        LocalDate dataContratacao,
        /* ... */
) { }
```

Os DTOs de login e cadastro (`UsuarioDto`, `UsuarioLoginDto`, `UsuarioLoginResponseDto`) ainda são classes comuns com getters e setters.

**Entidade separada da resposta.** A entidade `Usuario` marca a senha com `@JsonProperty(access = WRITE_ONLY)`: o JSON pode **receber** a senha, mas nunca a **devolve**.

**SQL direto onde faz sentido.** As tabelas do lote e das estatísticas são compartilhadas com o Python, por isso o Java não as mapeia como entidades: usa `JdbcTemplate` com SQL parametrizado (`?`), o que evita SQL injection.

---

## Mapa de classes

### Inicialização e configuração

| Classe / arquivo | O que faz |
|---|---|
| `BackEndApplication` | Método `main`; liga o Spring Boot |
| `application.properties` | Porta (`PORT`), banco (`DB_*`), pool de conexões, JPA com `ddl-auto=none` e execução do `schema.sql` |
| `schema.sql` | `CREATE TABLE IF NOT EXISTS` de todas as tabelas + migrações (`ADD COLUMN IF NOT EXISTS`) para bancos antigos |
| `config/SecurityConfig` | Filtro de segurança, rotas públicas e de admin, BCrypt, chave e codificador/decodificador JWT, CORS |
| `config/UsuarioConfig` | Cria ou promove o administrador inicial |

### Autenticação e usuários

| Classe | O que faz |
|---|---|
| `controller/AuthController` | `POST /login`, `POST /register`, `GET /me` |
| `controller/AdminUsuarioController` | Listar, buscar, aprovar/bloquear, mudar perfil e excluir usuários; impede o admin de agir contra a própria conta |
| `controller/HealthController` | `GET /api/health` |
| `service/AuthService` | Confere credenciais e monta a resposta do login com o token |
| `service/UsuarioService` | Cadastro (BCrypt + `PENDENTE`), autenticação (só `APROVADO`), CRUD. Contas antigas com senha em texto puro são convertidas para BCrypt no primeiro login |
| `service/TokenService` | Emite o JWT (HS256, 12 h) |
| `model/Usuario`, `PerfilUsuario`, `StatusUsuario` | Entidade da tabela `usuario` e seus enums |
| `repository/UsuarioRepository` | `JpaRepository` + `findByEmailIgnoreCase` |
| `dto/UsuarioDto`, `UsuarioLoginDto`, `UsuarioLoginResponseDto` | Corpo do cadastro, do login e da resposta do login |

### Upload

| Classe | O que faz |
|---|---|
| `controller/ClienteValidacaoController` | `POST /api/clientes/validar`; aplica `@Valid` em cada linha |
| `service/UploadService` | Orquestra: valida → abre o lote → chama o Python → monta a resposta (ou marca `ERRO` e devolve `502`) |
| `service/ClienteValidacaoService` | Código duplicado e padronização de textos (mesmos sinônimos do front e do Python) |
| `service/UploadLoteService` | `INSERT` do lote como `PROCESSANDO` e `UPDATE` para `ERRO` (via `JdbcTemplate`) |
| `service/PythonEtlService` | Normaliza a `ETL_URL` e faz `POST /etl` com `X-ETL-Key` |
| `service/PythonEtlException` | Erro específico da integração com o Python |
| `dto/ClienteDTO` | `record` com uma linha da planilha e suas validações |

### Dashboard e erros

| Classe | O que faz |
|---|---|
| `controller/DashboardController` | `GET /api/dashboard` e `GET /api/dashboard/lotes` |
| `service/DashboardService` | Lê `upload_lote` + `estatistica_lote` e converte a coluna JSON em objeto |
| `controller/ErroHandler` | Tratamento centralizado de exceções |

---

## Configuração e execução

**Pré-requisitos:** JDK 21 (o mínimo aceito pelo `pom.xml` é 17). O Maven não precisa ser instalado: o wrapper `mvnw` baixa sozinho.

```bash
cd SYNAPSE/BackEnd
copy .env.example .env          # Linux/macOS: cp .env.example .env
```

| Variável | Obrigatória | Exemplo / padrão | Descrição |
|---|---|---|---|
| `DB_URL` | sim | `jdbc:postgresql://HOST.neon.tech/neondb?sslmode=require` | URL **JDBC** do banco (não cole a string `postgresql://usuario:senha@...` do Neon) |
| `DB_USER`, `DB_PASSWORD` | sim | | Credenciais do banco |
| `DB_POOL_SIZE` | não | `5` | Conexões simultâneas (o Neon gratuito tem limite) |
| `JWT_SECRET` | sim | `openssl rand -base64 48` | Segredo do token, mínimo 32 caracteres |
| `CORS_ALLOWED_ORIGINS` | não | `http://localhost:*,http://127.0.0.1:*` | Endereços do front, separados por vírgula |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | recomendado | `admin@senai.com` / `admin123` | Administrador criado na primeira inicialização |
| `ETL_URL` | sim | `http://localhost:8000` | Endereço do Python, **sem** `/etl` |
| `ETL_API_KEY` | sim | `openssl rand -hex 32` | Mesmo valor do `ETL_API_KEY` do Python |
| `PORT` | não | `8080` | O Render define sozinho |

Rodar (de dentro de `SYNAPSE/BackEnd`, porque o `.env` é lido da pasta atual):

```bash
.\mvnw.cmd spring-boot:run      # Windows
./mvnw spring-boot:run          # Linux/macOS
```

Espere `Started BackEndApplication` e teste:

```bash
curl http://localhost:8080/api/health
# {"status":"ok"}

curl -X POST http://localhost:8080/api/auth/login -H "Content-Type: application/json" \
     -d '{"email":"admin@senai.com","senha":"admin123"}'
# {"id":1,"nome":"Administrador","email":"admin@senai.com","token":"eyJ...","perfil":"ADMIN","status":"APROVADO"}
```

Gerar o `.jar`: `./mvnw clean package -DskipTests` → `target/BackEnd-0.0.1-SNAPSHOT.jar`.

---

## Testes

```bash
./mvnw test          # Windows: .\mvnw.cmd test
```

Os testes sobem a aplicação com **H2 em memória** (modo PostgreSQL), então não precisam do banco real nem do Python.

| Classe | O que verifica |
|---|---|
| `BackEndApplicationTests` | O contexto sobe; `/api/health` é público; sem token → `401` em JSON; `/api/auth/me` não devolve a senha; usuário comum recebe `403` em `/api/admin/**`; cadastro nasce `PENDENTE` e não entra até ser aprovado; admin não pode se bloquear nem se rebaixar; `/api/dashboard` exige token, responde `404` sem lote e lê o JSON gravado |
| `UsuarioServiceTest` | Login com senha correta (inclusive a conversão de senha antiga para BCrypt), senha errada e e-mail em branco (Mockito) |
| `PythonEtlServiceTest` | Normalização da `ETL_URL` e mensagem clara para URL inválida |
| `ClienteValidacaoServiceTest` | Padronização (`Maria de Souza`, `Indústria / Comércio`, nível e UF em maiúsculas), sinônimo `TI` e recusa de código duplicado |

Resultado atual: **18 testes, 0 falhas**. Os testes novos de `BackEndApplicationTests` cobrem: cadastro com campos vazios/e-mail inválido/senha curta (`400`) e e-mail repetido (`409`); senha gravada com hash BCrypt; login com campos vazios (`400`) e senha errada (`401`); upload sem token (`401`), lista vazia, nível/faturamento/UF inválidos, código duplicado e data fora do formato (`400`).

---

## Deploy

O back-end roda no **Render** como serviço Docker, criado pelo `render.yaml` da raiz do repositório (serviço `blinsights-api`, `rootDir: SYNAPSE/BackEnd`, health check em `/api/health`).

O [`Dockerfile`](Dockerfile) tem duas etapas:

1. `maven:3.9-eclipse-temurin-21` compila o `.jar`;
2. `eclipse-temurin:21-jre` roda o `.jar` com um usuário sem privilégios e `-XX:MaxRAMPercentage=75`.

O Render informa a porta em `PORT`, lida por `server.port=${PORT:8080}`. Cadastre no painel as mesmas variáveis da tabela acima. O passo a passo completo está em [`../docs/DEPLOY.md`](../docs/DEPLOY.md).
