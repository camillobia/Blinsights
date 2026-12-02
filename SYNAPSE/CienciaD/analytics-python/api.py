import hmac
import os
from typing import Annotated, Any

from fastapi import Body, FastAPI, HTTPException, Security
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ConfigDict, Field

from banco import get_engine, reservar_lote
from main import LoteIndisponivel, processar_json, processar_lote

app = FastAPI(
    title="Synapse ETL Analytics API",
    version="1.0.0",
    description=(
        "Serviço de ETL do Blinsights. Recebe as linhas da planilha, limpa e padroniza com pandas, "
        "descarta registros inválidos, calcula as estatísticas e grava no PostgreSQL.\n\n"
        "- **/testar**: processa sem gravar nada no banco (público, para demonstração).\n"
        "- **/etl**: processa e grava. Exige o cabeçalho `X-ETL-Key` (botão *Authorize*); "
        "normalmente só a API Java chama esta rota."
    ),
)

# Mostra o botão "Authorize" no Swagger para informar a chave uma única vez.
chave_etl = APIKeyHeader(name="X-ETL-Key", auto_error=False, description="Chave combinada com a API Java")

EXEMPLO_LINHAS = [
    {
        "codigoCliente": "CTI001",
        "nomeCliente": "metalúrgica horizonte",
        "consultor": "ANA SOUZA",
        "segmento": "IND.",
        "nivelCliente": "a",
        "faturamentoAnual": "1.850.000,00",
        "servicosContratados": "Internet Dedicada;Firewall",
        "dataContratacao": "15/01/2025",
        "cidade": "Campinas",
        "uf": "sp",
    },
    {
        "codigoCliente": "CTI002",
        "nomeCliente": "Loja do Bairro",
        "consultor": "joao silva",
        "segmento": "comercio",
        "nivelCliente": "B",
        "faturamentoAnual": 980000,
        "servicosContratados": "Rede;Backup;rede",
        "dataContratacao": "2025-02-10",
        "cidade": "São Paulo",
        "uf": "SP",
    },
    {
        "codigoCliente": "CTI003",
        "nomeCliente": "Clínica Vida Nova",
        "consultor": "maria oliveira",
        "segmento": "saude",
        "nivelCliente": "C",
        "faturamentoAnual": 2300000,
        "servicosContratados": "Firewall;Monitoramento;Suporte",
        "dataContratacao": "2025-03-22",
        "cidade": "Rio de Janeiro",
        "uf": "RJ",
    },
    {
        "codigoCliente": "CTI004",
        "nomeCliente": "Nível inválido",
        "consultor": "Ana Souza",
        "segmento": "TI",
        "nivelCliente": "D",
        "faturamentoAnual": 500000,
        "servicosContratados": "Backup",
        "dataContratacao": "2025-04-01",
    },
    {
        "codigoCliente": "CTI005",
        "nomeCliente": "Faturamento negativo",
        "consultor": "",
        "segmento": "Comércio",
        "nivelCliente": "A",
        "faturamentoAnual": "-10",
        "servicosContratados": "",
        "dataContratacao": "2025-04-01",
    },
    {
        "codigoCliente": "cti001",
        "nomeCliente": "Código repetido",
        "consultor": "Ana Souza",
        "segmento": "Serviços",
        "nivelCliente": "B",
        "faturamentoAnual": 100000,
        "servicosContratados": "Backup",
        "dataContratacao": "2025-05-01",
    },
]


class LoteEntrada(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        json_schema_extra={"examples": [{"recebidas": 6, "linhas": EXEMPLO_LINHAS}]},
    )

    lote_id: int | None = Field(
        default=None,
        alias="loteId",
        gt=0,
        description="Lote criado pela API Java. Se omitido, o Python cria um lote novo (teste pelo Swagger).",
    )
    arquivo_nome: str = Field(default="teste-swagger", alias="arquivoNome", max_length=255)
    recebidas: int = Field(ge=0)
    linhas: list[dict[str, Any]] = Field(min_length=1)


def validar_chave_etl(x_etl_key: str | None) -> None:
    chave_configurada = os.getenv("ETL_API_KEY", "")
    if not chave_configurada:
        raise HTTPException(
            status_code=503,
            detail="ETL_API_KEY não está configurada no serviço Python.",
        )
    if not x_etl_key or not hmac.compare_digest(x_etl_key, chave_configurada):
        raise HTTPException(status_code=401, detail="Chave de integração inválida.")


@app.get("/saude")
@app.get("/")
def saude() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/testar", summary="Processa as linhas sem gravar no banco")
def testar(
    linhas: Annotated[
        list[dict[str, Any]],
        Body(min_length=1, examples=[EXEMPLO_LINHAS]),
    ],
) -> dict[str, Any]:
    """Mostra a limpeza, o descarte de linhas inválidas (lista `avisos`) e as estatísticas."""
    return processar_json(linhas)


@app.post("/etl", summary="Processa as linhas e grava no PostgreSQL")
def receber_etl(
    payload: LoteEntrada,
    x_etl_key: str | None = Security(chave_etl),
) -> dict[str, Any]:
    validar_chave_etl(x_etl_key)

    lote_id = payload.lote_id
    if lote_id is None:
        lote_id = reservar_lote(
            get_engine(), payload.arquivo_nome, payload.recebidas, len(payload.linhas)
        )

    try:
        estatisticas = processar_lote(lote_id, payload.linhas, recebidas=payload.recebidas)
    except LoteIndisponivel as erro:
        raise HTTPException(status_code=409, detail=str(erro)) from erro
    except ValueError as erro:
        # Nenhuma linha válida: o lote fica com status ERRO e o motivo.
        raise HTTPException(status_code=422, detail=str(erro)) from erro

    return {
        "loteId": lote_id,
        "estatisticas": estatisticas,
    }
