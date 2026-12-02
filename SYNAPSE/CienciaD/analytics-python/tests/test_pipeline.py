import json
import math
import os
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from sqlalchemy import create_engine, text

from api import saude, testar
from banco import reservar_lote
from limpeza import (
    padronizar_segmento,
    padronizar_servicos,
    parse_data,
    parse_numero,
    titulo,
    tratar,
)
from main import processar_json, processar_lote


ROOT = Path(__file__).resolve().parents[1]


def amostra():
    return json.loads(
        (ROOT / "amostras" / "clientes_exemplo.json").read_text(encoding="utf-8")
    )


class PipelineTest(unittest.TestCase):
    def test_api_de_saude_e_teste_nao_persistente(self):
        self.assertEqual(saude(), {"status": "ok"})
        # /testar é público e não grava nada no banco.
        resultado = testar(amostra())
        self.assertEqual(resultado["resumo"]["totalClientes"], 3)

    def test_etl_exige_chave(self):
        from fastapi import HTTPException
        from api import validar_chave_etl
        with patch.dict(os.environ, {"ETL_API_KEY": "chave-de-teste"}):
            with self.assertRaises(HTTPException) as ctx:
                validar_chave_etl("errada")
            self.assertEqual(ctx.exception.status_code, 401)
            validar_chave_etl("chave-de-teste")

    def test_nao_reprocessa_lote_inexistente_ou_ja_processado(self):
        from main import LoteIndisponivel
        engine = create_engine("sqlite+pysqlite:///:memory:")
        try:
            with self.assertRaises(LoteIndisponivel):
                processar_lote(999, amostra(), engine)

            lote_id = reservar_lote(engine, "clientes.xlsx", 3, 3)
            processar_lote(lote_id, amostra(), engine)
            with self.assertRaises(LoteIndisponivel):
                processar_lote(lote_id, amostra(), engine)

            with engine.connect() as conn:
                status = conn.execute(
                    text("SELECT status FROM upload_lote WHERE id = :id"), {"id": lote_id}
                ).scalar_one()
            # O lote já processado continua PROCESSADO (não vira ERRO).
            self.assertEqual(status, "PROCESSADO")
        finally:
            engine.dispose()

    def test_lote_sem_linhas_validas_fica_com_erro(self):
        engine = create_engine("sqlite+pysqlite:///:memory:")
        try:
            lote_id = reservar_lote(engine, "ruim.xlsx", 1, 1)
            with self.assertRaises(ValueError):
                processar_lote(lote_id, [{**amostra()[0], "nivelCliente": "Z"}], engine)
            with engine.connect() as conn:
                status = conn.execute(
                    text("SELECT status FROM upload_lote WHERE id = :id"), {"id": lote_id}
                ).scalar_one()
            self.assertEqual(status, "ERRO")
        finally:
            engine.dispose()

    def test_processa_dados_para_o_contrato_do_dashboard(self):
        resultado = processar_json(amostra())

        self.assertEqual(resultado["resumo"]["totalClientes"], 3)
        self.assertAlmostEqual(resultado["resumo"]["totalFaturamento"], 5_130_000)
        self.assertEqual(len(resultado["porSegmento"]), 3)
        self.assertEqual(resultado["porNivel"][0]["nivel"], "A")
        self.assertEqual(resultado["porServico"][0]["servico"], "Firewall")
        self.assertEqual(resultado["porMes"][0]["mes"], "2025-01")
        self.assertTrue(resultado["insights"])
        self.assertEqual(resultado["topClientes"][0]["codigoCliente"], "CTI003")

    def test_processa_e_persiste_lote_completo(self):
        engine = create_engine("sqlite+pysqlite:///:memory:")
        try:
            lote_id = reservar_lote(engine, "clientes.xlsx", 4, 3)
            estatisticas = processar_lote(lote_id, amostra(), engine)

            with engine.connect() as conn:
                status = conn.execute(
                    text("SELECT status FROM upload_lote WHERE id = :id"),
                    {"id": lote_id},
                ).scalar_one()
                clientes = conn.execute(
                    text("SELECT COUNT(*) FROM cliente WHERE lote_id = :id"),
                    {"id": lote_id},
                ).scalar_one()
                contratos = conn.execute(
                    text("SELECT COUNT(*) FROM contrato WHERE lote_id = :id"),
                    {"id": lote_id},
                ).scalar_one()
                media = conn.execute(
                    text(
                        "SELECT json_extract(resultado, '$.resumo.media') "
                        "FROM estatistica_lote WHERE lote_id = :id"
                    ),
                    {"id": lote_id},
                ).scalar_one()

            self.assertEqual(status, "PROCESSADO")
            self.assertEqual(clientes, 3)
            self.assertEqual(contratos, 7)
            self.assertEqual(media, estatisticas["resumo"]["media"])
        finally:
            engine.dispose()


class LimpezaTest(unittest.TestCase):
    def test_nomes_mantem_preposicoes_em_minusculo(self):
        self.assertEqual(titulo("  MARIA   DE SOUZA "), "Maria de Souza")
        self.assertEqual(titulo("loja do bairro"), "Loja do Bairro")
        self.assertEqual(titulo("de paula"), "De Paula")

    def test_valores_em_varios_formatos(self):
        self.assertEqual(parse_numero("R$ 1.850.000,50"), 1850000.5)
        self.assertEqual(parse_numero("1.850.000"), 1850000.0)
        self.assertEqual(parse_numero("1850000.50"), 1850000.5)
        self.assertEqual(parse_numero(980000), 980000.0)
        self.assertTrue(math.isnan(parse_numero("abc")))

    def test_datas_iso_e_brasileira(self):
        self.assertEqual(str(parse_data("2025-01-05").date()), "2025-01-05")
        self.assertEqual(str(parse_data("05/01/2025").date()), "2025-01-05")
        self.assertTrue(parse_data("31/02/2025") is pd.NaT)

    def test_servicos_sem_repeticao_e_sinonimo_ti(self):
        self.assertEqual(
            padronizar_servicos(" Firewall ; ;Backup;firewall"), ["Firewall", "Backup"]
        )
        self.assertEqual(padronizar_segmento("TI"), "Tecnologia")

    def test_descarta_linhas_invalidas(self):
        linhas = amostra() + [
            {**amostra()[0], "codigoCliente": "CTI001"},  # código duplicado
            {**amostra()[0], "codigoCliente": "CTI009", "nivelCliente": "D"},
            {**amostra()[0], "codigoCliente": "CTI010", "faturamentoAnual": "-5"},
        ]
        df, avisos = tratar(linhas)
        self.assertEqual(len(df), 3)
        self.assertEqual(sum(a.startswith("Linha descartada") for a in avisos), 3)


class EstatisticasTest(unittest.TestCase):
    def test_medidas_de_dispersao(self):
        resumo = processar_json(amostra())["resumo"]
        self.assertAlmostEqual(resumo["amplitude"], 1_320_000)
        self.assertAlmostEqual(resumo["quartil1"], 1_415_000)
        self.assertAlmostEqual(resumo["quartil3"], 2_075_000)
        self.assertAlmostEqual(resumo["intervaloInterquartil"], 660_000)
        self.assertAlmostEqual(resumo["coeficienteVariacao"], 39.24)

    def test_correlacao_com_scipy(self):
        correlacao = processar_json(amostra())["correlacao"]
        self.assertIsNotNone(correlacao["pearson"])
        self.assertIn("Correlação", correlacao["interpretacao"])


if __name__ == "__main__":
    unittest.main()
