import type { StudyEvent } from '../types'
import type { AulaRotina, AvisoProfessor, CandidataMateria, Materia, Perfil } from '../data/mock'
import type { DadosPanorama } from '../utils/panorama'
import type { Backend, DadosEvento, ProgressoSync } from './backend'
import { ErroApi, del, esperarJob, get, patch, post, put, rodarJob } from './http'
import type { Correcao, PedidoAutoavaliacao, Questao, Referencia, RespostaQuestao, ResumoDaMateria, SessaoExercicios, TemaRevisao } from './tipos'

// Implementação real: chama a API do Glaux (api/ no repositório).

type EventoJson = Omit<StudyEvent, 'start' | 'end' | 'materiaId' | 'inicioReal' | 'fimReal' | 'prazoReal'> & {
  start: string
  end: string
  materiaId: string | null
  inicioReal?: string
  fimReal?: string
  prazoReal?: string
}

const dataOpcional = (iso?: string) => (iso ? new Date(iso) : undefined)

/** Só os campos presentes (undefined fica de fora: o PATCH muda só o que veio). */
function corpoEvento(d: Partial<DadosEvento>) {
  const corpo: Record<string, unknown> = {}
  if (d.titulo !== undefined) corpo.titulo = d.titulo
  if (d.tipo !== undefined) corpo.tipo = d.tipo
  if (d.materiaId !== undefined) corpo.materiaId = d.materiaId || null
  if (d.inicio !== undefined) corpo.inicio = d.inicio.toISOString()
  if (d.fim !== undefined) corpo.fim = d.fim.toISOString()
  if (d.descricao !== undefined) corpo.descricao = d.descricao
  if (d.repetirAte !== undefined) corpo.repetirAte = d.repetirAte
  return corpo
}

type EtapaJson = { etapa?: string }

interface SessaoJson {
  status: 'ok' | 'sem_material'
  mensagem: string | null
  sessao_id: string | null
  materiaId?: string
  topico?: string
  questoes: Questao[]
}

function sessaoDoJson(s: SessaoJson, materiaId: string, topico: string): SessaoExercicios {
  return {
    status: s.status,
    mensagem: s.mensagem,
    sessaoId: s.sessao_id,
    materiaId: s.materiaId ?? materiaId,
    topico: s.topico ?? topico,
    questoes: s.questoes,
  }
}

interface CorrecaoJson {
  estado: 'corrigida'
  questao_id: string
  tipo: Questao['tipo']
  acertou: boolean
  classificacao: string
  nota: number
  explicacao: string
  referencia: Referencia
  baixa_confianca: boolean
  aviso: string | null
  correta?: string
}

interface AutoavaliarJson {
  estado: 'autoavaliar'
  questao_id: string
  tipo: 'dissertativa'
  referencia: Referencia
  mensagem: string
}

const paraCorrecao = (c: CorrecaoJson): Correcao => ({
  estado: 'corrigida',
  questaoId: c.questao_id,
  tipo: c.tipo,
  acertou: c.acertou,
  classificacao: c.classificacao,
  nota: c.nota,
  explicacao: c.explicacao,
  referencia: c.referencia,
  baixaConfianca: c.baixa_confianca,
  aviso: c.aviso,
  correta: c.correta,
})

const etapa = (onEtapa?: (e: string) => void) => (p: Record<string, unknown>) => {
  const e = (p as EtapaJson).etapa
  if (e && onEtapa) onEtapa(e)
}

