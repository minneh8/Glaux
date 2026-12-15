import {
  AVALIACOES,
  AVISOS_PROFESSOR,
  HORAS_DIARIAS,
  HORAS_ESTUDO,
  MATERIAS,
  PERFIL,
  PLANO_AVALIACOES,
  PONTOS_SEMANAIS,
  SEMANAS,
  buildEventos,
  type AulaRotina,
  type CandidataMateria,
  type Perfil,
} from '../data/mock'
import type { Backend } from './backend'
import type { StudyEvent } from '../types'
import { ErroApi } from './http'
import type { Correcao, OpcoesTarefa, Questao, RespostaQuestao, ResumoDaMateria, SessaoExercicios, TemaRevisao, TipoExercicio } from './tipos'
import { reprogramadoPara } from '../lib/reprogramacao'
import { chaveLocal } from '../lib/usuarioLocal'

// Implementação fictícia (VITE_USE_MOCK=true): funciona sem backend.

/** Espera ms, rejeitando com AbortError se o aluno cancelar. */
function delay(ms = 150, signal?: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    if (signal?.aborted) return reject(new DOMException('Cancelado pelo usuário.', 'AbortError'))
    const t = window.setTimeout(resolve, ms)
    signal?.addEventListener(
      'abort',
      () => {
        window.clearTimeout(t)
        reject(new DOMException('Cancelado pelo usuário.', 'AbortError'))
      },
      { once: true },
    )
  })
}

// Perfil e rotina em memória (somem ao recarregar a página).
let perfilMock: Perfil = { ...PERFIL }
let rotinaMock: AulaRotina[] = []

// Calendário em memória: eventos criados, mudanças, exclusões e o "Desfazer" de cada ação.
let eventosBase: StudyEvent[] | undefined
let eventosAluno: StudyEvent[] = []
const mudancas = new Map<string, Partial<StudyEvent>>()
const excluidos = new Set<string>()
const desfazeres = new Map<string, () => void>()
function guardarDesfazer(fn: () => void) {
  const token = `t${Date.now()}${Math.random().toString(36).slice(2, 6)}`
  desfazeres.set(token, fn)
  return token
}

/** ~10% das sincronizações falham, para testar o estado de erro. */
const sorteiaFalha = () => Math.random() < 0.1

/** Quantos materiais novos o Canvas "trouxe" para uma matéria (0 a 2). */
const sorteiaNovos = () => (Math.random() < 0.4 ? 1 + Math.floor(Math.random() * 2) : 0)

const materiaOuErro = (id: string) => {
  const m = MATERIAS.find((x) => x.id === id)
  if (!m) throw new ErroApi('Matéria não encontrada.', undefined, 404)
  return m
}

// Questões geradas nesta sessão do navegador (a "API" fictícia guarda a correta aqui).
const questoesMock = new Map<string, { questao: Questao; correta?: string; trecho: string; materiaId: string; tema: string }>()
/** Desempenho por tema pedido (como o performance_store da API): "materia|tema" → pontos e questões. */
const desempenhoTema = new Map<string, { materiaId: string; tema: string; pontos: number; n: number }>()

function registrarTema(materiaId: string, tema: string, acertou: boolean) {
  const chave = `${materiaId}|${tema}`
  const d = desempenhoTema.get(chave) ?? { materiaId, tema, pontos: 0, n: 0 }
  d.pontos += acertou ? 1 : 0
  d.n += 1
  desempenhoTema.set(chave, d)
}

function temasFracos(materiaId: string): TemaRevisao[] {
  return [...desempenhoTema.values()]
    .filter((d) => d.materiaId === materiaId)
    .map((d) => ({ tema: d.tema, media: Math.round((d.pontos / d.n) * 1000) / 100 }))
    .filter((t) => t.media < 8)
    .sort((a, b) => a.media - b.media)
    .slice(0, 3)
}

