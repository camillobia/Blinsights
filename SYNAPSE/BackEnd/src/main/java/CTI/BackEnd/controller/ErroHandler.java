package CTI.BackEnd.controller;

import org.springframework.http.ResponseEntity;
import org.springframework.validation.FieldError;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.method.annotation.HandlerMethodValidationException;
import org.springframework.web.server.ResponseStatusException;

import java.util.HashMap;
import java.util.Map;

@RestControllerAdvice
public class ErroHandler {

    @ExceptionHandler(MethodArgumentNotValidException.class)
    public ResponseEntity<Map<String, String>> tratarErros(
            MethodArgumentNotValidException ex) {

        Map<String, String> erros = new HashMap<>();

        ex.getBindingResult()
                .getFieldErrors()
                .forEach(erro ->
                        erros.put(
                                erro.getField(),
                                erro.getDefaultMessage()
                        )
                );

        return ResponseEntity.badRequest().body(erros);
    }

    @ExceptionHandler(HandlerMethodValidationException.class)
    public ResponseEntity<Map<String, String>> tratarErrosValidacao(
            HandlerMethodValidationException ex) {

        Map<String, String> erros = new HashMap<>();

        // Erros de campo de cada cliente (@Valid ClienteDTO) e erros da lista inteira (@NotEmpty).
        ex.getParameterValidationResults()
                .forEach(resultado ->
                        resultado.getResolvableErrors()
                                .forEach(erro ->
                                        erros.put(
                                                erro instanceof FieldError campo ? campo.getField() : "erro",
                                                erro.getDefaultMessage()
                                        )
                                )
                );

        return ResponseEntity.badRequest().body(erros);
    }

    /** Erros lançados pelos services (ex.: falha no Python, nenhum lote processado). */
    @ExceptionHandler(ResponseStatusException.class)
    public ResponseEntity<Map<String, String>> tratarErroStatus(
            ResponseStatusException ex) {

        Map<String, String> erro = new HashMap<>();
        erro.put("erro", ex.getReason() == null ? "Não foi possível concluir a operação." : ex.getReason());
        return ResponseEntity.status(ex.getStatusCode()).body(erro);
    }

    @ExceptionHandler(HttpMessageNotReadableException.class)
    public ResponseEntity<Map<String, String>> tratarJsonInvalido(
            HttpMessageNotReadableException ex) {

        Map<String, String> erro = new HashMap<>();
        erro.put("mensagem", "Dados inválidos");
        erro.put("erro", "JSON inválido ou data fora do formato ISO (AAAA-MM-DD).");
        return ResponseEntity.badRequest().body(erro);
    }

    @ExceptionHandler(IllegalArgumentException.class)
    public ResponseEntity<Map<String, String>> tratarErroRegra(
            IllegalArgumentException ex) {

        Map<String, String> erro = new HashMap<>();

        erro.put("erro", ex.getMessage());

        return ResponseEntity.badRequest().body(erro);
    }
}