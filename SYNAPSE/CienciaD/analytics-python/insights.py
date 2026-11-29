from typing import Any


def brl(valor: float) -> str:
    formatado = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {formatado}"


def plural(quantidade: int, singular: str, plural_: str) -> str:
    return f"{quantidade} {singular if quantidade == 1 else plural_}"


def gerar_insights(estatisticas: dict[str, Any]) -> list[str]:
    resumo = estatisticas["resumo"]
    insights: list[str] = []

    if resumo["totalClientes"]:
        insights.append(
            f"Foram analisados {plural(resumo['totalClientes'], 'cliente', 'clientes')}, "
            f"com faturamento total de {brl(resumo['totalFaturamento'])}."
        )
        insights.append(
            f"O faturamento médio anual por cliente é {brl(resumo['media'])} "
            f"e a mediana é {brl(resumo['mediana'])}."
        )

        media, mediana = resumo["media"], resumo["mediana"]
        if mediana and media > mediana * 1.1:
            insights.append(
                "A média está acima da mediana: poucos clientes de faturamento alto puxam a média para cima."
            )
        elif mediana and media < mediana * 0.9:
            insights.append(
                "A média está abaixo da mediana: alguns clientes de faturamento baixo puxam a média para baixo."
            )

    if resumo.get("totalClientes", 0) > 1:
        cv = resumo.get("coeficienteVariacao", 0.0)
        dispersao = "baixa" if cv < 15 else "moderada" if cv < 30 else "alta"
        cv_texto = f"{cv:.1f}".replace(".", ",")
        insights.append(
            f"O coeficiente de variação é {cv_texto}%, o que indica dispersão {dispersao} "
            "do faturamento entre os clientes."
        )

    if estatisticas["porSegmento"]:
        segmento = estatisticas["porSegmento"][0]
        insights.append(
            f"O segmento {segmento['segmento']} concentra "
            f"{plural(segmento['clientes'], 'cliente', 'clientes')}."
        )

    if estatisticas["porNivel"]:
        nivel = estatisticas["porNivel"][0]
        insights.append(
            f"O nível {nivel['nivel']} é o mais frequente, "
            f"com {plural(nivel['clientes'], 'cliente', 'clientes')}."
        )

    if estatisticas["porServico"]:
        servico = estatisticas["porServico"][0]
        insights.append(
            f"O serviço {servico['servico']} aparece em "
            f"{plural(servico['clientes'], 'contrato', 'contratos')}."
        )

    correlacao = estatisticas.get("correlacao") or {}
    if correlacao.get("pearson") is not None:
        coeficiente = f"{correlacao['pearson']:.2f}".replace(".", ",")
        insights.append(
            f"{correlacao['interpretacao'].rstrip('.')} (Pearson {coeficiente})."
        )

    return insights