/** Questões fictícias sobre um tema (guardadas para a correção). */
function questoesSobre(sessaoId: string, materiaId: string, tema: string, quantidade: number, tipo: TipoExercicio, inicio = 0): Questao[] {
  return Array.from({ length: quantidade }, (_, j) => {
    const i = inicio + j
    const dissertativa = tipo === 'dissertativa' || (tipo === 'misto' && i % 3 === 2)
    const id = `${sessaoId}-q${i + 1}`
    const referencia = { arquivo: `Aula sobre ${tema}.pdf`, pagina: j + 1, paginaFim: j + 1 }
    const trecho = `Trecho de exemplo do material sobre ${tema} (página ${j + 1}).`
    if (dissertativa) {
      const q: Questao = { id, tipo: 'dissertativa', enunciado: `Explique, com suas palavras, um ponto importante de ${tema} (questão ${i + 1}).`, assunto: tema, referencia }
      questoesMock.set(id, { questao: q, trecho, materiaId, tema })
      return q
    }
    const correta = 'ABCD'[i % 4]
    const q: Questao = {
      id,
      tipo: 'multipla_escolha',
      enunciado: `Sobre ${tema}, qual alternativa está correta? (questão ${i + 1})`,
      assunto: tema,
      referencia,
      alternativas: ['A', 'B', 'C', 'D'].map((letra) => ({
        letra,
        texto: letra === correta ? `Afirmação correta sobre ${tema}.` : `Afirmação incorreta ${letra} sobre ${tema}.`,
      })),
    }
    questoesMock.set(id, { questao: q, correta, trecho, materiaId, tema })
    return q
  })
}

async function esperarGeracao(opcoes: OpcoesTarefa) {
  opcoes.onEtapa?.('Buscando trechos do material')
  await delay(1000, opcoes.signal)
  opcoes.onEtapa?.('Montando as questões')
  await delay(1400, opcoes.signal)
}

function registrarAcerto(materiaId: string, assunto: string, acertou: boolean) {
  const m = MATERIAS.find((x) => x.id === materiaId)
  if (!m) return
  const t = m.topicos.find((x) => x.nome.toLowerCase() === assunto.toLowerCase())
  // Média móvel simples: cada resposta puxa o percentual 20% na direção do resultado.
  // Troca a lista em vez de mexer nela: os gráficos (Recharts, com immer) congelam os
  // dados que recebem, e um push/atribuição na lista congelada quebrava a correção.
  m.topicos = t
    ? m.topicos.map((x) => (x === t ? { ...x, acertos: Math.round(x.acertos * 0.8 + (acertou ? 100 : 0) * 0.2) } : x))
    : [...m.topicos, { nome: assunto, acertos: acertou ? 100 : 0 }]
}

