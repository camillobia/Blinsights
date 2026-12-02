package CTI.BackEnd.service;

import CTI.BackEnd.model.Usuario;
import CTI.BackEnd.model.PerfilUsuario;
import CTI.BackEnd.model.StatusUsuario;
import CTI.BackEnd.repository.UsuarioRepository;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.Optional;

@Service
public class UsuarioService {

    private final UsuarioRepository usuarioRepository;
    private final PasswordEncoder passwordEncoder;

    public UsuarioService(UsuarioRepository usuarioRepository, PasswordEncoder passwordEncoder) {
        this.usuarioRepository = usuarioRepository;
        this.passwordEncoder = passwordEncoder;
    }

    public List<Usuario> listarTodos() {
        return usuarioRepository.findAll();
    }

    public Optional<Usuario> buscarPorId(Long id) {
        return usuarioRepository.findById(id);
    }

    public Optional<Usuario> buscarPorEmail(String email) {
        if (email == null || email.isBlank()) {
            return Optional.empty();
        }
        return usuarioRepository.findByEmailIgnoreCase(email.trim());
    }

    public Usuario salvar(Usuario usuario) {
        usuario.setPerfil(usuario.getPerfil() == null ? PerfilUsuario.USER : usuario.getPerfil());
        usuario.setStatus(usuario.getStatus() == null ? StatusUsuario.PENDENTE : usuario.getStatus());
        return usuarioRepository.save(usuario);
    }

    public Usuario cadastrar(Usuario usuario) {
        if (usuarioRepository.findByEmailIgnoreCase(usuario.getEmail()).isPresent()) {
            throw new IllegalArgumentException("Já existe uma conta com este e-mail.");
        }
        usuario.setSenha(passwordEncoder.encode(usuario.getSenha()));
        usuario.setPerfil(PerfilUsuario.USER);
        usuario.setStatus(StatusUsuario.PENDENTE);
        return usuarioRepository.save(usuario);
    }

    /** Usuário com e-mail e senha corretos, aprovado ou não. */
    public Optional<Usuario> verificarSenha(String email, String senha) {
        if (email == null || email.isBlank() || senha == null) {
            return Optional.empty();
        }
        return usuarioRepository.findByEmailIgnoreCase(email.trim())
                .filter(usuario -> senhaConfere(usuario, senha));
    }

    /** Login só é liberado para contas APROVADAS. */
    public Optional<Usuario> autenticar(String email, String senha) {
        return verificarSenha(email, senha)
                .filter(usuario -> usuario.getStatus() == null
                        || usuario.getStatus() == StatusUsuario.APROVADO);
    }

    private boolean senhaConfere(Usuario usuario, String senha) {
        String salva = usuario.getSenha();
        if (salva == null) {
            return false;
        }
        // Contas antigas guardavam a senha sem hash: no primeiro login ela vira BCrypt.
        // Um valor que já é hash BCrypt ("$2...") nunca é comparado como texto.
        if (!salva.startsWith("$2") && senha.equals(salva)) {
            usuario.setSenha(passwordEncoder.encode(senha));
            usuarioRepository.save(usuario);
            return true;
        }
        return passwordEncoder.matches(senha, salva);
    }

    public void deletar(Long id) {
        usuarioRepository.deleteById(id);
    }
}