import { isSameDay } from 'date-fns'
import type { AvisoProfessor, Materia } from '../data/mock'
import type { StudyEvent } from '../types'
import { DIAS_SEMANA, LIMITE_REVISAR, diasAte, prazosPendentes, textoEm, topicosPorAcerto } from './materias'
import { fmtPt, fmtTime } from './time'
import { rotaExercicios, rotaResumos } from './rotas'

/** Quantos balões aparecem antes do "Ver mais avisos". */
export const MAX_AVISOS = 6

/** Quem está falando: define o ícone e o formato do balão. */
export type OrigemAviso = 'agente' | 'professor' | 'prazo' | 'bem-estar'

export type AcaoAviso = { label: string; to: string } | { label: string; toast: string }

interface Base {
  /** Estável entre renderizações, para lembrar quais foram lidos/dispensados. */
  id: string
  lido: boolean
}

export interface AvisoAgente extends Base {
  origem: 'agente'
  agente: 'Tutor' | 'Gerador' | 'Canvas'
  texto: string
  materiaId: string
  acao?: AcaoAviso
}

export interface AvisoDoProfessor extends Base {
  origem: 'professor'
  titulo: string
  texto: string
  /** HTML original do Canvas (sanitizar com lib/html.ts antes de mostrar). */
  html?: string
  professor: string
  materiaId: string
  publicadoEm: string
}

export interface AvisoPrazo extends Base {
  origem: 'prazo'
  /** hoje = vermelho; amanha/proxima = âmbar */
  urgencia: 'hoje' | 'amanha' | 'proxima'
  texto: string
  /** "23:59" ou "qui, 10:00" */
  horario: string
  /** Para ordenar do mais próximo ao mais distante */
  data: string
  materiaId: string
  acao?: AcaoAviso
}

export interface AvisoBemEstar extends Base {
  origem: 'bem-estar'
  texto: string
}

export type Aviso = AvisoAgente | AvisoDoProfessor | AvisoPrazo | AvisoBemEstar


/** Com tantas atividades no dia, sugerimos uma pausa. */
const ATIVIDADES_DIA_CHEIO = 4

/**
 * Avisos gerados pelo Glaux (agentes, prazos e bem-estar).
 * Os do professor vêm do Canvas; veja `listarAvisos`.
 */
export function gerarAvisos(eventos: StudyEvent[], materias: Materia[], agora: Date): Aviso[] {
  const avisos: Aviso[] = []
  let provaNaSemana = false

  for (const m of materias) {
    const verMateria = { label: 'Ver', to: `/materias/${m.id}` }

    // Prazos: hoje, amanhã e provas da semana.
    for (const p of prazosPendentes(m, agora)) {
      const dias = diasAte(p.data, agora)
      const data = new Date(p.data)
      if (p.tipo === 'prova' && dias <= DIAS_SEMANA) {
        provaNaSemana = true
        avisos.push({
          id: `prova-${p.id}`,
          origem: 'prazo',
          lido: false,
          urgencia: dias <= 0 ? 'hoje' : dias === 1 ? 'amanha' : 'proxima',
          texto: `${p.titulo} de ${m.nome} ${dias <= 0 ? 'é hoje' : dias === 1 ? 'é amanhã' : textoEm(dias)}`,
          horario: dias <= 1 ? fmtTime(data) : fmtPt(data, 'EEE, HH:mm').replace('.', ''),
          data: p.data,
          materiaId: m.id,
          acao: { label: 'Revisar', to: rotaResumos(m.id, { gerar: true, tema: topicosPorAcerto(m)[0]?.nome ?? p.titulo }) },
        })
      } else if (dias <= 1) {
        avisos.push({
          id: `prazo-${p.id}`,
          origem: 'prazo',
          lido: false,
          urgencia: dias <= 0 ? 'hoje' : 'amanha',
          texto: `${p.titulo} vence ${dias <= 0 ? 'hoje' : 'amanhã'}`,
          horario: fmtTime(data),
          data: p.data,
          materiaId: m.id,
          acao: verMateria,
        })
      }
    }

    // Agentes falando de uma matéria. Materiais novos não viram aviso: aparecem como badges.
    const pior = topicosPorAcerto(m)[0]
    if (pior && pior.acertos < LIMITE_REVISAR) {
      avisos.push({
        id: `topico-${m.id}-${pior.nome}-${pior.acertos}`,
        origem: 'agente',
        agente: 'Gerador',
        lido: false,
        texto: `Seus acertos em ${pior.nome} estão em ${pior.acertos}%. Que tal uma rodada de questões?`,
        materiaId: m.id,
        acao: { label: 'Praticar', to: rotaExercicios(m.id, pior.nome) },
      })
    }
  }

  const deHoje = eventos.filter((e) => isSameDay(e.start, agora))

  for (const e of deHoje.filter((x) => x.type === 'revisao' && x.end > agora)) {
    avisos.push({
      id: `revisao-${e.id}`,
      origem: 'agente',
      agente: 'Tutor',
      lido: false,
      texto: `Separei uma revisão para hoje às ${fmtTime(e.start)}`,
      materiaId: e.materiaId,
      acao: { label: 'Ver', to: '/calendario' },
    })
  }

  if (deHoje.length >= ATIVIDADES_DIA_CHEIO) {
    avisos.push({
      id: `bem-estar-cheio-${agora.toDateString()}`,
      origem: 'bem-estar',
      lido: false,
      texto: `Dia cheio: ${deHoje.length} atividades. Lembre-se de fazer pausas.`,
    })
  } else if (provaNaSemana) {
    avisos.push({
      id: `bem-estar-prova-${agora.toDateString()}`,
      origem: 'bem-estar',
      lido: false,
      texto: 'Semana de prova: dormir bem ajuda mais que virar a noite.',
    })
  }

  return avisos
}

