import { defineStore } from 'pinia'
import * as XLSX from 'xlsx'
import api from '../services/api'
import { converterData, converterFaturamento } from '../utils/planilha'

// Colunas que a primeira linha da planilha precisa ter.
const CAMPOS_OBRIGATORIOS = [
  'codigo_cliente',
  'nome_cliente',
  'consultor',
  'segmento',
  'nivel_cliente',
  'faturamento_anual',
  'servicos_contratados',
  'data_contratacao'
]

// Mesma lista de sinônimos do Java (ClienteValidacaoService) e do Python (limpeza.py).
const SEGMENTOS = {
  'IND.': 'Indústria',
  'INDUSTRIA': 'Indústria',
  'INDÚSTRIA': 'Indústria',
  'COMERCIO': 'Comércio',
  'COMÉRCIO': 'Comércio',
  'SERVICOS': 'Serviços',
  'SERVIÇOS': 'Serviços',
  'TECNOLOGIA': 'Tecnologia',
  'TI': 'Tecnologia',
  'EDUCACAO': 'Educação',
  'EDUCAÇÃO': 'Educação',
  'SAUDE': 'Saúde',
  'SAÚDE': 'Saúde',
  'FINANCEIRO': 'Financeiro',
  'PUBLICO': 'Público',
  'PÚBLICO': 'Público'
}

const NIVEIS = ['A', 'B', 'C']

// Ocorrências apenas informativas: o valor já foi corrigido e a linha continua válida.
const TIPOS_AVISO = ['Padronização', 'Espaço desnecessário']

const ehBloqueante = (erro) => !TIPOS_AVISO.includes(erro.tipo)

const vazio = (valor) => valor === null || valor === undefined || valor === ''

function decodificarTexto(buffer) {
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(buffer)
  } catch {
    return new TextDecoder('windows-1252').decode(buffer)
  }
}

// Números das linhas (do Excel) que têm pelo menos um erro bloqueante.
function linhasBloqueadas(erros) {
  return new Set(erros.filter((erro) => ehBloqueante(erro) && erro.linha > 1).map((erro) => erro.linha))
}

