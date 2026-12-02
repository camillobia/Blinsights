package CTI.BackEnd;

import java.time.Instant;
import java.time.temporal.ChronoUnit;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.jwt.JwtClaimsSet;
import org.springframework.security.oauth2.jwt.JwtEncoder;
import org.springframework.security.oauth2.jwt.JwtEncoderParameters;
import org.springframework.security.oauth2.jwt.JwsHeader;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.request.MockMvcRequestBuilders;
import org.springframework.test.web.servlet.result.MockMvcResultMatchers;

@SpringBootTest(properties = {
		"spring.datasource.url=jdbc:h2:mem:backEndTests;MODE=PostgreSQL;DB_CLOSE_DELAY=-1",
		"spring.datasource.username=sa",
		"spring.datasource.password=",
		"JWT_SECRET=test-only-secret-with-at-least-32-characters"
})
@AutoConfigureMockMvc
class BackEndApplicationTests {

	@Autowired
	private MockMvc mockMvc;

	@Autowired
	private JwtEncoder jwtEncoder;

	@Autowired
	private JdbcTemplate jdbcTemplate;

	@Test
	void contextLoads() {
	}

	@Test
	void healthIsPublic() throws Exception {
		mockMvc.perform(MockMvcRequestBuilders.get("/api/health"))
				.andExpect(MockMvcResultMatchers.status().isOk())
				.andExpect(MockMvcResultMatchers.jsonPath("$.status").value("ok"));
	}

	@Test
	void unauthorizedReturnsJsonError() throws Exception {
		mockMvc.perform(MockMvcRequestBuilders.get("/api/auth/me"))
				.andExpect(MockMvcResultMatchers.status().isUnauthorized())
				.andExpect(MockMvcResultMatchers.jsonPath("$.erro").exists());
	}

	@Test
	void meReturnsLoggedUserAndAdminRoutesNeedAdmin() throws Exception {
		String login = mockMvc.perform(MockMvcRequestBuilders.post("/api/auth/login")
						.contentType("application/json")
						.content("{\"email\":\"admin@senai.com\",\"senha\":\"admin123\"}"))
				.andExpect(MockMvcResultMatchers.status().isOk())
				.andReturn().getResponse().getContentAsString();
		String tokenAdmin = login.replaceAll(".*\"token\":\"([^\"]+)\".*", "$1");

		mockMvc.perform(MockMvcRequestBuilders.get("/api/auth/me")
						.header("Authorization", "Bearer " + tokenAdmin))
				.andExpect(MockMvcResultMatchers.status().isOk())
				.andExpect(MockMvcResultMatchers.jsonPath("$.perfil").value("ADMIN"))
				.andExpect(MockMvcResultMatchers.jsonPath("$.senha").doesNotExist());

		mockMvc.perform(MockMvcRequestBuilders.get("/api/admin/usuarios")
						.header("Authorization", "Bearer " + tokenAdmin))
				.andExpect(MockMvcResultMatchers.status().isOk());

		mockMvc.perform(MockMvcRequestBuilders.get("/api/admin/usuarios")
						.header("Authorization", "Bearer " + tokenDe("comum@example.com", "USER")))
				.andExpect(MockMvcResultMatchers.status().isForbidden())
				.andExpect(MockMvcResultMatchers.jsonPath("$.erro").exists());
	}

