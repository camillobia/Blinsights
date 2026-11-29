// Gera o relatório de validação em CSV (abre direto no Excel em português: separador ";" e UTF-8 com BOM).

const TIPOS_AVISO = ['Padronização', 'Espaço desnecessário']

function celula(valor) {
  const texto = valor === null || valor === undefined ? '' : String(valor)
  return /[";\r\n]/.test(texto) ? `"${texto.replace(/"/g, '""')}"` : texto
}

const linhaCsv = (valores) => valores.map(celula).join(';')

/**
 * Monta o conteúdo do CSV: um resumo no topo e, abaixo, uma linha por ocorrência,
 * ordenadas pela linha da planilha.
 */
export function gerarCsvRelatorio(erros, { arquivo = '', totalLinhas = 0, validos = 0, comErro = 0 } = {}) {
  const ocorrencias = [...erros].sort((a, b) => (a.linha || 0) - (b.linha || 0))

  const linhas = [
    linhaCsv(['Relatório de validação', arquivo]),
    linhaCsv(['Linhas lidas', totalLinhas]),
    linhaCsv(['Registros válidos', validos]),
    linhaCsv(['Registros com erro', comErro]),
    linhaCsv(['Ocorrências', ocorrencias.length]),
    '',
    linhaCsv(['Linha', 'Campo', 'Tipo', 'Descrição', 'Impede o envio?'])
  ]

  if (!ocorrencias.length) {
    linhas.push(linhaCsv(['-', '-', '-', 'Nenhuma ocorrência encontrada.', 'Não']))
  }

  for (const erro of ocorrencias) {
    linhas.push(linhaCsv([
      erro.linha || 'cabeçalho',
      erro.campo,
      erro.tipo,
      erro.descricao,
      TIPOS_AVISO.includes(erro.tipo) ? 'Não' : 'Sim'
    ]))
  }

  return '﻿' + linhas.join('\r\n') + '\r\n'
}

/** Nome do arquivo baixado: "relatorio-<planilha>.csv". */
export function nomeRelatorio(arquivo) {
  const base = (arquivo || 'planilha')
    .replace(/\.[^.]+$/, '')
    .replace(/[^\p{L}\p{N}-]+/gu, '_')
    .replace(/^_+|_+$/g, '')
  return `relatorio-${base || 'planilha'}.csv`
}

/**
 * Faz o navegador baixar um texto como arquivo.
 * O endereço temporário (blob) só é liberado depois de alguns segundos: se for liberado logo
 * após o clique, Edge e Firefox cancelam o download.
 */
export function baixarArquivo(nome, conteudo, tipo = 'text/csv;charset=utf-8') {
  const url = URL.createObjectURL(new Blob([conteudo], { type: tipo }))
  const link = document.createElement('a')
  link.href = url
  link.download = nome
  link.rel = 'noopener'
  link.style.display = 'none'
  document.body.appendChild(link)
  link.click()
  setTimeout(() => {
    link.remove()
    URL.revokeObjectURL(url)
  }, 10000)
}