export const apiMock: Backend = {
  async getEventos() {
    await delay()
    // Os de exemplo + os criados no calendário, com as mudanças feitas.
    const base = (eventosBase ??= buildEventos().map((e) => {
      const editavel = e.type === 'aula' || e.type === 'estudo'
      return { ...e, editavel, ...(!editavel && { fonte: e.type === 'revisao' ? 'glaux' : 'canvas' }) }
    }))
    return [...base, ...eventosAluno].filter((e) => !excluidos.has(e.id)).map((e) => ({ ...e, ...mudancas.get(e.id) }))
  },

  async criarEvento(d) {
    await delay(200)
    const m = MATERIAS.find((x) => x.id === d.materiaId)
    const id = `u-mock${Date.now()}`
    eventosAluno.push({
      id,
      title: d.titulo,
      subject: m?.sigla ?? '',
      subjectName: m?.nome ?? '',
      materiaId: m?.id ?? '',
      cor: m?.cor ?? null,
      type: d.tipo,
      start: d.inicio,
      end: d.fim,
      description: d.descricao ?? '',
      fonte: 'aluno',
      editavel: true,
      recorrente: false,
    })
    return { id, desfazer: guardarDesfazer(() => (eventosAluno = eventosAluno.filter((e) => e.id !== id))) }
  },

  async alterarEvento(id, { inicio, fim, titulo, descricao }) {
    await delay(200)
    const antes = mudancas.get(id)
    mudancas.set(id, {
      ...antes,
      ...(inicio && { start: inicio }),
      ...(fim && { end: fim }),
      ...(titulo !== undefined && { title: titulo }),
      ...(descricao !== undefined && { description: descricao ?? '' }),
    })
    return { desfazer: guardarDesfazer(() => (antes ? mudancas.set(id, antes) : mudancas.delete(id))) }
  },

  async reprogramarEvento(id, inicio, fim) {
    await delay(200)
    const ev = eventosBase?.find((e) => e.id === id)
    if (!ev) throw new ErroApi('Evento não encontrado.', undefined, 404)
    const antes = mudancas.get(id)
    const novo = reprogramadoPara(ev, inicio, fim)
    mudancas.set(id, { ...novo, prazoReal: ev.fonte === 'canvas' ? ev.start : undefined })
    return { desfazer: guardarDesfazer(() => (antes ? mudancas.set(id, antes) : mudancas.delete(id))) }
  },

  async restaurarEvento(id) {
    await delay(200)
    const antes = mudancas.get(id)
    mudancas.delete(id)
    return { desfazer: guardarDesfazer(() => antes && mudancas.set(id, antes)) }
  },

  async excluirEvento(id) {
    await delay(200)
    excluidos.add(id)
    return { desfazer: guardarDesfazer(() => excluidos.delete(id)) }
  },

  async desfazerEvento(token) {
    await delay(150)
    const fn = desfazeres.get(token)
    if (!fn) throw new ErroApi('Não dá mais para desfazer.', undefined, 404)
    desfazeres.delete(token)
    fn()
  },

  async getMaterias() {
    await delay()
    return MATERIAS.map((m) => ({ ...m }))
  },

  async getMateria(id) {
    await delay()
    const m = MATERIAS.find((x) => x.id === id)
    return m && { ...m }
  },

  async getAvisosProfessor() {
    await delay()
    return AVISOS_PROFESSOR.map((a) => ({ ...a }))
  },
  async getAvisosLidos() {
    try {
      return JSON.parse(localStorage.getItem(chaveLocal('glaux-avisos-lidos')) ?? '[]') as string[]
    } catch {
      return []
    }
  },
  async marcarAvisosLidos(ids: string[]) {
    const atuais = new Set(await apiMock.getAvisosLidos())
    ids.forEach((i) => atuais.add(i))
    localStorage.setItem(chaveLocal('glaux-avisos-lidos'), JSON.stringify([...atuais].slice(-200)))
  },
  async getAvisosMateria(id: string) {
    await delay()
    return AVISOS_PROFESSOR.filter((a) => a.materiaId === id).map((a) => ({ ...a }))
  },

  async getDadosPanorama() {
    await delay()
    return {
      materias: MATERIAS.map((m) => ({ ...m })),
      semanas: SEMANAS,
      pontos: PONTOS_SEMANAIS,
      avaliacoes: AVALIACOES,
      horas: HORAS_ESTUDO,
      plano: PLANO_AVALIACOES,
      horasDiarias: HORAS_DIARIAS,
      // Sem backend: ~4 questões por hora de estudo do mock.
      atividadeDiaria: HORAS_DIARIAS.map((h) => ({ dia: h.dia, materiaId: h.materiaId, questoes: Math.round(h.horas * 4) })),
      mediaAprovacao: perfilMock.mediaAprovacao,
    }
  },

  async marcarMateriaVista(id) {
    const m = MATERIAS.find((x) => x.id === id)
    if (m) m.novidades = 0
  },

  async getPerfil() {
    await delay()
    return { ...perfilMock }
  },

  async salvarPerfil(pedido) {
    await delay(300)
    const { assistenteConcluido, ...campos } = pedido
    perfilMock = { ...perfilMock, ...campos, perfilCompleto: perfilMock.perfilCompleto || !!assistenteConcluido }
    return { ...perfilMock }
  },

  async getCandidatasMaterias() {
    await delay()
    const escolhidas = perfilMock.materiasAcompanhadas
    return MATERIAS.map(
      (m): CandidataMateria => ({
        id: m.id,
        nome: m.nome,
        sigla: m.sigla,
        cor: m.cor,
        materiais: m.materiais.length,
        tarefas: m.prazos.length,
        sugerida: true,
        motivo: null,
        aviso: null,
        etiqueta: null,
        acompanhada: escolhidas ? escolhidas.includes(m.id) : true,
      }),
    )
  },

  async getRotina() {
    await delay()
    return rotinaMock.map((a) => ({ ...a }))
  },

  async salvarRotina(aulas) {
    await delay(300)
    rotinaMock = aulas.map((a) => ({ ...a }))
    perfilMock = { ...perfilMock, temRotina: aulas.length > 0 }
    return rotinaMock.map((a) => ({ ...a }))
  },

  async sincronizarCanvas(onProgresso, escopo = 'tudo') {
    const total = MATERIAS.length
    if (escopo === 'avisos') {
      for (let i = 0; i < total; i++) {
        onProgresso({ materia: MATERIAS[i].nome, indice: i + 1, total })
        await delay(150)
      }
      return { novos: 0 }
    }
    const falharEm = sorteiaFalha() ? Math.floor(Math.random() * total) : -1
    let novos = 0
    for (let i = 0; i < total; i++) {
      const m = MATERIAS[i]
      onProgresso({ materia: m.nome, indice: i + 1, total })
      await delay(600)
      if (i === falharEm) throw new Error(`O Canvas não respondeu ao sincronizar ${m.nome}.`)
      const n = sorteiaNovos()
      m.novosMateriais += n
      m.novidades = (m.novidades ?? 0) + n
      m.ultimaSincronizacao = new Date().toISOString()
      novos += n
    }
    PERFIL.ultimaSincronizacao = new Date().toISOString()
    return { novos }
  },

  async sincronizarMateria(id) {
    await delay(1500)
    const m = materiaOuErro(id)
    if (sorteiaFalha()) throw new Error(`Não foi possível sincronizar ${m.nome}. Tente de novo.`)
    const n = sorteiaNovos()
    m.novosMateriais += n
    m.novidades = (m.novidades ?? 0) + n
    m.ultimaSincronizacao = new Date().toISOString()
    return { novos: n }
  },

  async corrigirCategoria() {
    // Sem backend não há classificação para corrigir.
    await delay(300)
  },

  async listarResumos() {
    await delay()
    return MATERIAS.flatMap((m) => m.resumos.map((r) => ({ ...r, materiaId: m.id })))
  },

  async gerarResumo({ materiaId, tema }, opcoes = {}) {
    const m = materiaOuErro(materiaId)
    opcoes.onEtapa?.('Buscando o material da aula')
    await delay(1200, opcoes.signal)
    opcoes.onEtapa?.('Escrevendo o resumo')
    await delay(1500, opcoes.signal)
    const titulo = tema.charAt(0).toUpperCase() + tema.slice(1)
    const resumo: ResumoDaMateria = {
      id: `mock-r-${Date.now()}`,
      titulo,
      criadoEm: new Date().toISOString(),
      materiaId,
      conteudo: [
        '## Visão Geral da Aula',
        `Resumo de exemplo sobre ${tema} em ${m.nome}. Com o backend ligado, este texto vem do Agente Tutor, a partir dos slides da matéria.`,
        '',
        '## Conceitos-Chave',
        `- O que é ${tema} e por que importa.`,
        `- Como ${tema} se relaciona com os tópicos anteriores.`,
        '',
        '## Aplicações',
        `- Um exemplo prático de ${tema}.`,
        '',
        '## O que costuma cair em provas',
        `- Definir ${tema} com as próprias palavras.`,
      ].join('\n'),
    }
    m.resumos = [resumo, ...m.resumos]
    return resumo
  },

  async gerarQuestoes({ materiaId, topico, quantidade, tipo }, opcoes = {}) {
    materiaOuErro(materiaId)
    await esperarGeracao(opcoes)
    const sessaoId = `mock-s-${Date.now()}`
    // Tópico em branco = todos os temas (como a API real).
    const tema = topico.trim() || 'Todos os temas'
    const questoes = questoesSobre(sessaoId, materiaId, tema, quantidade, tipo)
    return { status: 'ok', mensagem: null, sessaoId, materiaId, topico: tema, questoes }
  },

  async getRevisao(materiaId) {
    materiaOuErro(materiaId)
    await delay()
    return temasFracos(materiaId)
  },

  async gerarRevisao({ materiaId, quantidade, tipo }, opcoes = {}): Promise<SessaoExercicios> {
    materiaOuErro(materiaId)
    const temas = temasFracos(materiaId).slice(0, quantidade)
    if (temas.length === 0) {
      return { status: 'sem_material', mensagem: 'Ainda não há tema fraco nesta matéria. Faça um simulado; os temas com média abaixo de 8 entram na revisão.', sessaoId: null, materiaId, topico: 'Revisão', questoes: [] }
    }
    await esperarGeracao(opcoes)
    const sessaoId = `mock-s-${Date.now()}`
    const questoes: Questao[] = []
    temas.forEach((t, k) => {
      const parte = Math.floor(quantidade / temas.length) + (k < quantidade % temas.length ? 1 : 0)
      questoes.push(...questoesSobre(sessaoId, materiaId, t.tema, parte, tipo, questoes.length))
    })
    const topico = `Revisão: ${temas.map((t) => t.tema).join(', ')}`
    return { status: 'ok', mensagem: null, sessaoId, materiaId, topico, questoes }
  },

  async responderQuestao(questaoId, pedido, opcoes = {}): Promise<RespostaQuestao> {
    const item = questoesMock.get(questaoId)
    if (!item) throw new ErroApi('Questão não encontrada.', 'Gere as questões de novo.', 404)
    const { questao, correta, trecho, materiaId } = item
    const referencia = { ...questao.referencia, texto: trecho }
    await delay(400, opcoes.signal)

    if (questao.tipo === 'multipla_escolha') {
      const letra = pedido.resposta.trim().toUpperCase()
      const acertou = letra === correta
      registrarAcerto(materiaId, questao.assunto, acertou)
      registrarTema(materiaId, item.tema, acertou)
      const certa = questao.alternativas?.find((a) => a.letra === correta)
      const c: Correcao = {
        estado: 'corrigida',
        questaoId,
        tipo: questao.tipo,
        acertou,
        classificacao: acertou ? 'correta' : 'incorreta',
        nota: acertou ? 1 : 0,
        explicacao: acertou ? 'Resposta correta.' : `Resposta incorreta. A correta é ${correta}) ${certa?.texto ?? ''}\nRevise: ${referencia.arquivo}, p. ${referencia.pagina}.`,
        referencia,
        baixaConfianca: false,
        aviso: null,
        correta,
      }
      return c
    }

    if (!pedido.resposta.trim()) throw new ErroApi('Resposta em branco.', 'Escreva sua resposta antes de enviar.', 422)
    if (!pedido.autoavaliacao) {
      return {
        estado: 'autoavaliar',
        questaoId,
        tipo: 'dissertativa',
        referencia,
        mensagem: 'Compare sua resposta com o trecho do material e diga se acertou.',
      }
    }
    const acertou = pedido.autoavaliacao === 'acertou'
    registrarAcerto(materiaId, questao.assunto, acertou)
    registrarTema(materiaId, item.tema, acertou)
    return {
      estado: 'corrigida',
      questaoId,
      tipo: 'dissertativa',
      acertou,
      classificacao: acertou ? 'correta' : 'incorreta',
      nota: acertou ? 1 : 0,
      explicacao: `Autoavaliação registrada. Revise: ${referencia.arquivo}, p. ${referencia.pagina}.`,
      referencia,
      baixaConfianca: true,
      aviso: 'Correção com baixa confiança. Confira com o professor.',
    }
  },
}
