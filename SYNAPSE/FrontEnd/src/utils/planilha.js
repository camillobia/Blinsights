// Conversões usadas na leitura da planilha. Ficam fora da store para serem
// reaproveitadas e testadas sozinhas. As regras são as mesmas do Python (limpeza.py).
import * as XLSX from 'xlsx'

const doisDigitos = (n) => String(n).padStart(2, '0')

// Confere se dia/mês/ano formam uma data que existe (31/02 não existe).
function dataExiste(ano, mes, dia) {
  const data = new Date(Date.UTC(ano, mes - 1, dia))
  return data.getUTCFullYear() === ano && data.getUTCMonth() === mes - 1 && data.getUTCDate() === dia
}

function montar(ano, mes, dia) {
  return dataExiste(ano, mes, dia) ? `${ano}-${doisDigitos(mes)}-${doisDigitos(dia)}` : null
}

/**
 * Converte a data da planilha para AAAA-MM-DD (formato que o Java espera).
 * Aceita: objeto Date, número serial do Excel, "dd/mm/aaaa" (dia e mês com 1 ou 2 dígitos)
 * e "aaaa-mm-dd" (com ou sem hora). Devolve null se a data for inválida.
 */
export function converterData(valor) {
  if (valor instanceof Date && !Number.isNaN(valor.getTime())) {
    return montar(valor.getFullYear(), valor.getMonth() + 1, valor.getDate())
  }

  if (typeof valor === 'number') {
    const data = XLSX.SSF.parse_date_code(valor)
    return data ? montar(data.y, data.m, data.d) : null
  }

  if (typeof valor === 'string') {
    const texto = valor.trim()

    const brasileira = texto.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/)
    if (brasileira) {
      const [, dia, mes, ano] = brasileira
      return montar(Number(ano), Number(mes), Number(dia))
    }

    const iso = texto.match(/^(\d{4})-(\d{2})-(\d{2})(?:[T ].*)?$/)
    if (iso) {
      const [, ano, mes, dia] = iso
      return montar(Number(ano), Number(mes), Number(dia))
    }
  }

  return null
}

/**
 * Converte o faturamento em número. Aceita 1850000, "1850000.50", "1.850.000",
 * "1.850.000,50" e "R$ 1.850.000,50". Devolve NaN se não for um número.
 */
export function converterFaturamento(valor) {
  if (typeof valor === 'number') return valor
  if (typeof valor !== 'string') return NaN

  let texto = valor.replace('R$', '').replace(/\s/g, '')
  if (!texto || !/^-?[0-9.,]+$/.test(texto)) return NaN

  const temPonto = texto.includes('.')
  const temVirgula = texto.includes(',')

  if (temPonto && temVirgula) {
    // O último símbolo é o separador decimal.
    texto = texto.lastIndexOf(',') > texto.lastIndexOf('.')
      ? texto.replace(/\./g, '').replace(',', '.')
      : texto.replace(/,/g, '')
  } else if (temVirgula) {
    // Uma vírgula só = decimal; várias = separador de milhar.
    texto = (texto.match(/,/g).length > 1) ? texto.replace(/,/g, '') : texto.replace(',', '.')
  } else if (temPonto && /^-?\d{1,3}(\.\d{3})+$/.test(texto)) {
    texto = texto.replace(/\./g, '')
  }

  const numero = Number(texto)
  return Number.isFinite(numero) ? numero : NaN
}
