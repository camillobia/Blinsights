import json
from pathlib import Path
from typing import Any

from analise import calcular
from banco import get_engine, marcar_erro, salvar_dados, status_lote
from insights import gerar_insights
from limpeza import tratar


def processar_json(dados_brutos: list[dict[str, Any]]) -> dict[str, Any]:
    df_limpo, avisos = tratar(dados_brutos)
    estatisticas = calcular(df_limpo, linhas_recebidas=len(dados_brutos))
    estatisticas["insights"] = gerar_insights(estatisticas)
    estatisticas["avisos"] = avisos
    return estatisticas


class LoteIndisponivel(Exception):
    """O lote não existe ou já foi processado: nada é gravado e o lote não é alterado."""


def processar_lote(
    lote_id: int,
    dados_brutos: list[dict[str, Any]],
    engine=None,
    recebidas: int | None = None,
) -> dict[str, Any]:
    banco = engine or get_engine()
    status = status_lote(banco, lote_id)
    if status is None:
        raise LoteIndisponivel(f"O lote {lote_id} não existe.")
    if status != "PROCESSANDO":
        raise LoteIndisponivel(f"O lote {lote_id} já está com status {status} e não pode ser reprocessado.")
    try:
        df_limpo, avisos = tratar(dados_brutos)
        if df_limpo.empty:
            raise ValueError("Nenhuma linha válida para gravar: " + "; ".join(avisos))
        total = max(recebidas or 0, len(dados_brutos))
        estatisticas = calcular(df_limpo, linhas_recebidas=total)
        estatisticas["insights"] = gerar_insights(estatisticas)
        estatisticas["avisos"] = avisos
        salvar_dados(banco, lote_id, df_limpo, estatisticas)
        return estatisticas
    except Exception as erro:
        marcar_erro(banco, lote_id, str(erro))
        raise


def main() -> None:
    arquivo = Path(__file__).resolve().parent / "amostras" / "clientes_exemplo.json"
    with arquivo.open("r", encoding="utf-8") as f:
        dados = json.load(f)

    resultado = processar_json(dados)
    print(json.dumps(resultado, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
