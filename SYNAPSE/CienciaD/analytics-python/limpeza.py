import re
from datetime import datetime
from typing import Any, List, Tuple

import pandas as pd


SEGMENTOS = {
    "IND.": "Indústria",
    "INDUSTRIA": "Indústria",
    "INDÚSTRIA": "Indústria",
    "COMERCIO": "Comércio",
    "COMÉRCIO": "Comércio",
    "SERVICOS": "Serviços",
    "SERVIÇOS": "Serviços",
    "EDUCACAO": "Educação",
    "EDUCAÇÃO": "Educação",
    "SAUDE": "Saúde",
    "SAÚDE": "Saúde",
    "TECNOLOGIA": "Tecnologia",
    "TI": "Tecnologia",
    "FINANCEIRO": "Financeiro",
    "PUBLICO": "Público",
    "PÚBLICO": "Público",
}

# Palavras que ficam em minúsculo no meio de nomes próprios: "Maria de Souza", "Loja do Bairro".
PREPOSICOES = {"de", "da", "do", "das", "dos", "e"}

NIVEIS_VALIDOS = {"A", "B", "C"}


def limpar_texto(valor: Any) -> str:
    if valor is None or (not isinstance(valor, (list, dict)) and pd.isna(valor)):
        return ""
    return str(valor).strip()


def titulo(valor: Any) -> str:
    texto = limpar_texto(valor)
    if not texto:
        return ""
    partes = texto.lower().split()
    return " ".join(
        parte if indice > 0 and parte in PREPOSICOES else parte.capitalize()
        for indice, parte in enumerate(partes)
    )


def padronizar_segmento(valor: Any) -> str:
    texto = limpar_texto(valor)
    if not texto:
        return ""
    return " / ".join(
        SEGMENTOS.get(parte.strip().upper(), parte.strip().title())
        for parte in texto.split("/")
        if parte.strip()
    )


def padronizar_servicos(valor: Any) -> list[str]:
    """Separa por ';', tira espaços, descarta vazios e remove repetidos (sem diferenciar maiúsculas)."""
    texto = limpar_texto(valor)
    if not texto:
        return []
    servicos: list[str] = []
    vistos: set[str] = set()
    for item in texto.split(";"):
        nome = " ".join(item.split())
        if nome and nome.lower() not in vistos:
            vistos.add(nome.lower())
            servicos.append(nome)
    return servicos


def parse_numero(valor: Any) -> float:
    """Aceita 1850000, 1850000.50, 1.850.000, 1.850.000,50 e R$ 1.850.000,50."""
    if valor is None or isinstance(valor, bool):
        return float("nan")
    if isinstance(valor, (int, float)):
        return float(valor)

    texto = re.sub(r"\s", "", limpar_texto(valor).replace("R$", "").replace("%", ""))
    if not texto or not re.fullmatch(r"-?[0-9.,]+", texto):
        return float("nan")

    tem_ponto, tem_virgula = "." in texto, "," in texto
    if tem_ponto and tem_virgula:
        # O último símbolo é o separador decimal.
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")
        else:
            texto = texto.replace(",", "")
    elif tem_virgula:
        # Uma vírgula só = decimal; várias = separador de milhar.
        texto = texto.replace(",", "") if texto.count(",") > 1 else texto.replace(",", ".")
    elif tem_ponto and re.fullmatch(r"-?\d{1,3}(\.\d{3})+", texto):
        texto = texto.replace(".", "")

    try:
        return float(texto)
    except ValueError:
        return float("nan")


def parse_data(valor: Any) -> Any:
    """Aceita AAAA-MM-DD (com ou sem hora) e DD/MM/AAAA. Data inexistente vira NaT."""
    if isinstance(valor, (datetime, pd.Timestamp)):
        return pd.Timestamp(valor)
    texto = limpar_texto(valor)
    if not texto:
        return pd.NaT
    for formato in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return pd.Timestamp(datetime.strptime(texto[:10], formato))
        except ValueError:
            continue
    return pd.NaT


