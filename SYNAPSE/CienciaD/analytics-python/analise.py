from collections import Counter
from typing import Any

import pandas as pd
from scipy import stats


def _contagem(df: pd.DataFrame, coluna: str, rotulo: str) -> list[dict[str, Any]]:
    if df.empty or coluna not in df:
        return []

    contagens = df[coluna].replace("", pd.NA).fillna("Não informado").value_counts()
    return [{rotulo: str(chave), "clientes": int(valor)} for chave, valor in contagens.items()]


def interpretar_correlacao(coeficiente: float | None) -> str:
    """Classifica a força da correlação pelo valor absoluto do coeficiente."""
    if coeficiente is None:
        return "Dados insuficientes para calcular a correlação."
    forca = abs(coeficiente)
    if forca < 0.1:
        nivel = "inexistente"
    elif forca < 0.3:
        nivel = "fraca"
    elif forca < 0.7:
        nivel = "moderada"
    else:
        nivel = "forte"
    if nivel == "inexistente":
        return "Não há relação entre a quantidade de serviços e o faturamento."
    sentido = "positiva" if coeficiente > 0 else "negativa"
    return f"Correlação {nivel} e {sentido} entre a quantidade de serviços e o faturamento."


def _correlacao(df: pd.DataFrame) -> dict[str, Any]:
    """Pearson (relação linear) e Spearman (relação de ordem) entre nº de serviços e faturamento."""
    vazio = {"pearson": None, "spearman": None, "interpretacao": interpretar_correlacao(None)}
    if df.empty or "servicos_quantidade" not in df or "faturamento_anual" not in df:
        return vazio

    dados = df[["servicos_quantidade", "faturamento_anual"]].apply(
        pd.to_numeric, errors="coerce"
    ).dropna()
    # Com menos de 3 pontos ou uma coluna constante, o coeficiente não é definido.
    if len(dados) < 3 or dados.nunique().min() < 2:
        return vazio

    pearson = float(stats.pearsonr(dados["servicos_quantidade"], dados["faturamento_anual"])[0])
    spearman = float(stats.spearmanr(dados["servicos_quantidade"], dados["faturamento_anual"])[0])
    return {
        "pearson": round(pearson, 4),
        "spearman": round(spearman, 4),
        "interpretacao": interpretar_correlacao(pearson),
    }


def calcular(df: pd.DataFrame, linhas_recebidas: int = 0) -> dict[str, Any]:
    faturamento = (
        pd.to_numeric(df["faturamento_anual"], errors="coerce").dropna()
        if not df.empty and "faturamento_anual" in df
        else pd.Series(dtype=float)
    )
    tem_dados = not faturamento.empty
    media = float(faturamento.mean()) if tem_dados else 0.0
    desvio = float(faturamento.std(ddof=1)) if len(faturamento) > 1 else 0.0
    minimo = float(faturamento.min()) if tem_dados else 0.0
    maximo = float(faturamento.max()) if tem_dados else 0.0
    q1 = float(faturamento.quantile(0.25)) if tem_dados else 0.0
    q3 = float(faturamento.quantile(0.75)) if tem_dados else 0.0

    resumo = {
        "totalClientes": int(len(df)),
        "totalFaturamento": float(faturamento.sum()) if tem_dados else 0.0,
        "media": media,
        "mediana": float(faturamento.median()) if tem_dados else 0.0,
        "desvioPadrao": desvio,
        "minimo": minimo,
        "maximo": maximo,
        "amplitude": maximo - minimo,
        "quartil1": q1,
        "quartil3": q3,
        "intervaloInterquartil": q3 - q1,
        # Em porcentagem: desvio padrão ÷ média × 100.
        "coeficienteVariacao": round(desvio / media * 100, 2) if media else 0.0,
        "linhasRecebidas": int(max(linhas_recebidas, len(df))),
        "linhasValidas": int(len(df)),
    }

    por_segmento = _contagem(df, "segmento", "segmento")
    por_nivel = _contagem(df, "nivel_cliente", "nivel")
    por_consultor = _contagem(df, "consultor", "consultor")

    contagem_servicos: Counter[str] = Counter()
    if not df.empty and "servicos_contratados" in df:
        for servicos in df["servicos_contratados"]:
            contagem_servicos.update(servicos)
    por_servico = [
        {"servico": servico, "clientes": quantidade}
        for servico, quantidade in contagem_servicos.most_common()
    ]

    por_mes: list[dict[str, Any]] = []
    if not df.empty and "mes_contratacao" in df:
        contagens_mes = df["mes_contratacao"].dropna().value_counts().sort_index()
        por_mes = [
            {"mes": str(mes), "contratos": int(quantidade)}
            for mes, quantidade in contagens_mes.items()
        ]

    top_clientes: list[dict[str, Any]] = []
    if not df.empty:
        top = df.nlargest(10, "faturamento_anual")
        top_clientes = [
            {
                "codigoCliente": str(linha["codigo_cliente"]),
                "nomeCliente": str(linha["nome_cliente"]),
                "faturamentoAnual": float(linha["faturamento_anual"]),
            }
            for _, linha in top.iterrows()
        ]

    return {
        "resumo": resumo,
        "porSegmento": por_segmento,
        "porNivel": por_nivel,
        "porConsultor": por_consultor,
        "porServico": por_servico,
        "porMes": por_mes,
        "topClientes": top_clientes,
        "correlacao": _correlacao(df),
    }