export const useUploadstore = defineStore('upload', {
  state: () => ({
    arquivo: null,
    dadosOriginais: [],
    dadosTratados: [],
    erro: '',
    erros: [],
    enviando: false,
    erroBackend: '',
    clientesValidados: []
  }),

  getters: {
    totalLinhas: (state) => state.dadosTratados.length,

    totalColunas: (state) => {
      if (!state.dadosTratados.length) return 0
      return Object.keys(state.dadosTratados[0]).length
    },

    colunas: (state) => {
      if (!state.dadosTratados.length) return []
      return Object.keys(state.dadosTratados[0])
    },

    nomeArquivo: (state) => state.arquivo?.name || '',

    totalErros: (state) => state.erros.length,

    linhasComErro: (state) => [...linhasBloqueadas(state.erros)],

    registrosComErro: (state) => linhasBloqueadas(state.erros).size,

    registrosValidos: (state) => state.dadosTratados.length - linhasBloqueadas(state.erros).size,

    errosPorTipo: (state) => {
      return state.erros.reduce((acumulado, erro) => {
        acumulado[erro.tipo] = (acumulado[erro.tipo] || 0) + 1
        return acumulado
      }, {})
    }
  },

  actions: {
    async lerArquivo(file) {
      this.erro = ''
      this.erroBackend = ''
      this.clientesValidados = []
      this.arquivo = file
      this.dadosOriginais = []
      this.dadosTratados = []
      this.erros = []

      if (!file) return

      const extensao = file.name.split('.').pop()?.toLowerCase()

      if (!['xlsx', 'xls', 'csv'].includes(extensao)) {
        this.erro = 'Formato inválido. Use XLSX, XLS ou CSV.'
        return
      }

      try {
        const buffer = await file.arrayBuffer()

        // CSV: decodifica o texto antes (UTF-8 ou, se falhar, Windows-1252, usado pelo Excel em
        // português) para não estragar os acentos. "raw" mantém tudo como texto: sem isso, o SheetJS
        // lê "10/02/2025" no padrão americano (2 de outubro). As conversões ficam por nossa conta.
        const workbook = extensao === 'csv'
          ? XLSX.read(decodificarTexto(buffer), { type: 'string', raw: true })
          : XLSX.read(buffer, { type: 'array' })

        const nomePrimeiraAba = workbook.SheetNames[0]
        const worksheet = workbook.Sheets[nomePrimeiraAba]

        this.dadosOriginais = XLSX.utils.sheet_to_json(worksheet, { defval: '' })

        this.tratarDados()
        this.validarDados()
      } catch (error) {
        console.error(error)
        this.erro = 'Não foi possível ler a planilha.'
      }
    },

    tratarDados() {
      this.dadosTratados = this.dadosOriginais.map((linha) => {
        const novaLinha = {}

        for (const [chave, valor] of Object.entries(linha)) {
          novaLinha[chave] = typeof valor === 'string' ? valor.trim() : valor
        }

        if (typeof novaLinha.segmento === 'string') {
          novaLinha.segmento = SEGMENTOS[novaLinha.segmento.toUpperCase()] || novaLinha.segmento
        }

        if (typeof novaLinha.nivel_cliente === 'string') {
          novaLinha.nivel_cliente = novaLinha.nivel_cliente.toUpperCase()
        }

        return novaLinha
      })
    },

    validarDados() {
      this.erros = []

      const registrar = (linha, campo, tipo, descricao) => {
        this.erros.push({ linha, campo, tipo, descricao })
      }

      const cabecalhos = this.dadosOriginais[0] ? Object.keys(this.dadosOriginais[0]) : []
      const ausentes = CAMPOS_OBRIGATORIOS.filter((campo) => !cabecalhos.includes(campo))
      if (ausentes.length) {
        registrar(0, 'cabeçalho', 'Coluna ausente', `Colunas ausentes na planilha: ${ausentes.join(', ')}.`)
        return
      }

      const codigosEncontrados = new Map()

      this.dadosOriginais.forEach((original, index) => {
        const numeroLinha = index + 2
        const linha = this.dadosTratados[index]

        // Aviso: espaços extras (o valor já foi corrigido em tratarDados).
        Object.entries(original).forEach(([campo, valor]) => {
          if (typeof valor === 'string' && valor !== valor.trim()) {
            registrar(numeroLinha, campo, 'Espaço desnecessário',
              `O campo ${campo} tinha espaços sobrando, que foram removidos.`)
          }
        })

        // Campos obrigatórios.
        CAMPOS_OBRIGATORIOS.forEach((campo) => {
          if (vazio(linha[campo])) {
            registrar(numeroLinha, campo, 'Campo obrigatório', `O campo ${campo} está vazio.`)
          }
        })

        // Código duplicado (marca as duas linhas).
        const codigo = String(linha.codigo_cliente || '').trim().toUpperCase()
        if (codigo) {
          if (codigosEncontrados.has(codigo)) {
            const descricao = `O código do cliente ${codigo} está duplicado.`
            registrar(codigosEncontrados.get(codigo), 'codigo_cliente', 'Registro duplicado', descricao)
            registrar(numeroLinha, 'codigo_cliente', 'Registro duplicado', descricao)
          } else {
            codigosEncontrados.set(codigo, numeroLinha)
          }
        }

        // Nível A, B ou C.
        if (!vazio(linha.nivel_cliente) && !NIVEIS.includes(linha.nivel_cliente)) {
          registrar(numeroLinha, 'nivel_cliente', 'Padrão inválido',
            `O nível ${linha.nivel_cliente} não é permitido. Use A, B ou C.`)
        }

        // Faturamento: número maior que zero (mesma regra do @Positive no Java).
        if (!vazio(linha.faturamento_anual)) {
          const faturamento = converterFaturamento(linha.faturamento_anual)
          if (Number.isNaN(faturamento)) {
            registrar(numeroLinha, 'faturamento_anual', 'Valor inválido',
              `O faturamento ${linha.faturamento_anual} não é um número.`)
          } else if (faturamento <= 0) {
            registrar(numeroLinha, 'faturamento_anual', 'Valor inválido',
              'O faturamento precisa ser maior que zero.')
          }
        }

        // Data de contratação.
        if (!vazio(linha.data_contratacao) && !converterData(linha.data_contratacao)) {
          registrar(numeroLinha, 'data_contratacao', 'Data inválida',
            `A data ${linha.data_contratacao} é inválida. Use dd/mm/aaaa ou aaaa-mm-dd.`)
        }

        // UF opcional, mas com 2 letras quando informada.
        if (!vazio(linha.uf) && !/^[A-Za-z]{2}$/.test(String(linha.uf))) {
          registrar(numeroLinha, 'uf', 'UF inválida', `A UF ${linha.uf} precisa ter 2 letras.`)
        }

        // E-mail opcional.
        if (linha.email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(linha.email)) {
          registrar(numeroLinha, 'email', 'E-mail inválido',
            `O e-mail ${linha.email} não está em um formato válido.`)
        }

        // Aviso: segmento corrigido.
        const segmentoOriginal = vazio(original.segmento) ? '' : String(original.segmento).trim()
        if (segmentoOriginal && String(linha.segmento) !== segmentoOriginal) {
          registrar(numeroLinha, 'segmento', 'Padronização',
            `O valor ${segmentoOriginal} foi padronizado para ${linha.segmento}.`)
        }
      })
    },

    async enviarParaBackend() {
      this.erroBackend = ''
      this.clientesValidados = []

      if (this.enviando) return

      const erroEstrutural = this.erros.find((erro) => erro.tipo === 'Coluna ausente')
      if (erroEstrutural) {
        this.erroBackend = erroEstrutural.descricao
        return
      }

      // Só seguem as linhas sem erro bloqueante (avisos não impedem o envio).
      const bloqueadas = linhasBloqueadas(this.erros)
      const linhasValidas = this.dadosTratados.filter((_, index) => !bloqueadas.has(index + 2))

      if (!linhasValidas.length) {
        this.erroBackend = 'Não existem registros válidos para enviar.'
        return
      }

      try {
        this.enviando = true

        const clientes = linhasValidas.map((linha) => ({
          codigoCliente: String(linha.codigo_cliente),
          nomeCliente: String(linha.nome_cliente),
          consultor: String(linha.consultor),
          segmento: String(linha.segmento),
          nivelCliente: String(linha.nivel_cliente),
          faturamentoAnual: converterFaturamento(linha.faturamento_anual),
          servicosContratados: String(linha.servicos_contratados),
          dataContratacao: converterData(linha.data_contratacao),
          cidade: linha.cidade ? String(linha.cidade) : '',
          uf: linha.uf ? String(linha.uf) : ''
        }))

        const resposta = await api.post('/clientes/validar', clientes, {
          headers: {
            'X-File-Name': this.arquivo?.name || 'upload',
            'X-Total-Linhas': this.dadosTratados.length
          }
        })

        this.clientesValidados = resposta.data
        return resposta.data
      } catch (error) {
        console.error('Erro ao enviar clientes para o backend:', error)

        const dadosErro = error.response?.data

        if (typeof dadosErro === 'string' && dadosErro) {
          this.erroBackend = dadosErro
        } else if (dadosErro?.erro) {
          this.erroBackend = dadosErro.erro
        } else if (dadosErro?.detail) {
          this.erroBackend = dadosErro.detail
        } else if (dadosErro?.message) {
          this.erroBackend = dadosErro.message
        } else if (dadosErro && typeof dadosErro === 'object' && Object.keys(dadosErro).length) {
          // Erros de campo do Bean Validation: {"faturamentoAnual": "mensagem", ...}
          this.erroBackend = Object.values(dadosErro).join(' ')
        } else if (!error.response) {
          this.erroBackend = 'Não foi possível falar com o servidor. Verifique se o backend está em execução.'
        } else {
          this.erroBackend = `O servidor recusou o envio (erro ${error.response.status}).`
        }
      } finally {
        this.enviando = false
      }
    },

    limpar() {
      this.arquivo = null
      this.dadosOriginais = []
      this.dadosTratados = []
      this.erro = ''
      this.erros = []
      this.enviando = false
      this.erroBackend = ''
      this.clientesValidados = []
    }
  }
})