export const apiReal: Backend = {
  async getEventos(periodo) {
    const qs = periodo ? `?inicio=${encodeURIComponent(periodo.inicio.toISOString())}&fim=${encodeURIComponent(periodo.fim.toISOString())}` : ''
    const eventos = await get<EventoJson[]>(`/eventos${qs}`)
    return eventos.map((e) => ({
      ...e,
      materiaId: e.materiaId ?? '',
      start: new Date(e.start),
      end: new Date(e.end),
      inicioReal: dataOpcional(e.inicioReal),
      fimReal: dataOpcional(e.fimReal),
      prazoReal: dataOpcional(e.prazoReal),
    }))
  },

  criarEvento: (d) => post<{ id: string; desfazer: string }>('/eventos', corpoEvento(d)),

  alterarEvento: (id, { escopo, ...mudanca }) =>
    patch<{ desfazer: string }>(`/eventos/${encodeURIComponent(id)}`, { escopo, ...corpoEvento(mudanca) }),

  excluirEvento: (id, escopo) => del<{ desfazer: string }>(`/eventos/${encodeURIComponent(id)}?escopo=${escopo}`),

  reprogramarEvento: (id, inicio, fim) =>
    put<{ desfazer: string }>(`/eventos/${encodeURIComponent(id)}/reprogramacao`, { inicio: inicio.toISOString(), fim: fim.toISOString() }),
  restaurarEvento: (id) => del<{ desfazer: string }>(`/eventos/${encodeURIComponent(id)}/reprogramacao`),

  async desfazerEvento(token) {
    await post(`/eventos/desfazer/${encodeURIComponent(token)}`)
  },

  getMaterias: () => get<Materia[]>('/materias'),

  async getMateria(id) {
    try {
      return await get<Materia>(`/materias/${encodeURIComponent(id)}`)
    } catch (e) {
      if (e instanceof ErroApi && e.status === 404) return undefined
      throw e
    }
  },

  async marcarMateriaVista(id) {
    await post(`/materias/${encodeURIComponent(id)}/visto`)
  },

  getAvisosProfessor: () => get<AvisoProfessor[]>('/avisos'),
  getAvisosLidos: () => get<string[]>('/avisos/lidos'),
  marcarAvisosLidos: (ids) => post<void>('/avisos/lidos', { ids }),
  getAvisosMateria: (id) => get<AvisoProfessor[]>(`/materias/${encodeURIComponent(id)}/avisos`),
  getDadosPanorama: () => get<DadosPanorama>('/desempenho/base'),
  getPerfil: () => get<Perfil>('/perfil'),
  salvarPerfil: (pedido) => put<Perfil>('/perfil', pedido),
  getCandidatasMaterias: () => get<CandidataMateria[]>('/perfil/materias'),
  getRotina: () => get<AulaRotina[]>('/rotina'),
  salvarRotina: (aulas) => put<AulaRotina[]>('/rotina', aulas),

  async sincronizarCanvas(onProgresso, escopo = 'tudo') {
    return rodarJob<{ novos: number }>('/sync', { escopo }, {
      onProgresso: (p) => {
        const prog = p as Partial<ProgressoSync>
        // "Conectando ao Canvas" vem com total 0: a barra continua no estado inicial.
        if (prog.total && prog.indice && prog.materia) {
          onProgresso({ materia: prog.materia, indice: prog.indice, total: prog.total })
        }
      },
    })
  },

  sincronizarMateria: (id) => rodarJob<{ novos: number }>(`/sync/materias/${encodeURIComponent(id)}`, {}),

  async corrigirCategoria(atividadeId, categoria) {
    await patch(`/atividades/${encodeURIComponent(atividadeId)}`, { categoria })
  },

  listarResumos: () => get<ResumoDaMateria[]>('/resumos'),

  gerarResumo: ({ materiaId, tema, temas }, opcoes = {}) =>
    rodarJob<ResumoDaMateria>('/resumos', temas?.length ? { materia_id: materiaId, temas } : { materia_id: materiaId, tema }, {
      signal: opcoes.signal,
      onProgresso: etapa(opcoes.onEtapa),
    }),

  async gerarQuestoes({ materiaId, topico, topicos, quantidade, tipo, dificuldade = 'medio' }, opcoes = {}) {
    const s = await rodarJob<SessaoJson>(
      '/questoes',
      topicos?.length
        ? { materia_id: materiaId, topicos, quantidade, tipo, dificuldade }
        : { materia_id: materiaId, topico, quantidade, tipo, dificuldade },
      { signal: opcoes.signal, onProgresso: etapa(opcoes.onEtapa) },
    )
    return sessaoDoJson(s, materiaId, topico)
  },

  async getRevisao(materiaId) {
    const r = await get<{ temas: TemaRevisao[] }>(`/materias/${encodeURIComponent(materiaId)}/revisao`)
    return r.temas
  },

  async gerarRevisao({ materiaId, quantidade, tipo, dificuldade = 'medio' }, opcoes = {}) {
    const s = await rodarJob<SessaoJson>(
      '/questoes/revisao',
      { materia_id: materiaId, quantidade, tipo, dificuldade },
      { signal: opcoes.signal, onProgresso: etapa(opcoes.onEtapa) },
    )
    return sessaoDoJson(s, materiaId, 'Revisão')
  },

  async responderQuestao(questaoId, pedido, opcoes = {}): Promise<RespostaQuestao> {
    const r = await post<CorrecaoJson | AutoavaliarJson | { job_id: string }>(
      `/questoes/${encodeURIComponent(questaoId)}/resposta`,
      pedido,
      opcoes.signal,
    )
    // Dissertativa com corretor automático: a correção roda em segundo plano e,
    // se o juiz falhar, o job devolve um pedido de autoavaliação.
    const c =
      'job_id' in r
        ? await esperarJob<CorrecaoJson | AutoavaliarJson>(r.job_id, { signal: opcoes.signal, onProgresso: etapa(opcoes.onEtapa) })
        : r
    if (c.estado === 'autoavaliar') {
      const a: PedidoAutoavaliacao = {
        estado: 'autoavaliar',
        questaoId: c.questao_id,
        tipo: 'dissertativa',
        referencia: c.referencia,
        mensagem: c.mensagem,
      }
      return a
    }
    return paraCorrecao(c)
  },
}