	@Test
	void cadastroPendenteAprovacaoEPromocao() throws Exception {
		String tokenAdmin = loginToken("admin@senai.com", "admin123");

		String criado = mockMvc.perform(MockMvcRequestBuilders.post("/api/auth/register")
						.contentType("application/json")
						.content("{\"nome\":\"Novo\",\"email\":\"novo@example.com\",\"senha\":\"segredo1\"}"))
				.andExpect(MockMvcResultMatchers.status().isCreated())
				.andExpect(MockMvcResultMatchers.jsonPath("$.status").value("PENDENTE"))
				.andReturn().getResponse().getContentAsString();
		String id = criado.replaceAll(".*\"id\":(\\d+).*", "$1");

		// Pendente não entra: 403 com a mensagem de aprovação pendente.
		mockMvc.perform(MockMvcRequestBuilders.post("/api/auth/login")
						.contentType("application/json")
						.content("{\"email\":\"novo@example.com\",\"senha\":\"segredo1\"}"))
				.andExpect(MockMvcResultMatchers.status().isForbidden())
				.andExpect(MockMvcResultMatchers.jsonPath("$.erro").exists());

		mockMvc.perform(MockMvcRequestBuilders.patch("/api/admin/usuarios/" + id + "/status")
						.param("status", "APROVADO")
						.header("Authorization", "Bearer " + tokenAdmin))
				.andExpect(MockMvcResultMatchers.status().isOk());

		mockMvc.perform(MockMvcRequestBuilders.patch("/api/admin/usuarios/" + id + "/perfil")
						.param("perfil", "ADMIN")
						.header("Authorization", "Bearer " + tokenAdmin))
				.andExpect(MockMvcResultMatchers.status().isOk())
				.andExpect(MockMvcResultMatchers.jsonPath("$.perfil").value("ADMIN"));

		// Aprovado entra, já como ADMIN.
		mockMvc.perform(MockMvcRequestBuilders.post("/api/auth/login")
						.contentType("application/json")
						.content("{\"email\":\"novo@example.com\",\"senha\":\"segredo1\"}"))
				.andExpect(MockMvcResultMatchers.status().isOk())
				.andExpect(MockMvcResultMatchers.jsonPath("$.perfil").value("ADMIN"));

		// O admin não pode se bloquear nem se rebaixar.
		String meuId = mockMvc.perform(MockMvcRequestBuilders.get("/api/auth/me")
						.header("Authorization", "Bearer " + tokenAdmin))
				.andReturn().getResponse().getContentAsString().replaceAll(".*\"id\":(\\d+).*", "$1");
		mockMvc.perform(MockMvcRequestBuilders.patch("/api/admin/usuarios/" + meuId + "/status")
						.param("status", "BLOQUEADO")
						.header("Authorization", "Bearer " + tokenAdmin))
				.andExpect(MockMvcResultMatchers.status().isForbidden())
				.andExpect(MockMvcResultMatchers.jsonPath("$.erro").exists());
		mockMvc.perform(MockMvcRequestBuilders.patch("/api/admin/usuarios/" + meuId + "/perfil")
						.param("perfil", "USER")
						.header("Authorization", "Bearer " + tokenAdmin))
				.andExpect(MockMvcResultMatchers.status().isForbidden());
	}

	@Test
	void cadastroValidaCamposObrigatoriosEFormato() throws Exception {
		mockMvc.perform(MockMvcRequestBuilders.post("/api/auth/register")
						.contentType("application/json")
						.content("{}"))
				.andExpect(MockMvcResultMatchers.status().isBadRequest())
				.andExpect(MockMvcResultMatchers.jsonPath("$.nome").exists())
				.andExpect(MockMvcResultMatchers.jsonPath("$.email").exists())
				.andExpect(MockMvcResultMatchers.jsonPath("$.senha").exists());

		mockMvc.perform(MockMvcRequestBuilders.post("/api/auth/register")
						.contentType("application/json")
						.content("{\"nome\":\"Teste\",\"email\":\"sem-arroba\",\"senha\":\"123\"}"))
				.andExpect(MockMvcResultMatchers.status().isBadRequest())
				.andExpect(MockMvcResultMatchers.jsonPath("$.email").value("Informe um e-mail válido."))
				.andExpect(MockMvcResultMatchers.jsonPath("$.senha").exists());

		mockMvc.perform(MockMvcRequestBuilders.post("/api/auth/register")
						.contentType("application/json")
						.content("{\"nome\":\"Repetido\",\"email\":\"ADMIN@senai.com\",\"senha\":\"segredo1\"}"))
				.andExpect(MockMvcResultMatchers.status().isConflict())
				.andExpect(MockMvcResultMatchers.jsonPath("$.erro").value("Já existe uma conta com este e-mail."));
	}

