package CTI.BackEnd.controller;

import CTI.BackEnd.dto.UsuarioLoginDto;
import CTI.BackEnd.dto.UsuarioDto;
import CTI.BackEnd.model.StatusUsuario;
import CTI.BackEnd.model.Usuario;
import CTI.BackEnd.service.AuthService;
import CTI.BackEnd.service.UsuarioService;

import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.*;

import java.util.Map;

@RestController
@RequestMapping("/api/auth")
public class AuthController {

    private final AuthService authService;
    private final UsuarioService usuarioService;

    public AuthController(AuthService authService, UsuarioService usuarioService) {
        this.authService = authService;
        this.usuarioService = usuarioService;
    }

    /**
     * 200 + token: e-mail e senha corretos e conta APROVADA.
     * 403: senha correta, mas a conta está PENDENTE ou BLOQUEADA.
     * 401: e-mail ou senha incorretos.
     */
    @PostMapping("/login")
    public ResponseEntity<?> login(@Valid @RequestBody UsuarioLoginDto dto) {
        return authService.login(dto.getEmail(), dto.getSenha())
                .<ResponseEntity<?>>map(ResponseEntity::ok)
                .orElseGet(() -> usuarioService.verificarSenha(dto.getEmail(), dto.getSenha())
                        .<ResponseEntity<?>>map(usuario -> erro(HttpStatus.FORBIDDEN,
                                usuario.getStatus() == StatusUsuario.BLOQUEADO
                                        ? "Sua conta está bloqueada. Procure um administrador."
                                        : "Sua conta ainda não foi aprovada por um administrador."))
                        .orElseGet(() -> erro(HttpStatus.UNAUTHORIZED, "E-mail ou senha incorretos.")));
    }

    /** Cadastro público: a senha é gravada com BCrypt e a conta nasce PENDENTE. */
    @PostMapping("/register")
    public ResponseEntity<?> register(@Valid @RequestBody UsuarioDto dto) {
        Usuario usuario = new Usuario();
        usuario.setNome(dto.getNome().trim());
        usuario.setEmail(dto.getEmail().trim());
        usuario.setSenha(dto.getSenha());
        usuario.setMatricula(dto.getMatricula());
        usuario.setTurma(dto.getTurma());

        try {
            return ResponseEntity.status(HttpStatus.CREATED).body(usuarioService.cadastrar(usuario));
        } catch (IllegalArgumentException ex) {
            return erro(HttpStatus.CONFLICT, ex.getMessage());
        }
    }

    /** Dados do usuário dono do token (usado pelo front para recarregar a sessão). */
    @GetMapping("/me")
    public ResponseEntity<Usuario> me(@AuthenticationPrincipal Jwt jwt) {
        return usuarioService.buscarPorEmail(jwt.getSubject())
                .map(ResponseEntity::ok)
                .orElseGet(() -> ResponseEntity.status(HttpStatus.UNAUTHORIZED).build());
    }

    private static ResponseEntity<Map<String, String>> erro(HttpStatus status, String mensagem) {
        return ResponseEntity.status(status).body(Map.of("erro", mensagem));
    }
}