def tratar(bruto: List[dict]) -> Tuple[pd.DataFrame, List[str]]:
    """Limpa e padroniza as linhas. Devolve o DataFrame só com as linhas válidas e a lista de avisos."""
    if not bruto:
        return pd.DataFrame(), []

    df = pd.DataFrame(bruto)
    colunas = {
        "codigoCliente": "codigo_cliente",
        "nomeCliente": "nome_cliente",
        "consultor": "consultor",
        "segmento": "segmento",
        "nivelCliente": "nivel_cliente",
        "faturamentoAnual": "faturamento_anual",
        "servicosContratados": "servicos_contratados",
        "dataContratacao": "data_contratacao",
        "cidadeUf": "cidade_uf",
    }
    df = df.rename(columns=colunas)

    def coluna(nome: str, padrao: Any = "") -> pd.Series:
        return df[nome] if nome in df else pd.Series(padrao, index=df.index)

    df["codigo_cliente"] = coluna("codigo_cliente").map(limpar_texto).str.upper()
    df["nome_cliente"] = coluna("nome_cliente").map(titulo)
    df["consultor"] = coluna("consultor").map(titulo)
    df["segmento"] = coluna("segmento").map(padronizar_segmento)
    df["nivel_cliente"] = coluna("nivel_cliente").map(
        lambda x: limpar_texto(x).upper()
    )
    df["faturamento_anual"] = coluna("faturamento_anual", None).map(parse_numero)
    df["servicos_contratados"] = coluna("servicos_contratados").map(
        padronizar_servicos
    )
    df["data_contratacao"] = pd.to_datetime(
        coluna("data_contratacao").map(parse_data)
    )

    cidade_uf = df.get("cidade_uf", pd.Series("", index=df.index))
    cidade_legada = cidade_uf.map(
        lambda x: limpar_texto(x).split("/")[0].strip()
        if "/" in limpar_texto(x)
        else limpar_texto(x)
    )
    uf_legada = cidade_uf.map(
        lambda x: limpar_texto(x).split("/")[-1].strip().upper()
        if "/" in limpar_texto(x)
        else ""
    )
    df["cidade"] = df.get("cidade", cidade_legada).map(limpar_texto)
    df["uf"] = df.get("uf", uf_legada).map(limpar_texto).str.upper()

    df["mes_contratacao"] = df["data_contratacao"].dt.strftime("%Y-%m")
    df["servicos_quantidade"] = df["servicos_contratados"].map(len)

    # ---- Descarte: proteção final antes de gravar (front e Java já barram estes casos) ----
    avisos: list[str] = []
    descartar: list[int] = []
    codigos_vistos: set[str] = set()
    for indice, linha in df.iterrows():
        codigo = linha["codigo_cliente"] or f"linha {indice + 1}"
        motivos = []
        for campo in ("codigo_cliente", "nome_cliente", "consultor", "segmento"):
            if not linha[campo]:
                motivos.append(f"{campo} vazio")
        if linha["nivel_cliente"] not in NIVEIS_VALIDOS:
            motivos.append(f"nível '{linha['nivel_cliente']}' inválido")
        if pd.isna(linha["faturamento_anual"]) or linha["faturamento_anual"] <= 0:
            motivos.append("faturamento inválido")
        if not linha["servicos_contratados"]:
            motivos.append("nenhum serviço informado")
        if linha["codigo_cliente"] and linha["codigo_cliente"] in codigos_vistos:
            motivos.append("código duplicado")

        if motivos:
            descartar.append(indice)
            avisos.append(f"Linha descartada ({codigo}): {', '.join(motivos)}")
            continue

        codigos_vistos.add(linha["codigo_cliente"])
        if pd.isna(linha["data_contratacao"]):
            avisos.append(f"Data inválida para {linha['nome_cliente']}")

    df = df.drop(index=descartar).reset_index(drop=True)
    return df, avisos