	@Test
	void senhaGravadaComHashBCrypt() throws Exception {
		mockMvc.perform(MockMvcRequestBuilders.post("/api/auth/register")
						.contentType("application/json")
						.content("{\"nome\":\"Hash\",\"email\":\"hash@example.com\",\"senha\":\"segredo1\"}"))
				.andExpect(MockMvcResultMatchers.status().isCreated())
				.andExpect(MockMvcResultMatchers.jsonPath("$.senha").doesNotExist());

		String salva = jdbcTemplate.queryForObject(
				"SELECT senha FROM usuario WHERE email = 'hash@example.com'", String.class);
		org.junit.jupiter.api.Assertions.assertTrue(salva.startsWith("$2"));

		// O próprio hash não serve como senha.
		mockMvc.perform(MockMvcRequestBuilders.post("/api/auth/login")
						.contentType("application/json")
						.content("{\"email\":\"admin@senai.com\",\"senha\":\"" + jdbcTemplate.queryForObject(
								"SELECT senha FROM usuario WHERE email = 'admin@senai.com'", String.class) + "\"}"))
				.andExpect(MockMvcResultMatchers.status().isUnauthorized());
	}

	@Test
	void loginValidaCamposESenhaErrada() throws Exception {
		mockMvc.perform(MockMvcRequestBuilders.post("/api/auth/login")
						.contentType("application/json")
						.content("{}"))
				.andExpect(MockMvcResultMatchers.status().isBadRequest())
				.andExpect(MockMvcResultMatchers.jsonPath("$.email").exists())
				.andExpect(MockMvcResultMatchers.jsonPath("$.senha").exists());

		mockMvc.perform(MockMvcRequestBuilders.post("/api/auth/login")
						.contentType("application/json")
						.content("{\"email\":\"admin@senai.com\",\"senha\":\"errada\"}"))
				.andExpect(MockMvcResultMatchers.status().isUnauthorized())
				.andExpect(MockMvcResultMatchers.jsonPath("$.erro").value("E-mail ou senha incorretos."));
	}

	@Test
	void uploadValidaClientesNoServidor() throws Exception {
		String token = tokenDe("comum@example.com", "USER");
		String valido = """
				{"codigoCliente":"CTI001","nomeCliente":"Empresa","consultor":"ana souza","segmento":"IND.",
				 "nivelCliente":"A","faturamentoAnual":1000,"servicosContratados":"Firewall",
				 "dataContratacao":"2025-01-15","cidade":"Campinas","uf":"SP"}""";

		// Sem token: rota protegida.
		mockMvc.perform(MockMvcRequestBuilders.post("/api/clientes/validar")
						.contentType("application/json")
						.content("[" + valido + "]"))
				.andExpect(MockMvcResultMatchers.status().isUnauthorized());

		// Lista vazia.
		mockMvc.perform(MockMvcRequestBuilders.post("/api/clientes/validar")
						.header("Authorization", "Bearer " + token)
						.contentType("application/json")
						.content("[]"))
				.andExpect(MockMvcResultMatchers.status().isBadRequest())
				.andExpect(MockMvcResultMatchers.jsonPath("$.erro").value("Envie ao menos um cliente."));

		// Campos obrigatórios e regras: nível D, faturamento negativo, UF com 3 letras.
		mockMvc.perform(MockMvcRequestBuilders.post("/api/clientes/validar")
						.header("Authorization", "Bearer " + token)
						.contentType("application/json")
						.content("""
								[{"codigoCliente":"CTI002","nomeCliente":"","consultor":"x","segmento":"TI",
								  "nivelCliente":"D","faturamentoAnual":-5,"servicosContratados":"Backup",
								  "dataContratacao":"2025-01-15","uf":"SPX"}]"""))
				.andExpect(MockMvcResultMatchers.status().isBadRequest())
				.andExpect(MockMvcResultMatchers.jsonPath("$.nomeCliente").value("O nome do cliente é obrigatório"))
				.andExpect(MockMvcResultMatchers.jsonPath("$.nivelCliente").value("O nível deve ser A, B ou C"))
				.andExpect(MockMvcResultMatchers.jsonPath("$.faturamentoAnual").value("O faturamento deve ser maior que zero"))
				.andExpect(MockMvcResultMatchers.jsonPath("$.uf").exists());

		// Regra de negócio: código duplicado no mesmo envio.
		mockMvc.perform(MockMvcRequestBuilders.post("/api/clientes/validar")
						.header("Authorization", "Bearer " + token)
						.contentType("application/json")
						.content("[" + valido + "," + valido.replace("Empresa", "Outra") + "]"))
				.andExpect(MockMvcResultMatchers.status().isBadRequest())
				.andExpect(MockMvcResultMatchers.jsonPath("$.erro").value("Código de cliente duplicado: CTI001"));

		// Data fora do formato.
		mockMvc.perform(MockMvcRequestBuilders.post("/api/clientes/validar")
						.header("Authorization", "Bearer " + token)
						.contentType("application/json")
						.content("[" + valido.replace("2025-01-15", "31/02/2025") + "]"))
				.andExpect(MockMvcResultMatchers.status().isBadRequest())
				.andExpect(MockMvcResultMatchers.jsonPath("$.erro").exists());
	}