const ORDEM_URGENCIA: AvisoPrazo['urgencia'][] = ['hoje', 'amanha', 'proxima']

/** Grupo de ordenação: prazos (hoje primeiro) → agente → professor → bem-estar. */
function grupo(a: Aviso) {
  if (a.origem === 'prazo') return ORDEM_URGENCIA.indexOf(a.urgencia)
  return { agente: 3, professor: 4, 'bem-estar': 5 }[a.origem]
}

/** Todos os avisos da tela Início, já na ordem de exibição. */
export function listarAvisos(
  eventos: StudyEvent[],
  materias: Materia[],
  avisosProfessor: AvisoProfessor[],
  agora: Date,
): Aviso[] {
  const doProfessor: Aviso[] = avisosProfessor.map((a) => ({ ...a, origem: 'professor' as const }))

  return [...gerarAvisos(eventos, materias, agora), ...doProfessor].sort((a, b) => {
    const g = grupo(a) - grupo(b)
    if (g !== 0) return g
    if (a.origem === 'prazo' && b.origem === 'prazo') return a.data.localeCompare(b.data)
    if (a.origem === 'professor' && b.origem === 'professor') return b.publicadoEm.localeCompare(a.publicadoEm)
    return 0
  })
}

/** Filtro do card: Glaux = agentes, prazos e bem-estar. */
export const ehDoGlaux = (a: Aviso) => a.origem !== 'professor'

/**
 * Avisos de uma matéria (aba Avisos do detalhe): os do Glaux sobre ela (prazo, prova,
 * revisão sugerida) primeiro, depois os do professor, do mais recente ao mais antigo.
 */
export function avisosDaMateria(materia: Materia, avisosProfessor: AvisoProfessor[], agora: Date): Aviso[] {
  const doGlaux = gerarAvisos([], [materia], agora).filter((a) => a.origem !== 'bem-estar')
  const doProfessor: Aviso[] = avisosProfessor
    .filter((a) => a.materiaId === materia.id)
    .sort((a, b) => b.publicadoEm.localeCompare(a.publicadoEm))
    .map((a) => ({ ...a, origem: 'professor' as const }))
  return [...doGlaux, ...doProfessor]
}

/** Quantos ainda não foram lidos (lido no servidor ou aberto pelo aluno). */
export const contarNaoLidos = (avisos: Aviso[], lidos: Set<string>) => avisos.filter((a) => !a.lido && !lidos.has(a.id)).length
