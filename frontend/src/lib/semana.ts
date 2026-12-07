import { differenceInCalendarDays, subDays } from 'date-fns'
import type { Materia, Prazo } from '../data/mock'
import { fmtPt, fmtTime, sameWeek } from './time'

/** Atrasadas mais antigas que isso não aparecem no card (já não são "da semana"). */
const DIAS_ATRASO_VISIVEL = 14
/** Quantas entregas o card lista. */
export const MAX_ENTREGAS = 4

export interface LinhaSemana {
  prazo: Prazo
  materia: Materia
  atrasada: boolean
  /** "hoje 23:59", "amanhã 18:00", "qui 18:00", "seg, 3 dez 10:00" */
  quando: string
}

export interface ResumoSemana {
  /** Tarefas com prazo nesta semana (para "2 de 5 entregas feitas"). */
  total: number
  feitas: number
  /** Atrasadas primeiro, depois as próximas (até MAX_ENTREGAS). */
  entregas: LinhaSemana[]
  /** Quantas entregas pendentes ficaram de fora da lista. */
  restantes: number
  avaliacoes: LinhaSemana[]
}

const ehAvaliacao = (p: Prazo) => p.categoria === 'avaliacao' || (!p.categoria && p.tipo === 'prova')

export function quando(data: Date, agora: Date): string {
  const dias = differenceInCalendarDays(data, agora)
  const hora = fmtTime(data)
  if (dias === 0) return `hoje ${hora}`
  if (dias === 1) return `amanhã ${hora}`
  if (dias === -1) return `ontem ${hora}`
  if (dias > 1 && dias < 7) return `${fmtPt(data, 'EEE').replace('.', '')} ${hora}`
  return `${fmtPt(data, 'EEE, d MMM').replace(/\./g, '')} ${hora}`
}

/** Visão da semana do aluno: progresso das entregas, próximas e avaliações. */
export function resumoSemana(materias: Materia[], agora: Date): ResumoSemana {
  const tarefas: LinhaSemana[] = []
  const avaliacoes: LinhaSemana[] = []
  for (const m of materias) {
    for (const p of m.prazos) {
      const data = new Date(p.data)
      const linha = { prazo: p, materia: m, atrasada: !p.entregue && data < agora, quando: quando(data, agora) }
      if (ehAvaliacao(p)) {
        if (sameWeek(data, agora) && data >= agora) avaliacoes.push(linha)
      } else {
        tarefas.push(linha)
      }
    }
  }
  const daSemana = tarefas.filter((l) => sameWeek(new Date(l.prazo.data), agora))
  const limiteAtraso = subDays(agora, DIAS_ATRASO_VISIVEL)
  const atrasadas = tarefas
    .filter((l) => l.atrasada && new Date(l.prazo.data) >= limiteAtraso)
    .sort((a, b) => a.prazo.data.localeCompare(b.prazo.data))
  const proximas = tarefas
    .filter((l) => !l.prazo.entregue && new Date(l.prazo.data) >= agora && sameWeek(new Date(l.prazo.data), agora))
    .sort((a, b) => a.prazo.data.localeCompare(b.prazo.data))
  const pendentes = [...atrasadas, ...proximas]
  return {
    total: daSemana.length,
    feitas: daSemana.filter((l) => l.prazo.entregue).length,
    entregas: pendentes.slice(0, MAX_ENTREGAS),
    restantes: Math.max(0, pendentes.length - MAX_ENTREGAS),
    avaliacoes: avaliacoes.sort((a, b) => a.prazo.data.localeCompare(b.prazo.data)),
  }
}
