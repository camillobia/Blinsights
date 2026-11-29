package CTI.BackEnd.service;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import java.time.LocalDate;
import java.util.List;

import CTI.BackEnd.dto.ClienteDTO;
import org.junit.jupiter.api.Test;

class ClienteValidacaoServiceTest {

    private final ClienteValidacaoService service = new ClienteValidacaoService();

    private static ClienteDTO cliente(String codigo, String consultor, String segmento) {
        return new ClienteDTO(codigo, " Loja ", consultor, segmento, "a", 1000.0,
                "Firewall", LocalDate.of(2025, 1, 15), " Campinas ", "sp");
    }

    @Test
    void padronizaTextos() {
        ClienteDTO resultado = service.validar(List.of(
                cliente("CTI001", "  MARIA   DE SOUZA ", "IND. / comercio"))).get(0);

        assertEquals("Maria de Souza", resultado.consultor());
        assertEquals("Indústria / Comércio", resultado.segmento());
        assertEquals("Loja", resultado.nomeCliente());
        assertEquals("A", resultado.nivelCliente());
        assertEquals("Campinas", resultado.cidade());
        assertEquals("SP", resultado.uf());
    }

    @Test
    void sinonimoTiViraTecnologia() {
        assertEquals("Tecnologia", service.validar(List.of(cliente("CTI001", "ana", "TI"))).get(0).segmento());
    }

    @Test
    void recusaCodigoDuplicadoSemDiferenciarMaiusculas() {
        IllegalArgumentException erro = assertThrows(IllegalArgumentException.class, () ->
                service.validar(List.of(cliente("cti001", "ana", "Saúde"), cliente("CTI001", "ana", "Saúde"))));
        assertEquals("Código de cliente duplicado: CTI001", erro.getMessage());
    }
}