	private String loginToken(String email, String senha) throws Exception {
		String resposta = mockMvc.perform(MockMvcRequestBuilders.post("/api/auth/login")
						.contentType("application/json")
						.content("{\"email\":\"" + email + "\",\"senha\":\"" + senha + "\"}"))
				.andExpect(MockMvcResultMatchers.status().isOk())
				.andReturn().getResponse().getContentAsString();
		return resposta.replaceAll(".*\"token\":\"([^\"]+)\".*", "$1");
	}

	private String tokenDe(String email, String scope) {
		Instant agora = Instant.now();
		JwtClaimsSet claims = JwtClaimsSet.builder()
				.issuer("blinsights")
				.subject(email)
				.issuedAt(agora)
				.expiresAt(agora.plus(5, ChronoUnit.MINUTES))
				.claim("scope", scope)
				.build();
		return jwtEncoder.encode(JwtEncoderParameters.from(
				JwsHeader.with(MacAlgorithm.HS256).build(), claims)).getTokenValue();
	}

	@Test
	void dashboardRequiresValidBearerToken() throws Exception {
		mockMvc.perform(MockMvcRequestBuilders.get("/api/dashboard"))
				.andExpect(MockMvcResultMatchers.status().isUnauthorized());

		Instant agora = Instant.now();
		JwtClaimsSet claims = JwtClaimsSet.builder()
				.issuer("blinsights")
				.subject("test@example.com")
				.issuedAt(agora)
				.expiresAt(agora.plus(5, ChronoUnit.MINUTES))
				.build();
		String token = jwtEncoder.encode(
				JwtEncoderParameters.from(
						JwsHeader.with(MacAlgorithm.HS256).build(),
						claims
				)
		).getTokenValue();

		mockMvc.perform(MockMvcRequestBuilders.get("/api/dashboard")
						.header("Authorization", "Bearer " + token))
				.andExpect(MockMvcResultMatchers.status().isNotFound());

		jdbcTemplate.update(
				"""
				INSERT INTO upload_lote
					(arquivo_nome, status, total_linhas, linhas_validas)
				VALUES ('teste.xlsx', 'PROCESSADO', 1, 1)
				"""
		);
		Long loteId = jdbcTemplate.queryForObject(
				"SELECT MAX(id) FROM upload_lote",
				Long.class
		);
		jdbcTemplate.update(
				"""
				INSERT INTO estatistica_lote (lote_id, gerado_em, resultado)
				VALUES (?, CURRENT_TIMESTAMP, JSON '{"resumo":{"totalClientes":1,"media":1250.0},"insights":[]}')
				""",
				loteId
		);

		mockMvc.perform(MockMvcRequestBuilders.get("/api/dashboard")
						.param("loteId", loteId.toString())
						.header("Authorization", "Bearer " + token))
				.andExpect(MockMvcResultMatchers.status().isOk())
				.andExpect(MockMvcResultMatchers.jsonPath(
						"$.estatisticas.resumo.media"
				).value(1250.0));
	}
}
